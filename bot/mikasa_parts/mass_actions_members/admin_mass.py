"""Mass promote and demote (/promoteall, /demoteall) and their guards.

Part of bot/mikasa_parts/mass_actions_members/ (one of several parts)."""

import asyncio
import logging
import time

from aiogram import F
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions

from .. import boot_config
from .. import style
from .. import member_store
from .. import members_settings_admin
from .. import couple_search_moderation
from . import mass_kick_ban


# ════════════════════════════════════════════════════════════
#  MASS ADMIN COMMANDS — /promoteall /demoteall /lockall /unlockall
# ════════════════════════════════════════════════════════════

# Shared running/cancel sets (reuse existing _mass_running / _mass_cancel)
_admin_mass_running: set[int] = set()  # separate set for admin-mass ops
_admin_mass_cancel: set[int] = set()

# Saved group permissions for /lockall → /unlockall
_saved_permissions: dict[int, ChatPermissions] = {}


async def _admin_mass_guard(source, chat_id: int, user_id: int) -> bool:
    """Check creator-only auth for admin mass commands. Works for Message and CallbackQuery."""
    if not await members_settings_admin.mentions_members._verify_mass_actor(chat_id, user_id):
        if isinstance(source, CallbackQuery):
            await source.answer(style.reply_line("creator_only"), show_alert=True)
        else:
            await source.reply(
                members_settings_admin.admin_rights._mod_note(
                    "🚫", style.reply_line("creator_only")
                ),
                parse_mode="HTML",
            )
        return False
    return True


async def _regular_mod_guard(source, chat_id: int, user_id: int) -> bool:
    """Standard moderation access: group admins and bot owners, not creator-only."""
    if boot_config.is_bot_owner_id(user_id) or await members_settings_admin.admin_rights.is_admin(chat_id, user_id):
        return True
    if isinstance(source, CallbackQuery):
        await source.answer(style.reply_line("not_admin"), show_alert=True)
    else:
        await source.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
    return False


# ── /promoteall ──────────────────────────────────────────────────────────────


