"""Moderation pre-checks: look at the target's real state before acting.

Telegram rejects some actions for the wrong reason (for example, restricting an admin reports an
admin error even when the person is simply not muted). So each moderation command asks this module
first. If the command is already satisfied or impossible for that state, the reply says exactly that.
Only when the command can really go ahead does it return None, and the action runs as before.

Part of bot/mikasa_parts/members_settings_admin/ (one of several parts).
"""

import logging

from .. import boot_config
from .. import replies
from . import admin_rights

ADMIN_STATUSES = ("creator", "administrator")


async def _status(chat_id: int, user_id: int):
    """(status, can_send) for the user, or None when it cannot be read (then Telegram decides)."""
    try:
        member = await boot_config.bot.get_chat_member(chat_id, user_id)
    except Exception:
        logging.warning("Could not read member state for moderation pre-check", exc_info=True)
        return None
    status = getattr(member, "status", None)
    if status is None:
        return None
    can_send = getattr(member, "can_send_messages", None)
    return status, can_send


def _verdict(action: str, status: str, can_send):
    """(emoji, line) when the state already answers the command, else None to go ahead."""
    if action == "mute":
        if status in ADMIN_STATUSES:
            return ("🛡", replies.pick("admin_mute"))
        if status == "kicked":
            return ("ℹ️", replies.pick("banned_here"))
        if status == "left":
            return ("ℹ️", replies.pick("not_in_group"))
        if status == "restricted" and can_send is False:
            return ("🔇", replies.pick("already_muted"))
        return None

    if action == "unmute":
        if status == "kicked":
            return ("ℹ️", replies.pick("banned_here"))
        if status == "left":
            return ("ℹ️", replies.pick("not_in_group"))
        if status in ADMIN_STATUSES or status == "member" or (status == "restricted" and can_send is not False):
            return ("🔊", replies.pick("not_muted"))
        return None  # restricted and actually muted: go ahead and unmute

    if action == "ban":
        if status in ADMIN_STATUSES:
            return ("🛡", replies.pick("admin_ban"))
        if status == "kicked":
            return ("🔨", replies.pick("already_banned"))
        return None

    if action == "unban":
        if status == "kicked":
            return None  # really banned: go ahead and lift it
        return ("🕊", replies.pick("not_banned"))

    if action == "kick":
        if status in ADMIN_STATUSES:
            return ("🛡", replies.pick("admin_kick"))
        if status == "kicked":
            return ("🔨", replies.pick("already_banned"))
        if status == "left":
            return ("ℹ️", replies.pick("not_in_group"))
        return None

    if action == "promote":
        if status == "creator":
            return ("👑", replies.pick("already_owner"))
        if status == "administrator":
            return ("⭐", replies.pick("already_admin"))
        if status == "kicked":
            return ("ℹ️", replies.pick("banned_here"))
        if status == "left":
            return ("ℹ️", replies.pick("not_in_group"))
        return None

    if action == "demote":
        if status == "creator":
            return ("👑", replies.pick("owner_protected"))
        if status in ("member", "restricted"):
            return ("ℹ️", replies.pick("not_admin_target"))
        if status == "kicked":
            return ("ℹ️", replies.pick("banned_here"))
        if status == "left":
            return ("ℹ️", replies.pick("not_in_group"))
        return None

    return None


def admin_line(action: str | None) -> str:
    """Line for when the target is an admin and the command would restrict or remove them."""
    if action == "mute":
        return replies.pick("admin_mute")
    if action == "ban":
        return replies.pick("admin_ban")
    if action == "kick":
        return replies.pick("admin_kick")
    return replies.pick("admin_protected")


async def blocked(message, action: str, user_id: int):
    """HTML reply if this action is redundant or blocked for the user's current state, else None."""
    state = await _status(message.chat.id, user_id)
    if state is None:
        return None
    verdict = _verdict(action, *state)
    if verdict is None:
        return None
    emoji, line = verdict
    return admin_rights._mod_note(emoji, line)
