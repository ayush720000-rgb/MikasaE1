"""Single promote and demote, and warn and unwarn.

Part of bot/mikasa_parts/mass_actions_members/ (one of several parts)."""

from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import style
from .. import bits_storage
from .. import members_settings_admin
from .. import couple_search_moderation
from . import admin_mass


@boot_config.dp.message(Command("promote", ignore_mention=False))
async def cmd_promote(message: Message):
    if await couple_search_moderation._need_rights(message, "can_promote_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(
        message, caller_right="can_promote_members", protect_admins=False
    )
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "promote", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    me = await admin_mass._bot_member(message.chat.id)
    if me is None or me.status not in ("administrator", "creator"):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("❌", style.reply_line("bot_not_admin")),
            parse_mode="HTML",
        )
    if not admin_mass._can_promote(me):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "❌", style.reply_line("need_add_admins")
            ),
            parse_mode="HTML",
        )
    grant, missing = admin_mass._promotable(me)
    try:
        await boot_config.bot.promote_chat_member(message.chat.id, target.id, can_promote_members=True, **grant)
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Promote", e), parse_mode="HTML")
    rows = [
        ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
        ("🛡", "by", couple_search_moderation._actor_mention(message)),
    ]
    if missing:
        rows.append(("⚠️", "not granted", ", ".join(missing) + " (I don't have those rights myself)"))
    await message.reply(couple_search_moderation._mod_card("⭐", "user promoted", rows), parse_mode="HTML")


@boot_config.dp.message(Command("demote", ignore_mention=False))
async def cmd_demote(message: Message):
    if await couple_search_moderation._need_rights(message, "can_promote_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(
        message, caller_right="can_promote_members", protect_admins=False
    )
    if target is None:
        return
    blocked = await members_settings_admin.mod_state.blocked(message, "demote", target.id)
    if blocked:
        return await message.reply(blocked, parse_mode="HTML")
    try:
        # Telegram only removes admin status when EVERY right is False.
        await boot_config.bot.promote_chat_member(
            message.chat.id,
            target.id,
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
    except TelegramAPIError as e:
        return await message.reply(members_settings_admin.admin_rights._mod_fail("Demote", e), parse_mode="HTML")
    await message.reply(
        couple_search_moderation._mod_card(
            "⬇️",
            "user demoted",
            [
                ("👤", "user", members_settings_admin.mentions_members._target_mention(target)),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("warn", ignore_mention=False))
async def cmd_warn(message: Message):
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    target = await members_settings_admin.mod_target._mod_target(message, caller_right="can_restrict_members")
    if target is None:
        return
    warn_dict = boot_config.warnings.setdefault(message.chat.id, {})
    current = warn_dict.get(target.id, 0) + 1
    mention = members_settings_admin.mentions_members._target_mention(target)
    if current >= 3:
        if not await couple_search_moderation._remove_member(message.chat.id, target.id, permanent=True):
            warn_dict[target.id] = 2
            return await message.reply(
                couple_search_moderation._mod_card("⚠️", "3rd warn", [("👤", "user", mention), ("❌", "ban", "failed")]),
                parse_mode="HTML",
            )
        warn_dict[target.id] = 0
        return await message.reply(
            couple_search_moderation._mod_card(
                "🔨",
                "warn limit reached",
                [
                    ("👤", "user", mention),
                    ("⚠️", "warns", "3/3"),
                    ("📌", "action", bits_storage.bits_config._small_caps("permanently banned")),
                ],
            ),
            parse_mode="HTML",
        )
    warn_dict[target.id] = current
    await message.reply(
        couple_search_moderation._mod_card(
            "⚠️",
            "warning issued",
            [
                ("👤", "user", mention),
                ("📊", "warns", f"{current}/3"),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
            f"{3 - current} more warning{'s' if 3 - current != 1 else ''} before an automatic ban.",
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("unwarn", ignore_mention=False))
async def cmd_unwarn(message: Message):
    target = await members_settings_admin.mod_target._mod_target(
        message, caller_right="can_restrict_members", need_bot_admin=False, protect_admins=False
    )
    if target is None:
        return
    mention = members_settings_admin.mentions_members._target_mention(target)
    warn_dict = boot_config.warnings.get(message.chat.id, {})
    if warn_dict.get(target.id, 0) == 0:
        return await message.reply(
            couple_search_moderation._mod_card(
                "ℹ️",
                "no warnings",
                [("👤", "user", mention)],
                "This user has no warnings to remove.",
            ),
            parse_mode="HTML",
        )
    warn_dict[target.id] = max(0, warn_dict[target.id] - 1)
    await message.reply(
        couple_search_moderation._mod_card(
            "✅",
            "warn removed",
            [
                ("👤", "user", mention),
                ("📊", "warns left", f"{warn_dict[target.id]}/3"),
                ("🛡", "by", couple_search_moderation._actor_mention(message)),
            ],
        ),
        parse_mode="HTML",
    )