@boot_config.dp.message(Command("promoteall", ignore_mention=False))
async def cmd_promoteall(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not await _admin_mass_guard(message, message.chat.id, message.from_user.id):
        return
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if message.chat.id in _admin_mass_running:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "⏳", style.reply_line("mass_running")
            ),
            parse_mode="HTML",
        )
    if await couple_search_moderation._need_rights(message, "can_promote_members"):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Yes, Promote All", callback_data="promoteall_do"),
                InlineKeyboardButton(text="❌ Cancel", callback_data="promoteall_cancel"),
            ]
        ]
    )
    await message.reply(
        couple_search_moderation._mod_card(
            "⭐",
            "promote all confirmation",
            [
                ("⚠️", "action", "Known non-admin members will be promoted to administrator."),
                ("🛡", "safe", "creator and bot are skipped"),
                ("📡", "scope", "members Mikasa has seen"),
            ],
            "Are you sure? This grants admin rights to many users.",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data == "promoteall_cancel")
async def cb_promoteall_cancel(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    if not await _admin_mass_guard(call, call.message.chat.id, call.from_user.id):
        return
    await call.answer("Cancelled.")
    await call.message.edit_text(
        couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "no one was promoted")]),
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "promoteall_do")
async def cb_promoteall_do(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    chat_id = call.message.chat.id
    if not await _admin_mass_guard(call, chat_id, call.from_user.id):
        return
    if chat_id in _admin_mass_running:
        return await call.answer(style.reply_line("mass_running"), show_alert=True)
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return await call.answer(style.reply_line("bot_not_admin"), show_alert=True)
    _admin_mass_running.add(chat_id)
    couple_search_moderation._MASS_T0[chat_id] = time.monotonic()
    await call.answer("Promoting all eligible members…")
    status = await call.message.edit_text(
        couple_search_moderation._mod_card("⭐", "promote all running", [("⏳", "status", "scanning members…")]),
        parse_mode="HTML",
    )
    boot_config._spawn(_run_promoteall(chat_id, status, call.from_user.id))


async def _run_promoteall(chat_id: int, status, actor_id: int) -> None:
    done = skipped = failed = 0
    stop = await mass_kick_ban._mass_gate(chat_id, actor_id, "can_promote_members")
    if stop:
        return await status.edit_text(
            mass_kick_ban._stop_card({"emoji": "⭐", "title": "promote all"}, stop), parse_mode="HTML"
        )
    try:
        me_id = (await boot_config._bot_me()).id
        admins = await boot_config.bot.get_chat_administrators(chat_id)
        admin_ids = {a.user.id for a in admins}
        # Find creator id
        creator_id = next((a.user.id for a in admins if a.status == "creator"), None)
        members = await members_settings_admin.member_sync.get_group_members(chat_id, scan=True)
        if not members:
            return await status.edit_text(
                couple_search_moderation._mod_card("⭐", "promote all", [("ℹ️", "result", "no known members found")]),
                parse_mode="HTML",
            )
        me = await _bot_member(chat_id)
        if not _can_promote(me):
            return await status.edit_text(
                couple_search_moderation._mod_card(
                    "❌", "promote all", [("⚠️", "status", style.reply_line("need_add_admins"))]
                ),
                parse_mode="HTML",
            )
        grant, _missing = _promotable(me)
        last_update = 0.0
        for count, member in enumerate(members, 1):
            if chat_id in _admin_mass_cancel:
                break
            uid = member.user.id
            if uid in admin_ids or uid == me_id or uid == creator_id or boot_config.is_bot_owner_id(uid):
                skipped += 1
                continue
            if member.status not in {"member", "restricted"}:
                skipped += 1
                continue
            stop = await mass_kick_ban._mass_gate(chat_id, actor_id, "can_promote_members")
            if stop:
                logging.warning("Promote-all in %s stopped: %s", chat_id, stop)
                break
            for _attempt in range(4):
                try:
                    await boot_config.bot.promote_chat_member(chat_id, uid, can_promote_members=True, **grant)
                    done += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(max(1, int(e.retry_after) + 1))
                except TelegramAPIError:
                    failed += 1
                    break
            await asyncio.sleep(0.5)
            now = time.monotonic()
            if count % 10 == 0 and now - last_update >= 5:
                last_update = now
                try:
                    await status.edit_text(
                        couple_search_moderation._mod_card(
                            "⭐",
                            "promote all running",
                            [
                                ("✅", "promoted", f"<b>{done}</b>"),
                                ("⚠️", "failed", f"<b>{failed}</b>"),
                                ("🔎", "checked", f"<b>{count}/{len(members)}</b>"),
                            ],
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
        await status.edit_text(
            couple_search_moderation._mod_card_timed(
                chat_id,
                "⭐",
                "promote all done",
                [
                    ("✅", "promoted", f"<b>{done}</b>"),
                    ("💤", "skipped", f"<b>{skipped}</b>"),
                    ("⚠️", "failed", f"<b>{failed}</b>"),
                ],
                "Stopped early with /stop." if chat_id in _admin_mass_cancel else "Done.",
            ),
            parse_mode="HTML",
        )
    except Exception as e:
        try:
            await status.edit_text(members_settings_admin.admin_rights._oops_note(e, "admin mass"), parse_mode="HTML")
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    finally:
        _admin_mass_running.discard(chat_id)
        await member_store.release(chat_id)
        _admin_mass_cancel.discard(chat_id)


# ── /demoteall ───────────────────────────────────────────────────────────────


@boot_config.dp.message(Command("demoteall", ignore_mention=False))
async def cmd_demoteall(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not await _admin_mass_guard(message, message.chat.id, message.from_user.id):
        return
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if message.chat.id in _admin_mass_running:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "⏳", style.reply_line("mass_running")
            ),
            parse_mode="HTML",
        )
    if await couple_search_moderation._need_rights(message, "can_promote_members"):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Yes, Demote All", callback_data="demoteall_do"),
                InlineKeyboardButton(text="❌ Cancel", callback_data="demoteall_cancel"),
            ]
        ]
    )
    await message.reply(
        couple_search_moderation._mod_card(
            "⬇️",
            "demote all confirmation",
            [
                ("⚠️", "action", "All bot-promoted admins will have their privileges removed."),
                ("🛡", "safe", "group creator is never touched"),
                ("📡", "scope", "admins Mikasa has seen"),
            ],
            "Are you sure?",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data == "demoteall_cancel")
async def cb_demoteall_cancel(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    if not await _admin_mass_guard(call, call.message.chat.id, call.from_user.id):
        return
    await call.answer("Cancelled.")
    await call.message.edit_text(
        couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "no one was demoted")]),
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "demoteall_do")
async def cb_demoteall_do(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    chat_id = call.message.chat.id
    if not await _admin_mass_guard(call, chat_id, call.from_user.id):
        return
    if chat_id in _admin_mass_running:
        return await call.answer(style.reply_line("mass_running"), show_alert=True)
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return await call.answer(style.reply_line("bot_not_admin"), show_alert=True)
    _admin_mass_running.add(chat_id)
    couple_search_moderation._MASS_T0[chat_id] = time.monotonic()
    await call.answer("Demoting all eligible admins…")
    status = await call.message.edit_text(
        couple_search_moderation._mod_card("⬇️", "demote all running", [("⏳", "status", "scanning admins…")]),
        parse_mode="HTML",
    )
    boot_config._spawn(_run_demoteall(chat_id, status))


async def _run_demoteall(chat_id: int, status) -> None:
    done = skipped = failed = 0
    try:
        me_id = (await boot_config._bot_me()).id
        admins = await boot_config.bot.get_chat_administrators(chat_id)
        last_update = 0.0
        total = len(admins)
        for count, admin in enumerate(admins, 1):
            if chat_id in _admin_mass_cancel:
                break
            uid = admin.user.id
            # Never demote: creator, Mikasa itself, or trusted owner IDs. Other bot admins are attempted too.
            if admin.status == "creator" or uid == me_id or boot_config.is_bot_owner_id(uid):
                skipped += 1
                continue
            for _attempt in range(4):
                try:
                    await boot_config.bot.promote_chat_member(
                        chat_id,
                        uid,
                        is_anonymous=False,
                        can_manage_chat=False,
                        can_manage_video_chats=False,
                        can_restrict_members=False,
                        can_promote_members=False,
                        can_change_info=False,
                        can_delete_messages=False,
                        can_invite_users=False,
                        can_pin_messages=False,
                        can_manage_topics=False,
                    )
                    done += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(max(1, int(e.retry_after) + 1))
                except TelegramAPIError:
                    failed += 1
                    break
            await asyncio.sleep(0.5)
            now = time.monotonic()
            if count % 5 == 0 and now - last_update >= 5:
                last_update = now
                try:
                    await status.edit_text(
                        couple_search_moderation._mod_card(
                            "⬇️",
                            "demote all running",
                            [
                                ("✅", "demoted", f"<b>{done}</b>"),
                                ("⚠️", "failed", f"<b>{failed}</b>"),
                                ("🔎", "checked", f"<b>{count}/{total}</b>"),
                            ],
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
        await status.edit_text(
            couple_search_moderation._mod_card_timed(
                chat_id,
                "⬇️",
                "demote all done",
                [
                    ("✅", "demoted", f"<b>{done}</b>"),
                    ("💤", "skipped (creator/bot)", f"<b>{skipped}</b>"),
                    ("⚠️", "failed", f"<b>{failed}</b>"),
                ],
                "Stopped early with /stop." if chat_id in _admin_mass_cancel else "Done.",
            ),
            parse_mode="HTML",
        )
    except Exception as e:
        try:
            await status.edit_text(members_settings_admin.admin_rights._oops_note(e, "admin mass"), parse_mode="HTML")
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    finally:
        _admin_mass_running.discard(chat_id)
        await member_store.release(chat_id)
        _admin_mass_cancel.discard(chat_id)


# ════════════════════════════════════════════════════════════
#  END MASS ADMIN COMMANDS
# ════════════════════════════════════════════════════════════

_PROMOTE_RIGHTS = (
    "can_manage_chat",
    "can_manage_video_chats",
    "can_restrict_members",
    "can_change_info",
    "can_delete_messages",
    "can_invite_users",
    "can_pin_messages",
)
_bot_member_cache: dict[int, tuple[float, object]] = {}


async def _bot_member(chat_id: int):
    """Mikasa's own membership in this chat, i.e. the rights she really holds. Cached for 30 seconds."""
    cached = _bot_member_cache.get(chat_id)
    if cached and time.time() - cached[0] < 30:
        return cached[1]
    try:
        member = await boot_config.bot.get_chat_member(chat_id, (await boot_config._bot_me()).id)
    except TelegramAPIError:
        return None
    _bot_member_cache[chat_id] = (time.time(), member)
    return member


def _can_promote(member) -> bool:
    return (
        member is not None
        and member.status in ("administrator", "creator")
        and (member.status == "creator" or bool(getattr(member, "can_promote_members", False)))
    )


def _promotable(member) -> tuple[dict, list[str]]:
    """Rights Mikasa may hand out: only the ones she holds herself (Telegram rejects the rest)."""
    if member.status == "creator":
        return {k: True for k in _PROMOTE_RIGHTS}, []
    grant = {k: True for k in _PROMOTE_RIGHTS if getattr(member, k, False)}
    missing = [k.replace("can_", "").replace("_", " ") for k in _PROMOTE_RIGHTS if k not in grant]
    return grant, missing
