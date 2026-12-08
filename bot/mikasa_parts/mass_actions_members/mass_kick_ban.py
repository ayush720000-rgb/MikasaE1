"""Mass kick and ban: the gate, progress card, run loop and cancel.

Part of bot/mikasa_parts/mass_actions_members/ (one of several parts)."""

import asyncio
import html
import logging
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import style
from .. import member_store
from .. import members_settings_admin
from .. import couple_search_moderation


# ── Member tracking bootstrap (when Mikasa is added / made admin) ───────────


async def _bootstrap_members(chat_id: int) -> tuple[int | None, int]:
    """Record every admin right away; return (telegram member count, tracked)."""
    try:
        for a in await boot_config.bot.get_chat_administrators(chat_id):
            members_settings_admin.mentions_members.record_member(chat_id, a.user)
    except Exception as e:
        logging.warning("Could not bootstrap admins for %s: %s", chat_id, e)
    await members_settings_admin.member_sync._mtproto_sync(chat_id)
    total = None
    try:
        total = await boot_config.bot.get_chat_member_count(chat_id)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    return total, len(boot_config.seen_members.get(chat_id, {}))


# ── Mass actions: /kickall (remove, can rejoin) vs /banall (permanent) ──────
MASS_MODES = {
    "kick": {
        "title": "kick all",
        "emoji": "👢",
        "permanent": False,
        "cb": "kickall_do",
        "warn": "Known non-admin members will be <b>removed</b> (not banned) and can rejoin with an invite link.",
    },
    "ban": {
        "title": "ban all",
        "emoji": "🔨",
        "permanent": True,
        "cb": "banall_do",
        "warn": "Known non-admin members will be <b>permanently banned</b> and cannot rejoin on their own.",
    },
}
_mass_running: set[int] = set()
_mass_cancel: set[int] = set()  # /stop sets this to abort a running mass action
_kickall_running = _mass_running  # backwards compatible name

# ── Authorisation for mass actions ──────────────────────────────────────────
# A mass action scans members (MTProto, with the account's API_ID/API_HASH) and then acts on each one.
# So it is checked before the scan, and again before every action. Every check fails closed, and a
# check that just passed is trusted for a few seconds so a long run does not call Telegram per member.
_GATE_TTL = 5.0
_gate_at: dict[tuple[int, int, str], float] = {}


async def _mass_gate(chat_id: int, actor_id: int, right: str = "can_restrict_members") -> str | None:
    """None when the action may go ahead. Otherwise the reason it must stop."""
    key = (chat_id, actor_id, right)
    if time.monotonic() - _gate_at.get(key, -1e9) < _GATE_TTL:
        return None
    if not await members_settings_admin.mentions_members._verify_mass_actor(chat_id, actor_id):
        return "the person who started it is no longer the group creator"
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return "I am no longer an admin in this group"
    try:
        me = await boot_config._bot_me()
        member = await boot_config.bot.get_chat_member(chat_id, me.id)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return "I could not confirm my rights just now"
    if member.status != "creator" and not (member.status == "administrator" and getattr(member, right, False)):
        return "I no longer have the right this action needs"
    _gate_at[key] = time.monotonic()
    return None


def _stop_card(cfg: dict, reason: str) -> str:
    return couple_search_moderation._mod_card(
        cfg["emoji"], cfg["title"], [("🛑", "stopped", html.escape(reason))], "Nothing else was changed."
    )


