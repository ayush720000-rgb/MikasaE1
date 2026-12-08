"""Moderation commands: ban, unban, kick, mute, unmute, purge, del.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts)."""

import asyncio
import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message, ChatPermissions

from .. import boot_config
from .. import style
from .. import bits_storage
from .. import members_settings_admin
from .. import couple_search_moderation
from .. import spaces_registry
from . import shared_state


@boot_config.dp.message(Command("ban", ignore_mention=False))
async def cmd_ban(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members", action="ban")
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "ban", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    try:
        await boot_config.bot.ban_chat_member(message.chat.id, target.id)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Ban", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "🔨",
            "user banned",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
                ("📌", "type", bits_storage.bits_config._small_caps("permanent ban")),
            ],
            "Use /unban to let them back in.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("unban", ignore_mention=False))
async def cmd_unban(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(
        message, caller_right="can_restrict_members", need_bot_admin=False, protect_admins=False
    )
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "unban", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    try:
        await boot_config.bot.unban_chat_member(message.chat.id, target.id, only_if_banned=True)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Unban", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "🕊",
            "user unbanned",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
            "They can join the group again.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("kick", ignore_mention=False))
async def cmd_kick(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members", action="kick")
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "kick", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    if not await couple_search_moderation._remove_member(message.chat.id, target.id, permanent=False):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "❌", style.reply_line("no_rights")
            ),
            parse_mode="HTML",
        )
    await message.reply(
        couple_search_moderation._mod_card(
            "👢",
            "user kicked",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
                ("📌", "type", bits_storage.bits_config._small_caps("removed, can rejoin")),
            ],
            "They were not banned and can return with an invite link.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("mute", ignore_mention=False))
async def cmd_mute(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members", action="mute")
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "mute", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    try:
        await boot_config.bot.restrict_chat_member(
            message.chat.id,
            target.id,
            permissions=ChatPermissions(can_send_messages=False),
        )
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Mute", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "🔇",
            "user muted",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
            "Use /unmute to let them speak again.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("unmute", ignore_mention=False))
async def cmd_unmute(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(
        message, caller_right="can_restrict_members", protect_admins=False
    )
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "unmute", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    perms = None
    try:
        default = (await boot_config.bot.get_chat(message.chat.id)).permissions
        if default is not None:
            perms = default.model_copy(update={"can_send_messages": True})
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        perms = None
    if perms is None:
        perms = ChatPermissions(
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
            can_invite_users=True,
        )
    try:
        await boot_config.bot.restrict_chat_member(message.chat.id, target.id, permissions=perms)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Unmute", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "🔊",
            "user unmuted",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("purge", ignore_mention=False))
async def cmd_purge(message: Message):
    if message.from_user is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not boot_config.is_bot_owner_id(message.from_user.id) and not await members_settings_admin.admin_rights.is_admin(
        message.chat.id, message.from_user.id
    ):
        return await message.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
    if await members_settings_admin.admin_rights._deny_missing_right(
        message.chat.id, message.from_user.id, "can_delete_messages"
    ):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("🔒", style.replies.pick_fmt("caller_right", right="delete messages")),
            parse_mode="HTML",
        )
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if not message.reply_to_message:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", "Reply to the first message you want to delete, then use /purge."
            ),
            parse_mode="HTML",
        )
    if await couple_search_moderation._need_rights(message, "can_delete_messages"):
        return
    end_id = message.message_id
    start_id = max(message.reply_to_message.message_id, end_id - shared_state.PURGE_MAX_MESSAGES + 1)
    ids = list(range(start_id, end_id + 1))
    preview = await spaces_registry._preview_messages(message.chat.id, ids)  # read before deleting (owner session)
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
    body = ("\n<blockquote expandable>" + "\n".join(preview) + "</blockquote>") if preview else ""
    confirm = await members_settings_admin.admin_rights._reply_to(
        message,
        couple_search_moderation._mod_card(
            "🧹",
            "purge done",
            [
                ("🗑", "range", f"<code>{start_id}</code> → <code>{end_id}</code>"),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
        )
        + body,
        parse_mode="HTML",
    )
    await asyncio.sleep(3)
    try:
        await confirm.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


@boot_config.dp.message(Command("del", "delete", ignore_mention=False))
async def cmd_del(message: Message):
    """Delete the replied-to message (works for users, bots and deleted accounts)."""
    if await shared_state._mod_target_free(message, caller_right="can_delete_messages") is None:
        return
    if await couple_search_moderation._need_rights(message, "can_delete_messages"):
        return
    reply = message.reply_to_message
    if reply is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", "Reply to the message you want to delete, then use /del."
            ),
            parse_mode="HTML",
        )
    deleted = await couple_search_moderation._api_retry(
        lambda: boot_config.bot.delete_message(message.chat.id, reply.message_id)
    )
    try:
        await message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    if not deleted:
        await members_settings_admin.admin_rights._reply_to(
            message,
            members_settings_admin.admin_rights._mod_note(
                "❌", style.reply_line("delete_failed")
            ),
            parse_mode="HTML",
        )
