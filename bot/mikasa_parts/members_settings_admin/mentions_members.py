"""Clickable mentions, mention settings and member tracking.

Part of bot/mikasa_parts/members_settings_admin/ (one of several parts)."""

from typing import Any, Awaitable, Callable
import html
import logging

from aiogram import BaseMiddleware
from aiogram.types import Message

from .. import boot_config
from .. import member_store
from .. import bits_storage
from ..lazy import LazyModule
from . import mod_target
from . import persona_prompts

spaces_registry = LazyModule("bot.mikasa_parts", "spaces_registry")
broadcast_massmod = LazyModule("bot.mikasa_parts", "broadcast_massmod")


def _target_mention(target) -> str:
    """Clickable mention plus a small tag for bots and deleted accounts."""
    text = make_mention(target.id, target.name)
    if getattr(target, "is_deleted", False):
        text += f" · 🧟 {bits_storage.bits_config._small_caps('deleted account')}"
    elif getattr(target, "is_bot", False):
        text += f" · 🤖 {bits_storage.bits_config._small_caps('bot')}"
    return text


async def _verify_mass_actor(chat_id: int, user_id: int) -> bool:
    """
    Authorization for 7 mass commands: /banall /kickall /delall
    /promoteall /demoteall /lockall /unlockall.
    Only the verified group creator OR OWNER_ID (8761202621) may run them.
    If creator look-up fails, only OWNER_ID is accepted.
    """
    if boot_config.is_bot_owner_id(user_id):
        return True
    try:
        member = await boot_config.bot.get_chat_member(chat_id, user_id)
        return member.status == "creator"
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return False


# ── Per-chat clickable-mention setting (persisted in bits JSON) ───────────
# key: str(chat_id) -> {"clickable_mentions": bool}
_mention_settings: dict[int, bool] = {}  # chat_id -> True/False (default True)
_welcome_settings: dict[int, bool] = {}  # chat_id -> True/False (default True)


def _welcome_enabled(chat_id: int) -> bool:
    return _welcome_settings.get(chat_id, True)


def _set_welcome_enabled(chat_id: int, enabled: bool) -> None:
    _welcome_settings[chat_id] = enabled
    try:
        data = bits_storage.bits_io._load_bits()
        settings = data.setdefault("_chat_settings", {}).setdefault(str(chat_id), {})
        settings["welcome_enabled"] = enabled
        bits_storage.bits_io._save_bits(data)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


def _save_chat_mode(chat_id: int, mode: str) -> None:
    """Remember a chat's personality mode so it survives restarts."""
    try:
        data = bits_storage.bits_io._load_bits()
        data.setdefault("_chat_settings", {}).setdefault(str(chat_id), {})["mode"] = mode
        bits_storage.bits_io._save_bits(data)
    except Exception:
        logging.warning("Could not save chat mode", exc_info=True)


def _clickable_mentions_enabled(chat_id: int) -> bool:
    return _mention_settings.get(chat_id, True)


def _set_clickable_mentions(chat_id: int, enabled: bool) -> None:
    _mention_settings[chat_id] = enabled
    # Persist alongside the bits data so it survives restarts
    try:
        data = bits_storage.bits_io._load_bits()
        settings = data.setdefault("_chat_settings", {}).setdefault(str(chat_id), {})
        settings["clickable_mentions"] = enabled
        bits_storage.bits_io._save_bits(data)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


def _load_mention_settings() -> None:
    """Load clickable-mention settings from the bits JSON on startup."""
    try:
        data = bits_storage.bits_io._load_bits()
        for cid_str, cfg in data.get("_chat_settings", {}).items():
            try:
                _mention_settings[int(cid_str)] = bool(cfg.get("clickable_mentions", True))
                _welcome_settings[int(cid_str)] = bool(cfg.get("welcome_enabled", True))
                if cfg.get("mode") in persona_prompts.PERSONALITY_MODES:
                    boot_config.chat_settings[int(cid_str)] = {"lang": "hinglish", "mode": cfg["mode"]}
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


def _user_mention(user_id: int, first_name: str, last_name: str | None, chat_id: int) -> str:
    """
    Build a mention for welcome / /start messages.
    If clickable mentions are enabled: <a href="tg://user?id=…">First Last</a>
    Otherwise: plain escaped name.
    """
    full = html.escape(
        " ".join(x for x in (first_name, last_name) if x) or "Friend",
        quote=False,
    )
    if _clickable_mentions_enabled(chat_id):
        return f'<a href="tg://user?id={user_id}">{full}</a>'
    return f"<b>{full}</b>"


# ════════════════════════════════════════════════════════════
#  COUPLE SYSTEM — fetch real members
# ════════════════════════════════════════════════════════════


def clean_name(text) -> str:
    """
    Drop broken half-surrogates that some fancy-font names contain. Telegram can send them,
    and Python then fails to encode the name when sending or saving. Valid fonts and
    emoji are kept as they are.
    """
    return str(text or "").encode("utf-16", "surrogatepass").decode("utf-16", "ignore")


def make_mention(user_id: int, name: str) -> str:
    """
    Creates a clickable Telegram HTML mention.
    Format: <a href="tg://user?id=USER_ID">Display Name</a>
    Works even if user has no @username.
    """
    safe_name = html.escape(clean_name(name), quote=False)
    return f'<a href="tg://user?id={user_id}">{safe_name}</a>'


MEMBER_TRACKING = True  # record every member who writes, joins or is seen as admin (no MTProto needed)


def record_member(chat_id: int, user) -> None:
    """
    Save a user into seen_members for this chat.
    Called whenever any real message arrives so the pool grows automatically.
    """
    if not MEMBER_TRACKING:
        return
    if user is not None and user.is_bot:
        mod_target.seen_bots.setdefault(chat_id, {})[user.id] = {
            "id": user.id,
            "name": user.full_name or user.first_name,
            "username": user.username,
        }
        return
    if user is None:
        return
    if mod_target._is_deleted_account(user) or not user.first_name:
        return
    pool = boot_config.seen_members.setdefault(chat_id, {})
    info = {
        "id": user.id,
        "name": user.full_name or user.first_name,
        "username": user.username,
    }
    if pool.get(user.id) != info:
        pool[user.id] = info
        member_store.mark_dirty(chat_id)  # saved to the database by the next sweep


class MemberTrackerMiddleware(BaseMiddleware):
    """Records message senders and users included in join service messages."""

    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: dict[str, Any],
    ) -> Any:
        if event.from_user and hasattr(event, "chat") and event.chat.type != "private":
            record_member(event.chat.id, event.from_user)
            spaces_registry._note_group(event.chat)
            # Join notifications can be delivered as service messages even
            # when the new member never sends a regular message.
            for joined_user in event.new_chat_members or []:
                record_member(event.chat.id, joined_user)
        elif event.from_user and getattr(event, "chat", None) is not None and event.chat.type == "private":
            broadcast_massmod.shared_state._note_dm_user(event.from_user)
        return await handler(event, data)


class CallbackTrackerMiddleware(BaseMiddleware):
    """Records users who press inline buttons in groups."""

    async def __call__(self, handler, event, data):
        msg = getattr(event, "message", None)
        if msg is not None and getattr(event, "from_user", None) and msg.chat.type != "private":
            record_member(msg.chat.id, event.from_user)
        elif msg is not None and getattr(event, "from_user", None) and msg.chat.type == "private":
            broadcast_massmod.shared_state._note_dm_user(event.from_user)
        return await handler(event, data)


boot_config.dp.message.middleware(MemberTrackerMiddleware())
boot_config.dp.callback_query.middleware(CallbackTrackerMiddleware())