async def _mass_prompt(message: Message, mode: str):
    cfg = MASS_MODES[mode]
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not await members_settings_admin.mentions_members._verify_mass_actor(message.chat.id, message.from_user.id):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🚫", style.reply_line("creator_only")
            ),
            parse_mode="HTML",
        )
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    missing = await couple_search_moderation._bot_missing_right(message.chat.id, "can_restrict_members")
    if missing:
        return await message.reply(couple_search_moderation._rights_note(missing), parse_mode="HTML")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Yes, Proceed", callback_data=cfg["cb"], style="danger"),
                InlineKeyboardButton(text="❌ Cancel", callback_data="kickall_cancel", style="primary"),
            ]
        ]
    )
    await message.reply(
        couple_search_moderation._mod_card(
            cfg["emoji"],
            cfg["title"] + " confirmation",
            [
                ("⚠️", "action", cfg["warn"]),
                ("🛡", "safe", "admins and bots"),
                ("📡", "scope", "members Mikasa has seen"),
            ],
            "Are you sure?",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.message(Command("kickall", ignore_mention=False))
async def cmd_kickall(message: Message):
    if await couple_search_moderation._refuse_in_dm(message):
        return
    await _mass_prompt(message, "kick")


@boot_config.dp.message(Command("banall", ignore_mention=False))
async def cmd_banall(message: Message):
    if await couple_search_moderation._refuse_in_dm(message):
        return
    await _mass_prompt(message, "ban")


async def _mass_callback(call: CallbackQuery, mode: str):
    if call.message is None:
        return await call.answer(style.reply_line("expired"), show_alert=True)
    chat_id = call.message.chat.id
    uid = call.from_user.id
    if not await members_settings_admin.mentions_members._verify_mass_actor(chat_id, uid):
        return await call.answer(style.reply_line("creator_only"), show_alert=True)
    if chat_id in _mass_running:
        return await call.answer(style.reply_line("mass_running"), show_alert=True)
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return await call.answer(style.reply_line("bot_not_admin"), show_alert=True)
    missing = await couple_search_moderation._bot_missing_right(chat_id, "can_restrict_members")
    if missing:
        return await call.message.reply(couple_search_moderation._rights_note(missing), parse_mode="HTML")
    _mass_running.add(chat_id)
    couple_search_moderation._rights_block.pop(chat_id, None)
    couple_search_moderation._MASS_T0[chat_id] = time.monotonic()
    try:
        await call.answer("Starting now…")
        await _run_mass(call, chat_id, mode)
    finally:
        _mass_running.discard(chat_id)
        await member_store.release(chat_id)
        _mass_cancel.discard(chat_id)
        couple_search_moderation._rights_block.pop(chat_id, None)


@boot_config.dp.callback_query(F.data == "kickall_do")
async def cb_kickall_do(call: CallbackQuery):
    await _mass_callback(call, "kick")


@boot_config.dp.callback_query(F.data == "banall_do")
async def cb_banall_do(call: CallbackQuery):
    await _mass_callback(call, "ban")


def _scope_hint() -> str:
    """Tell the owner why a mass action found nobody: the bot login only sees admins and bots."""
    from . import zombies_members

    if zombies_members._mt_is_user:
        return ""
    return ". I can only see admins and bots here, so some members may be missing"


async def _run_mass(call: CallbackQuery, chat_id: int, mode: str):
    cfg = MASS_MODES[mode]
    permanent = cfg["permanent"]
    actor_id = call.from_user.id
    stop = await _mass_gate(chat_id, actor_id)
    if stop:
        return await call.message.edit_text(_stop_card(cfg, stop), parse_mode="HTML")
    status = await call.message.edit_text(
        couple_search_moderation._mod_card(
            cfg["emoji"], cfg["title"] + " running", [("⏳", "status", "scanning known members...")]
        ),
        parse_mode="HTML",
    )
    done = skipped_admins = skipped_other = failed = 0
    stop_reason: dict = {}
    try:
        admin_ids = {a.user.id for a in await boot_config.bot.get_chat_administrators(chat_id)}
        me_id = (await boot_config._bot_me()).id
        members = await members_settings_admin.member_sync.get_group_members(chat_id, scan=True)
        if not members:
            return await status.edit_text(
                couple_search_moderation._mod_card(
                    cfg["emoji"],
                    cfg["title"],
                    [("ℹ️", "result", "no known active members found" + _scope_hint())],
                ),
                parse_mode="HTML",
            )

        async def work():
            nonlocal done, skipped_admins, skipped_other, failed
            last = 0.0
            for count, member in enumerate(members, start=1):
                if couple_search_moderation._mass_halted(chat_id):
                    break
                mid = member.user.id
                if mid in admin_ids or boot_config.is_bot_owner_id(mid):
                    skipped_admins += 1
                    continue
                if mid in (
                    me_id,
                    members_settings_admin.admin_rights.ANON_ADMIN_ID,
                    members_settings_admin.admin_rights.CHANNEL_BOT_ID,
                    777000,
                ):
                    skipped_other += 1
                    continue
                if member.status not in {"member", "restricted"} or (
                    member.status == "restricted" and not getattr(member, "is_member", True)
                ):
                    skipped_other += 1
                    continue
                stop = await _mass_gate(chat_id, actor_id)
                if stop:
                    stop_reason["text"] = stop
                    break
                if await couple_search_moderation._remove_member(chat_id, mid, permanent):
                    done += 1
                else:
                    failed += 1
                await asyncio.sleep(0.35)
                now = time.monotonic()
                if count % 25 == 0 and now - last >= 5:
                    last = now
                    try:
                        await status.edit_text(
                            couple_search_moderation._mod_card(
                                cfg["emoji"],
                                cfg["title"] + " running",
                                [
                                    ("✅", "done", f"<b>{done}</b>"),
                                    ("⚠️", "failed", f"<b>{failed}</b>"),
                                    ("🔎", "checked", f"<b>{count}/{len(members)}</b>"),
                                ],
                            ),
                            parse_mode="HTML",
                        )
                    except Exception:
                        logging.warning("Unexpected error in %s", __name__, exc_info=True)

        await asyncio.wait_for(work(), timeout=900.0)
        footer = f"Stopped: {stop_reason['text']}." if stop_reason.get("text") else None
    except asyncio.TimeoutError:
        footer = style.reply_line("timed_out")
    except Exception as e:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await status.edit_text(
            members_settings_admin.admin_rights._oops_note(e, "mass kick/ban"), parse_mode="HTML"
        )
    if chat_id in couple_search_moderation._rights_block:
        return await status.edit_text(
            couple_search_moderation._rights_stop_card(
                cfg["emoji"], cfg["title"], couple_search_moderation._rights_block[chat_id], done, failed
            ),
            parse_mode="HTML",
        )
    verb = "banned" if permanent else "kicked"
    await status.edit_text(
        couple_search_moderation._mod_card_timed(
            chat_id,
            cfg["emoji"],
            cfg["title"] + " done",
            [
                ("✅", verb, f"<b>{done}</b>"),
                ("🛡", "admins skipped", f"<b>{skipped_admins}</b>"),
                ("💤", "inactive skipped", f"<b>{skipped_other}</b>"),
                ("⚠️", "failed", f"<b>{failed}</b>"),
            ],
            (
                "Stopped early with /stop."
                if chat_id in _mass_cancel
                else footer or "Only members Mikasa has seen were considered."
            ),
        ),
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "kickall_cancel")
async def cb_kickall_cancel(call: CallbackQuery):
    if call.message is None:
        return await call.answer(style.reply_line("expired"), show_alert=True)
    if not await members_settings_admin.mentions_members._verify_mass_actor(call.message.chat.id, call.from_user.id):
        return await call.answer(style.reply_line("creator_only"), show_alert=True)
    await call.answer("Cancelled.")
    await call.message.edit_text(
        couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "everyone is safe")]), parse_mode="HTML"
    )


async def silent_scan_known_groups() -> None:
    """On restart: quietly record the members of every group Mikasa is already in. Nothing is posted."""
    from .. import spaces_registry

    if not members_settings_admin.mentions_members.MEMBER_TRACKING:
        return
    await asyncio.sleep(20)  # let the bot finish starting first
    for chat_id in [int(c) for c in list(spaces_registry.bot_groups)]:
        try:
            await _bootstrap_members(chat_id)
        except Exception:
            logging.warning("Restart scan failed for %s", chat_id, exc_info=True)
        finally:
            await member_store.release(chat_id)
        await asyncio.sleep(3)  # one group at a time, so Telegram does not rate-limit the bot
