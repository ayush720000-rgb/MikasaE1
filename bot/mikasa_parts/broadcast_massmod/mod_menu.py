"""Moderation menu, duration parsing and the confirmation flows.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts)."""

import html
import logging
import re
import time

from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions

from .. import boot_config
from .. import style
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from .. import couple_search_moderation


# ── Extra moderation: variants, timed actions, pins, admin list and reports ──

MOD_COMMAND_CATEGORIES = (
    (
        "👑",
        "admin",
        (
            ("/promote", "Make a member an admin."),
            ("/demote", "Remove admin powers."),
            ("/adminlist", "Show every admin."),
        ),
    ),
    (
        "🔨",
        "bans & mutes",
        (
            ("/ban · /dban · /sban", "Ban. d = delete the replied message, s = silent."),
            ("/tban <time>", "Timed ban, e.g. 2h."),
            ("/unban", "Lift a ban."),
            ("/mute · /dmute · /smute", "Mute. d = delete the replied message, s = silent."),
            ("/tmute <time>", "Timed mute, e.g. 30m."),
            ("/unmute", "Allow messaging again."),
            ("/kick · /dkick · /skick", "Remove; they can rejoin."),
            ("/kickme", "Leave the group yourself."),
        ),
    ),
    (
        "🧹",
        "purge & deletion",
        (
            ("/purge", "Reply to the first message: delete down to here."),
            ("/spurge", "Same as /purge, silently."),
            ("/del", "Delete the replied message."),
        ),
    ),
    (
        "🗂",
        "gc tools",
        (
            ("/pin", "Reply to pin it. Add silent to skip the alert."),
            ("/unpin", "Unpin the replied or latest message."),
            ("/unpinall", "Unpin every message."),
            ("/report", "Reply to a message to alert the admins."),
            ("@admin", "Type it to alert the admins."),
        ),
    ),
    (
        "⚙️",
        "bulk actions",
        (
            ("/banall", "Ban every tracked member (asks first)."),
            ("/kickall", "Kick every tracked member (asks first)."),
            ("/unbanall", "Lift every ban."),
            ("/delall", "Delete every message, shown first."),
            ("/zombies", "Remove deleted accounts."),
            ("/promoteall", "Promote every tracked member."),
            ("/demoteall", "Demote every admin but you and me."),
            ("/lockall", "Lock the group."),
            ("/unlockall", "Unlock the group."),
        ),
    ),
)
_MOD_BULLETS = ("◆", "➤", "✦", "❖", "✧")  # a different bullet per category, so each reads as its own block


def _mod_section_text() -> str:
    rows = "\n".join(
        f"{_MOD_BULLETS[i]} {emoji} <b>{bits_storage.bits_config._small_caps(title)}</b>  ·  <i>{len(cmds)}</i>"
        for i, (emoji, title, cmds) in enumerate(MOD_COMMAND_CATEGORIES)
    )
    return (
        f"🛡 <b>{bits_storage.bits_config._small_caps('moderation')}</b>\n"
        "━━━━━━━━━━━━━━\n\n"
        f"{rows}\n\n"
        f"💡 <i>{members_settings_admin.admin_rights._sc_html('Tap a category to see its commands.')}</i>"
    )


def _mod_cat_html(index: int) -> str:
    emoji, title, cmds = MOD_COMMAND_CATEGORIES[index]
    bullet = _MOD_BULLETS[index]
    rows = "\n\n".join(
        f"{bullet} <code>{html.escape(usage)}</code>\n   ↳ {members_settings_admin.admin_rights._sc_html(desc)}"
        for usage, desc in cmds
    )
    return f"{emoji} <b>{bits_storage.bits_config._small_caps(title)}</b>\n━━━━━━━━━━━━━━\n<blockquote expandable>{rows}</blockquote>"


def _mod_cat_kb(back_cb: str) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"{emoji} {bits_storage.bits_config._small_caps(title)}", callback_data=f"mod_cat:{i}"
        )
        for i, (emoji, title, _) in enumerate(MOD_COMMAND_CATEGORIES)
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data=back_cb, style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _mod_photo_view(call: CallbackQuery, text: str, keyboard: InlineKeyboardMarkup):
    """Every moderation view keeps the moderation image. Telegram captions max out at 1024 characters,
    so a longer text is split: the image carries the title and the full text follows right under it."""
    plain = re.sub(r"<[^>]+>", "", text)
    if len(plain) <= 1000:
        return await keyboards_assets_start.keyboards.edit_msg(
            call, text, keyboard, photo=keyboards_assets_start.keyboards.MODERATION_IMAGE
        )
    title, _, body = text.partition("\n\n")
    sent = await keyboards_assets_start.keyboards.edit_msg(
        call, title, keyboard, photo=keyboards_assets_start.keyboards.MODERATION_IMAGE
    )
    if sent is not None:
        await sent.answer(body, parse_mode="HTML")
    return sent


_DURATION_RE = re.compile(r"^(\d{1,4})([smhdw])$", re.IGNORECASE)
_DURATION_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def _command_word(message: Message) -> str:
    """The command name typed, without the slash, bot name or arguments (e.g. 'dban')."""
    head = (message.text or "").split(maxsplit=1)[0] if message.text else ""
    return head.lstrip("/").split("@", 1)[0].lower()


