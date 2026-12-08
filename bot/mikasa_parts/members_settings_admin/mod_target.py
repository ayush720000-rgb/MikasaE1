"""Resolving the target of a moderation command.

Part of bot/mikasa_parts/members_settings_admin/ (one of several parts)."""

from types import SimpleNamespace
import logging
import re

from aiogram.types import Message

from .. import boot_config
from .. import style
from .. import member_store
from .. import replies
from ..lazy import LazyModule
from . import admin_rights
from . import mod_state

economy_chain_actions = LazyModule("bot.mikasa_parts", "economy_chain_actions")
mass_actions_members = LazyModule("bot.mikasa_parts", "mass_actions_members")


async def _mod_target(
    message: Message,
    *,
    need_bot_admin: bool = True,
    protect_admins: bool = True,
    allow_args: bool = True,
    caller_right: str | None = None,
    action: str | None = None,
):
    """Validate a moderation command and resolve its target.

    Returns SimpleNamespace(id, name, is_bot, is_deleted) or None (an
    explanation was already sent). Works for users, bots and deleted accounts.
    Target = replied-to user/bot, text mention, numeric user ID, or known @username.
    """
    if message.chat.type in ("group", "supergroup"):
        await member_store.ensure(message.chat.id)  # @username lookups need the stored list

    async def say(text: str):
        await message.reply(text, parse_mode="HTML")

    if message.from_user is None:
        await say(admin_rights.USER_ACCOUNT_ONLY_TEXT)
        return None
    if message.chat.type not in ("group", "supergroup"):
        await say(admin_rights.GROUPS_ONLY_TEXT)
        return None
    chat_id = message.chat.id
    actor_id = message.from_user.id
    if actor_id == admin_rights.ANON_ADMIN_ID:
        await say(admin_rights._mod_note("⚠️", style.reply_line("anon_admin")))
        return None
    if not boot_config.is_bot_owner_id(actor_id) and not await admin_rights.is_admin(chat_id, actor_id):
        await say(admin_rights.NOT_ADMIN_TEXT)
        return None
    if caller_right and await admin_rights._deny_missing_right(chat_id, actor_id, caller_right):
        await say(
            admin_rights._mod_note("🔒", style.replies.pick_fmt("caller_right", right=admin_rights.RIGHT_NOTES[caller_right]))
        )
        return None
    if need_bot_admin and not await admin_rights.bot_is_admin(chat_id):
        await say(admin_rights.BOT_NOT_ADMIN_TEXT)
        return None

    target_id = None
    target_name = None
    target_user = None
    mt_is_bot = False
    mt_is_deleted = False
    reply = message.reply_to_message
    if reply is not None and reply.from_user is not None:
        target_user = reply.from_user
        target_id = target_user.id
        target_name = target_user.full_name
    elif allow_args:
        text = message.text or ""
        tokens = list(re.finditer(r"\S+", text))
        target_token = tokens[1] if len(tokens) >= 2 else None
        if target_token is not None:
            target_span = (target_token.start(), target_token.end())
            for entity in message.entities or []:
                if economy_chain_actions.econ_core._message_entity_type(entity) != "text_mention":
                    continue
                start, end = economy_chain_actions.econ_core._message_entity_span(text, entity)
                user = getattr(entity, "user", None)
                if user is not None and start < target_span[1] and end > target_span[0]:
                    target_user = user
                    target_id = user.id
                    target_name = getattr(user, "full_name", None) or str(user.id)
                    break
            token = target_token.group().lstrip("@")
            if target_id is None:
                if token.isdigit():
                    target_id = int(token)
                    info = (
                        boot_config.seen_members.get(chat_id, {}).get(target_id)
                        or seen_bots.get(chat_id, {}).get(target_id)
                        or {}
                    )
                    target_name = info.get("name") or token
                else:
                    for pool in (boot_config.seen_members.get(chat_id, {}), seen_bots.get(chat_id, {})):
                        for uid, info in pool.items():
                            if str(info.get("username", "")).casefold() == token.casefold():
                                target_id = uid
                                target_name = info.get("name") or token
                                break
                        if target_id is not None:
                            break
                    if target_id is None:
                        try:
                            found = await boot_config.bot.get_chat("@" + token)
                            if getattr(found, "type", "") == "private":
                                target_id = found.id
                                target_name = getattr(found, "full_name", None) or token
                        except Exception:
                            logging.warning("Unexpected error in %s", __name__, exc_info=True)
                    if target_id is None and mass_actions_members.zombies_members._mt_client is not None:
                        # API_ID/API_HASH: MTProto can resolve any public @username (users and bots).
                        try:
                            entity = await mass_actions_members.zombies_members._mt_client.get_entity(token)
                            if getattr(entity, "id", None) and hasattr(entity, "first_name"):
                                target_id = int(entity.id)
                                mt_is_bot = bool(getattr(entity, "bot", False))
                                mt_is_deleted = bool(getattr(entity, "deleted", False))
                                target_name = (
                                    " ".join(p for p in (entity.first_name, getattr(entity, "last_name", None)) if p)
                                    or token
                                )
                        except Exception:
                            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    if target_id is None:
        await say(
            admin_rights._mod_note(
                "ℹ️", replies.pick("no_target")
            )
        )
        return None
    if target_id == admin_rights.ANON_ADMIN_ID:
        await say(admin_rights._mod_note("⚠️", style.reply_line("anon_target")))
        return None
    if target_id == admin_rights.CHANNEL_BOT_ID:
        await say(
            admin_rights._mod_note("⚠️", "That message was posted as a channel. I can only act on users and bots.")
        )
        return None
    me = await boot_config._bot_me()
    if target_id == me.id:
        await say(admin_rights._mod_note("🙅", style.reply_line("self_action")))
        return None
    if target_id == actor_id:
        await say(admin_rights._mod_note("🙅", style.reply_line("self_target")))
        return None
    if protect_admins:
        if boot_config.is_bot_owner_id(target_id):
            await say(admin_rights._mod_note("🛡", mod_state.admin_line(action)))
            return None
        try:
            target_is_admin = await admin_rights.is_admin_strict(chat_id, target_id)
        except Exception as e:  # fail closed: never act on someone whose admin status we couldn't check
            admin_rights._oops_log(e, "admin check")
            await say(admin_rights._mod_note("⚠️", style.reply_line("check_failed")))
            return None
        if target_is_admin:
            await say(admin_rights._mod_note("🛡", mod_state.admin_line(action)))
            return None

    # Learn what the target is (user / bot / deleted account) when we only have an ID.
    if target_user is None:
        try:
            target_user = (await boot_config.bot.get_chat_member(chat_id, target_id)).user
            target_name = target_user.full_name or target_name
        except Exception:
            target_user = None
            if mass_actions_members.zombies_members._mt_client is not None and not mt_is_bot:
                try:
                    entity = await mass_actions_members.zombies_members._mt_client.get_entity(target_id)
                    mt_is_bot = bool(getattr(entity, "bot", False))
                    mt_is_deleted = bool(getattr(entity, "deleted", False))
                    if target_name in (None, str(target_id)):
                        target_name = (
                            " ".join(
                                p
                                for p in (getattr(entity, "first_name", None), getattr(entity, "last_name", None))
                                if p
                            )
                            or target_name
                        )
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
    is_bot = bool(getattr(target_user, "is_bot", False)) or mt_is_bot or target_id in seen_bots.get(chat_id, {})
    is_deleted = _is_deleted_account(target_user) or mt_is_deleted
    return SimpleNamespace(
        id=target_id,
        name=target_name or str(target_id),
        is_bot=is_bot,
        is_deleted=is_deleted,
    )


seen_bots: dict[int, dict[int, dict]] = {}  # { chat_id: { bot_id: info } } (in-memory)


def _is_deleted_account(user) -> bool:
    """Bot API has no is_deleted flag; deleted accounts show as 'Deleted Account'."""
    if user is None:
        return False
    if getattr(user, "is_deleted", False) is True:
        return True
    name = str(getattr(user, "first_name", "") or "").strip().casefold()
    return name.startswith("deleted account")
