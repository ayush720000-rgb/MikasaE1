"""/lockall, /unlockall, /mentionmode and /welcome.

Part of bot/mikasa_parts/mass_actions_members/ (one of several parts)."""

import asyncio

from aiogram import F
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions

from .. import boot_config
from .. import style
from .. import bits_storage
from .. import members_settings_admin
from .. import couple_search_moderation
from . import admin_mass


# ── /lockall ─────────────────────────────────────────────────────────────────


@boot_config.dp.message(Command("lockall", ignore_mention=False))
async def cmd_lockall(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not await admin_mass._regular_mod_guard(message, message.chat.id, message.from_user.id):
        return
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔒 Yes, Lock Group", callback_data="lockall_do"),
                InlineKeyboardButton(text="❌ Cancel", callback_data="lockall_cancel"),
            ]
        ]
    )
    await message.reply(
        couple_search_moderation._mod_card(
            "🔒",
            "lock group confirmation",
            [
                ("⚠️", "action", "Members will be restricted from sending messages."),
                ("💾", "note", "Current permissions are saved for /unlockall."),
                ("⛔", "restore", "Use /unlockall to restore."),
            ],
            "Are you sure?",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data == "lockall_cancel")
async def cb_lockall_cancel(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    if not await admin_mass._regular_mod_guard(call, call.message.chat.id, call.from_user.id):
        return
    await call.answer("Cancelled.")
    await call.message.edit_text(
        couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "group is unchanged")]),
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "lockall_do")
async def cb_lockall_do(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    chat_id = call.message.chat.id
    if not await admin_mass._regular_mod_guard(call, chat_id, call.from_user.id):
        return
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return await call.answer(style.reply_line("bot_not_admin"), show_alert=True)
    await call.answer("Locking group…")
    try:
        chat = await boot_config.bot.get_chat(chat_id)
        # Save existing permissions
        existing = chat.permissions or ChatPermissions()
        admin_mass._saved_permissions[chat_id] = existing
        # Apply full lock
        locked = ChatPermissions(
            can_send_messages=False,
            can_send_audios=False,
            can_send_documents=False,
            can_send_photos=False,
            can_send_videos=False,
            can_send_video_notes=False,
            can_send_voice_notes=False,
            can_send_polls=False,
            can_send_other_messages=False,
            can_add_web_page_previews=False,
            can_change_info=False,
            can_invite_users=False,
            can_pin_messages=False,
            can_manage_topics=False,
        )
        await boot_config.bot.set_chat_permissions(chat_id, locked)
        await call.message.edit_text(
            couple_search_moderation._mod_card(
                "🔒",
                "group locked",
                [
                    ("✅", "status", "Members can no longer send messages."),
                    ("💾", "saved", "Previous permissions saved — use /unlockall to restore."),
                ],
            ),
            parse_mode="HTML",
        )
    except TelegramRetryAfter as e:
        await asyncio.sleep(max(1, int(e.retry_after) + 1))
        await call.message.edit_text(
            members_settings_admin.admin_rights._mod_note("⚠️", style.reply_line("retry")),
            parse_mode="HTML",
        )
    except TelegramAPIError as e:
        await call.message.edit_text(members_settings_admin.admin_rights._oops_note(e, "lock"), parse_mode="HTML")


# ── /unlockall ────────────────────────────────────────────────────────────────


@boot_config.dp.message(Command("unlockall", ignore_mention=False))
async def cmd_unlockall(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not await admin_mass._regular_mod_guard(message, message.chat.id, message.from_user.id):
        return
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔓 Yes, Unlock Group", callback_data="unlockall_do"),
                InlineKeyboardButton(text="❌ Cancel", callback_data="unlockall_cancel"),
            ]
        ]
    )
    saved = admin_mass._saved_permissions.get(message.chat.id)
    note = (
        "Saved permissions will be restored exactly."
        if saved
        else "No saved permissions found — will restore Telegram defaults."
    )
    await message.reply(
        couple_search_moderation._mod_card(
            "🔓",
            "unlock group confirmation",
            [("💾", "restore", note)],
            "Are you sure?",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data == "unlockall_cancel")
async def cb_unlockall_cancel(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    if not await admin_mass._regular_mod_guard(call, call.message.chat.id, call.from_user.id):
        return
    await call.answer("Cancelled.")
    await call.message.edit_text(
        couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "group is unchanged")]),
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "unlockall_do")
async def cb_unlockall_do(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    chat_id = call.message.chat.id
    if not await admin_mass._regular_mod_guard(call, chat_id, call.from_user.id):
        return
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return await call.answer(style.reply_line("bot_not_admin"), show_alert=True)
    await call.answer("Unlocking group…")
    try:
        saved = admin_mass._saved_permissions.pop(chat_id, None)
        perms = (
            saved
            if saved is not None
            else ChatPermissions(
                can_send_messages=True,
                can_send_audios=True,
                can_send_documents=True,
                can_send_photos=True,
                can_send_videos=True,
                can_send_video_notes=True,
                can_send_voice_notes=True,
                can_send_polls=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
                can_change_info=False,
                can_invite_users=True,
                can_pin_messages=False,
            )
        )
        await boot_config.bot.set_chat_permissions(chat_id, perms)
        source_note = (
            "Restored your saved permissions."
            if saved is not None
            else "No saved permissions — restored Telegram defaults."
        )
        await call.message.edit_text(
            couple_search_moderation._mod_card(
                "🔓",
                "group unlocked",
                [("✅", "status", "Members can send messages again."), ("💾", "note", source_note)],
            ),
            parse_mode="HTML",
        )
    except TelegramRetryAfter as e:
        await asyncio.sleep(max(1, int(e.retry_after) + 1))
        await call.message.edit_text(
            members_settings_admin.admin_rights._mod_note("⚠️", style.reply_line("retry")),
            parse_mode="HTML",
        )
    except TelegramAPIError as e:
        await call.message.edit_text(members_settings_admin.admin_rights._oops_note(e, "unlock"), parse_mode="HTML")


# ── /mentionmode — toggle clickable mentions ─────────────────────────────────


@boot_config.dp.message(Command("mentionmode", ignore_mention=False))
async def cmd_mentionmode(message: Message):
    """Toggle clickable ID mentions in welcomes and /start on or off for this group."""
    if message.from_user is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(style.reply_line("groups_only"), parse_mode="HTML")
    if (
        not await members_settings_admin.admin_rights.is_admin(message.chat.id, message.from_user.id)
        and message.from_user.id != boot_config.OWNER_ID
    ):
        return await message.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
    current = members_settings_admin.mentions_members._clickable_mentions_enabled(message.chat.id)
    new_val = not current
    async with bits_storage.bits_config.bits_lock:
        members_settings_admin.mentions_members._set_clickable_mentions(message.chat.id, new_val)
    state = "✅ <b>enabled</b>" if new_val else "❌ <b>disabled</b>"
    await message.reply(
        f"🔗 Clickable mentions in welcomes: {state}\n"
        f"<i>New members joining will {'get a clickable name link' if new_val else 'see plain bold name'}.</i>",
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("welcome", ignore_mention=False))
async def cmd_welcome(message: Message):
    """Enable or disable short new-member welcome messages for this group."""
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply("Use /welcome on or /welcome off in a group.", parse_mode="HTML")
    if message.from_user is None:
        return
    if (
        not await members_settings_admin.admin_rights.is_admin(message.chat.id, message.from_user.id)
        and message.from_user.id != boot_config.OWNER_ID
    ):
        return await message.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
    args = (message.text or "").split()
    if len(args) != 2 or args[1].lower() not in {"on", "off"}:
        state = "on" if members_settings_admin.mentions_members._welcome_enabled(message.chat.id) else "off"
        return await message.reply(
            f"<blockquote>🌸 <b>{bits_storage.bits_config._small_caps('welcome messages')}</b>\n"
            f"Status: <b>{state}</b>\nUse <code>/welcome on</code> or <code>/welcome off</code>.</blockquote>",
            parse_mode="HTML",
        )
    enabled = args[1].lower() == "on"
    async with bits_storage.bits_config.bits_lock:
        members_settings_admin.mentions_members._set_welcome_enabled(message.chat.id, enabled)
    state = "enabled" if enabled else "disabled"
    await message.reply(
        f"<blockquote>🌸 <b>{bits_storage.bits_config._small_caps('welcome messages')}</b> {('✅' if enabled else '🔕')}\n"
        f"New-member welcomes are now <b>{state}</b>.</blockquote>",
        parse_mode="HTML",
    )
