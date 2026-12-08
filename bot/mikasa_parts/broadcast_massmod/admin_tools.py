"""kickme, spurge, pins, admin list, reports and unbanall.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts)."""

import asyncio
import logging
import time

from aiogram import F
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import style
from .. import member_store
from .. import bits_storage
from .. import members_settings_admin
from .. import couple_search_moderation
from .. import spaces_registry
from ..lazy import LazyModule
from . import shared_state

mass_actions_members = LazyModule("bot.mikasa_parts", "mass_actions_members")


@boot_config.dp.message(Command("kickme", ignore_mention=False))
async def cmd_kickme(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    me = message.from_user
    if me is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if boot_config.is_bot_owner_id(me.id) or await members_settings_admin.admin_rights.is_admin(message.chat.id, me.id):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("🛡", style.reply_line("admin_kickme")), parse_mode="HTML"
        )
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if not await couple_search_moderation._remove_member(message.chat.id, me.id, permanent=False):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "❌", style.reply_line("no_rights")
            ),
            parse_mode="HTML",
        )
    await message.reply(
        couple_search_moderation._mod_card(
            "👋",
            "bye bye",
            [("👤", "user", members_settings_admin.mentions_members.make_mention(me.id, me.full_name))],
            "You can come back with an invite link.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("spurge", ignore_mention=False))
async def cmd_spurge(message: Message):
    if await shared_state._mod_target_free(message, caller_right="can_delete_messages") is None:
        return
    if not message.reply_to_message:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", style.reply_line("spurge_reply_needed")
            ),
            parse_mode="HTML",
        )
    if await couple_search_moderation._need_rights(message, "can_delete_messages"):
        return
    end_id = message.message_id
    start_id = max(message.reply_to_message.message_id, end_id - shared_state.PURGE_MAX_MESSAGES + 1)
    ids = list(range(start_id, end_id + 1))
    for i in range(0, len(ids), 100):
        batch = ids[i : i + 100]
        if not await couple_search_moderation._api_retry(
            lambda b=batch: boot_config.bot.delete_messages(message.chat.id, b)
        ):
            for msg_id in batch:
                try:
                    await boot_config.bot.delete_message(message.chat.id, msg_id)
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)


@boot_config.dp.message(Command("pin", ignore_mention=False))
async def cmd_pin(message: Message):
    if await shared_state._mod_target_free(message) is None:
        return
    if await couple_search_moderation._need_rights(message, "can_pin_messages"):
        return
    reply = message.reply_to_message
    if reply is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("ℹ️", style.reply_line("pin_reply_needed")),
            parse_mode="HTML",
        )
    silent = any(t.lower() == "silent" for t in (message.text or "").split()[1:])
    try:
        await boot_config.bot.pin_chat_message(message.chat.id, reply.message_id, disable_notification=silent)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Pin", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "📌",
            "message pinned",
            [
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
                ("🔔", "notify", bits_storage.bits_config._small_caps("silent" if silent else "everyone")),
            ],
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("unpin", ignore_mention=False))
async def cmd_unpin(message: Message):
    if await shared_state._mod_target_free(message) is None:
        return
    if await couple_search_moderation._need_rights(message, "can_pin_messages"):
        return
    reply = message.reply_to_message
    try:
        if reply is not None:
            await boot_config.bot.unpin_chat_message(message.chat.id, reply.message_id)
        else:
            await boot_config.bot.unpin_chat_message(message.chat.id)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Unpin", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "📍",
            "message unpinned",
            [("🛡", "by", couple_search_moderation._actor_mention(message))],
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("unpinall", ignore_mention=False))
async def cmd_unpinall(message: Message):
    if await shared_state._mod_target_free(message) is None:
        return
    if await couple_search_moderation._need_rights(message, "can_pin_messages"):
        return
    try:
        await boot_config.bot.unpin_all_chat_messages(message.chat.id)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Unpin all", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "📌",
            "all unpinned",
            [("🛡", "by", couple_search_moderation._actor_mention(message))],
        ),
        parse_mode="HTML",
    )


_ADMIN_MENTION_CAP = 40


async def _admin_mentions(chat_id: int) -> str:
    """
    Mentions every non-bot admin with a VISIBLE clickable name. Telegram only sends a
    notification for mentions that have visible text, so zero-width (invisible) links
    do not ping anyone. Capped so the message stays under Telegram's length limit.
    """
    admins = [a for a in await boot_config.bot.get_chat_administrators(chat_id) if not a.user.is_bot]
    if not admins:
        return ""
    shown = admins[:_ADMIN_MENTION_CAP]
    text = " " + " ".join(
        members_settings_admin.mentions_members.make_mention(a.user.id, a.user.full_name or "Admin") for a in shown
    )
    if len(admins) > len(shown):
        text += f" <i>+{len(admins) - len(shown)} more</i>"
    return text