def _mod_duration(message: Message) -> int | None:
    """First time token in the command (e.g. 2h, 30m, 7d) as seconds, or None."""
    for token in (message.text or "").split()[1:]:
        found = _DURATION_RE.match(token)
        if found:
            return int(found.group(1)) * _DURATION_UNITS[found.group(2).lower()]
    return None


def _mod_until(seconds: int | None) -> int | None:
    """Telegram needs 30s..366 days from now; anything outside that is treated as permanent."""
    if seconds is None or seconds > 366 * 86400:
        return None
    return int(time.time()) + max(30, seconds)


def _mod_when(seconds: int | None) -> str:
    if seconds is None:
        return "permanent"
    return (
        f"{seconds // 86400}d"
        if seconds >= 86400 and seconds % 86400 == 0
        else (
            f"{seconds // 3600}h"
            if seconds >= 3600 and seconds % 3600 == 0
            else f"{seconds // 60}m"
            if seconds >= 60 and seconds % 60 == 0
            else f"{seconds}s"
        )
    )


async def _mod_silent_clean(message: Message) -> None:
    try:
        await message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


async def _mod_delete_reply(message: Message) -> None:
    reply = message.reply_to_message
    if reply is not None:
        await couple_search_moderation._api_retry(
            lambda: boot_config.bot.delete_message(message.chat.id, reply.message_id)
        )


async def _mod_ban_flow(message: Message, *, silent: bool = False, delete: bool = False, timed: bool = False) -> None:
    seconds = _mod_duration(message) if timed else None
    if timed and seconds is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", "Add a time, e.g. <code>/tban @user 2h</code> (s, m, h, d, w)."
            ),
            parse_mode="HTML",
        )
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members", action="ban")
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "ban", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    if delete:
        await _mod_delete_reply(message)
    until = _mod_until(seconds)
    try:
        await boot_config.bot.ban_chat_member(message.chat.id, target.id, until_date=until)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Ban", e), parse_mode="HTML")
    if silent:
        return await _mod_silent_clean(message)
    await message.reply(
        couple_search_moderation._mod_card(
            "🔨",
            "user banned",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
                (
                    "📌",
                    "type",
                    bits_storage.bits_config._small_caps(
                        "permanent ban" if until is None else f"temp ban · {_mod_when(seconds)}"
                    ),
                ),
            ],
            "Use /unban to let them back in.",
        ),
        parse_mode="HTML",
    )


async def _mod_mute_flow(message: Message, *, silent: bool = False, delete: bool = False, timed: bool = False) -> None:
    seconds = _mod_duration(message) if timed else None
    if timed and seconds is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", "Add a time, e.g. <code>/tmute @user 30m</code> (s, m, h, d, w)."
            ),
            parse_mode="HTML",
        )
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members", action="mute")
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "mute", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    if delete:
        await _mod_delete_reply(message)
    until = _mod_until(seconds)
    try:
        await boot_config.bot.restrict_chat_member(
            message.chat.id,
            target.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until,
        )
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Mute", e), parse_mode="HTML")
    if silent:
        return await _mod_silent_clean(message)
    await message.reply(
        couple_search_moderation._mod_card(
            "🔇",
            "user muted",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
                ("⏱", "duration", bits_storage.bits_config._small_caps(_mod_when(seconds))),
            ],
            "Use /unmute to let them speak again.",
        ),
        parse_mode="HTML",
    )


async def _mod_kick_flow(message: Message, *, silent: bool = False, delete: bool = False) -> None:
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members", action="kick")
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "kick", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    if delete:
        await _mod_delete_reply(message)
    if not await couple_search_moderation._remove_member(message.chat.id, target.id, permanent=False):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("❌", style.reply_line("no_rights")),
            parse_mode="HTML",
        )
    if silent:
        return await _mod_silent_clean(message)
    await message.reply(
        couple_search_moderation._mod_card(
            "👢",
            "user kicked",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
            "They can rejoin with an invite link.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("sban", "dban", ignore_mention=False))
async def cmd_ban_variants(message: Message):
    if await couple_search_moderation._need_rights(message, "can_delete_messages", "can_restrict_members"):
        return
    cmd = _command_word(message)
    await _mod_ban_flow(message, silent=cmd == "sban", delete=cmd == "dban")


@boot_config.dp.message(Command("tban", ignore_mention=False))
async def cmd_tban(message: Message):
    if await couple_search_moderation._need_rights(message, "can_delete_messages", "can_restrict_members"):
        return
    await _mod_ban_flow(message, timed=True)


@boot_config.dp.message(Command("smute", "dmute", ignore_mention=False))
async def cmd_mute_variants(message: Message):
    if await couple_search_moderation._need_rights(message, "can_delete_messages", "can_restrict_members"):
        return
    cmd = _command_word(message)
    await _mod_mute_flow(message, silent=cmd == "smute", delete=cmd == "dmute")


@boot_config.dp.message(Command("tmute", ignore_mention=False))
async def cmd_tmute(message: Message):
    if await couple_search_moderation._need_rights(message, "can_delete_messages", "can_restrict_members"):
        return
    await _mod_mute_flow(message, timed=True)


@boot_config.dp.message(Command("skick", "dkick", ignore_mention=False))
async def cmd_kick_variants(message: Message):
    if await couple_search_moderation._need_rights(message, "can_delete_messages", "can_restrict_members"):
        return
    cmd = _command_word(message)
    await _mod_kick_flow(message, silent=cmd == "skick", delete=cmd == "dkick")
