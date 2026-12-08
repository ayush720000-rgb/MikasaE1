"""Admin checks, rights and shared error text.

Part of bot/mikasa_parts/members_settings_admin/ (one of several parts).
"""

import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from .. import boot_config
from .. import style
from ..lazy import LazyModule

couple_search_moderation = LazyModule("bot.mikasa_parts", "couple_search_moderation")


# ════════════════════════════════════════════════════════════
#  ADMIN CHECK
# ════════════════════════════════════════════════════════════


async def is_admin(chat_id: int, user_id: int) -> bool:
    try:
        admins = await boot_config.bot.get_chat_administrators(chat_id)
        return any(a.user.id == user_id for a in admins)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return False


# The admin right each moderation action needs, as Telegram names it.
RIGHT_NOTES = {
    "can_restrict_members": "restrict members (ban, mute, kick, warn)",
    "can_delete_messages": "delete messages",
    "can_promote_members": "add or remove admins",
}


async def caller_has_right(chat_id: int, user_id: int, right: str) -> bool:
    """True when the sender may use an action that needs `right`.

    Bot owners and the group creator always may. An admin may only if they hold that specific right,
    because Mikasa performs the action with her own rights. Any failed lookup denies.
    """
    if boot_config.is_bot_owner_id(user_id):
        return True
    try:
        member = await boot_config.bot.get_chat_member(chat_id, user_id)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return False
    if member.status == "creator":
        return True
    if member.status == "administrator":
        return bool(getattr(member, right, False))
    return False


async def _deny_missing_right(chat_id: int, user_id: int, right: str) -> bool:
    """True (and nothing else to do) when the sender lacks the right."""
    return not await caller_has_right(chat_id, user_id, right)


async def is_admin_strict(chat_id: int, user_id: int) -> bool:
    """Like is_admin, but a Telegram error propagates instead of counting as "not an admin".

    Used for protection checks, so a failed lookup refuses the action rather than allowing it.
    """
    admins = await boot_config.bot.get_chat_administrators(chat_id)
    return any(a.user.id == user_id for a in admins)


async def bot_is_admin(chat_id: int) -> bool:
    """Check if Mikasa (bot) is an admin in the group."""
    try:
        me = await boot_config._bot_me()
        admins = await boot_config.bot.get_chat_administrators(chat_id)
        return any(a.user.id == me.id for a in admins)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return False


# ── Moderation helpers: the styling itself lives in style.py ─────────────────
ANON_ADMIN_ID = 1087968824  # Telegram's "GroupAnonymousBot"

_sc_html = style.sc_html
_mod_note = style.note
_styled_usage = style.styled_usage
_api_error_text = style.api_error_text
OOPS_LINES = style.OOPS_LINES
_oops_line = style.oops_line
_oops_log = style.oops_log
_oops_note = style.oops_note
_oops_plain = style.oops_plain
_api_failure_note = style.api_failure_note
_mod_fail = style.mod_fail
_ADMIN_TARGET_KEYS = style.ADMIN_TARGET_KEYS
_RIGHTS_KEYS = style.RIGHTS_KEYS
_MISSING_USER_KEYS = style.MISSING_USER_KEYS


async def _reply_to(message: Message, text: str, **kwargs):
    """Reply threaded to the user's command (works in DM and groups). Falls back to a plain send if that message is gone."""
    try:
        return await message.reply(text, **kwargs)
    except TelegramAPIError:
        return await message.answer(text, **kwargs)


NOT_ADMIN_TEXT = _mod_note("🚫", "This one's for group admins only, sorry!")
BOT_NOT_ADMIN_TEXT = _mod_note("⚠️", style.reply_line("bot_not_admin"))
GROUPS_ONLY_TEXT = _mod_note("ℹ️", style.reply_line("groups_only"))
USER_ACCOUNT_ONLY_TEXT = _mod_note("⚠️", style.reply_line("user_account_only"))
MASS_RUNNING_TEXT = _mod_note("⏳", style.reply_line("mass_running"))
CHANNEL_BOT_ID = 136817688  # Telegram's "Channel_Bot" (posts made as a channel)