@boot_config.dp.message(Command("adminlist", ignore_mention=False))
async def cmd_adminlist(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    try:
        admins = await boot_config.bot.get_chat_administrators(message.chat.id)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Admin list", e), parse_mode="HTML")
    lines = "\n".join(
        f"• {members_settings_admin.mentions_members.make_mention(a.user.id, a.user.full_name)}"
        + (" 🤖" if a.user.is_bot else "")
        for a in admins
    )
    await message.reply(
        f"<blockquote>👑 <b>{bits_storage.bits_config._small_caps('admin list')}</b>\n━━━━━━━━━━━━━━\n{lines}</blockquote>",
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("report", ignore_mention=False))
async def cmd_report(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    reply = message.reply_to_message
    if reply is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", style.reply_line("report_reply_needed")
            ),
            parse_mode="HTML",
        )
    try:
        mentions = await _admin_mentions(message.chat.id)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Report", e), parse_mode="HTML")
    await reply.reply(
        f"<blockquote>📣 <b>{bits_storage.bits_config._small_caps('report')}</b>\n━━━━━━━━━━━━━━\n"
        f"• <b>Reported by</b> : {couple_search_moderation._actor_mention(message)}\n"
        f"• <b>Admins</b> : {members_settings_admin.admin_rights._sc_html('notified')} 🔔{mentions}</blockquote>",
        parse_mode="HTML",
    )


@boot_config.dp.message(F.text.regexp(r"(?i)^@admins?(\s|$)"))
async def cmd_at_admin(message: Message):
    if message.from_user is None or message.chat.type not in ("group", "supergroup"):
        return
    try:
        mentions = await _admin_mentions(message.chat.id)
    except TelegramAPIError:
        return
    await message.reply(
        f"<blockquote>📣 <b>{bits_storage.bits_config._small_caps('admins called')}</b>\n━━━━━━━━━━━━━━\n"
        f"• <b>Called by</b> : {couple_search_moderation._actor_mention(message)}\n• 🔔 {members_settings_admin.admin_rights._sc_html('admins notified')}{mentions}</blockquote>",
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("unbanall", ignore_mention=False))
async def cmd_unbanall(message: Message):
    if await couple_search_moderation._refuse_in_dm(message):
        return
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
    chat_id = message.chat.id
    if chat_id in mass_actions_members.mass_kick_ban._mass_running:
        return await message.reply(members_settings_admin.admin_rights.MASS_RUNNING_TEXT, parse_mode="HTML")
    missing = await couple_search_moderation._bot_missing_right(chat_id, "can_restrict_members")
    if missing:
        return await message.reply(couple_search_moderation._rights_note(missing), parse_mode="HTML")
    mass_actions_members.mass_kick_ban._mass_running.add(chat_id)
    couple_search_moderation._rights_block.pop(chat_id, None)
    couple_search_moderation._MASS_T0[chat_id] = time.monotonic()
    try:
        status = await message.reply(
            couple_search_moderation._mod_card("🕊", "unban all", [("⏳", "status", "looking for banned users...")]),
            parse_mode="HTML",
        )
        # Bot API cannot list bans, so check everyone Mikasa has seen in this chat, plus
        # Telegram's own ban list when an MTProto session is configured. Each candidate's
        # ban status is then read from Telegram, so bans from any admin are found.
        silent_scan = await members_settings_admin.member_sync._mtproto_sync(chat_id)
        candidates = (
            set(boot_config.seen_members.get(chat_id, {}))
            | set(members_settings_admin.mod_target.seen_bots.get(chat_id, {}))
            | await spaces_registry._user_kicked_ids(chat_id)
        )
        unbanned = failed = checked = 0
        for index, uid in enumerate(sorted(candidates), start=1):
            if couple_search_moderation._mass_halted(chat_id):
                break
            try:
                member = await boot_config.bot.get_chat_member(chat_id, uid)
                checked += 1
                if member.status != "kicked":
                    continue
            except TelegramRetryAfter as e:
                await asyncio.sleep(max(1, int(e.retry_after) + 1))
                failed += 1
                continue
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                failed += 1
                continue
            if await couple_search_moderation._api_retry(
                lambda u=uid: boot_config.bot.unban_chat_member(chat_id, u, only_if_banned=True), chat_id=chat_id
            ):
                unbanned += 1
            else:
                failed += 1
            if index % 40 == 0:
                try:
                    await status.edit_text(
                        couple_search_moderation._mod_card(
                            "🕊",
                            "unban all",
                            [("🔎", "checked", f"<b>{checked}</b>"), ("✅", "unbanned", f"<b>{unbanned}</b>")],
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
            await asyncio.sleep(0.05)
        if chat_id in couple_search_moderation._rights_block:
            return await status.edit_text(
                couple_search_moderation._rights_stop_card(
                    "🕊", "unban all", couple_search_moderation._rights_block[chat_id], unbanned, failed
                ),
                parse_mode="HTML",
            )
        await status.edit_text(
            couple_search_moderation._mod_card_timed(
                chat_id,
                "🕊",
                "unban all done",
                [
                    ("✅", "unbanned", f"<b>{unbanned}</b>"),
                    ("🔎", "users checked", f"<b>{checked}</b>"),
                    ("⚠️", "failed", f"<b>{failed}</b>"),
                    ("🛡", "by", couple_search_moderation._actor_mention(message)),
                ],
                "Every ban Mikasa has seen was lifted, no matter who issued it. "
                "For IDs she has never seen, use /unban with the user ID."
                + ("" if silent_scan else " ⚠️ The silent-member scan did not run, so only known members were checked."),
            ),
            parse_mode="HTML",
        )
    finally:
        mass_actions_members.mass_kick_ban._mass_running.discard(chat_id)
        await member_store.release(chat_id)
        mass_actions_members.mass_kick_ban._mass_cancel.discard(chat_id)
