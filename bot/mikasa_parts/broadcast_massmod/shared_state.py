"""Shared state and helpers for broadcasts, captures, moderation purges and the target check.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts)."""

import logging
import re

from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import style
from .. import store
from .. import members_settings_admin
from .. import spaces_registry
from .. import panel_commands
from . import send_mode


# ── DM user registry + /broadcast and /cast ─────────────────────────────────
dm_users: dict[int, dict] = {}  # user_id -> {"name", "username"} for everyone who started Mikasa in DM
pending_broadcasts: dict[str, dict] = {}
BROADCAST_CONFIRM_TTL = 600


def _load_dm_users() -> None:
    global dm_users
    try:
        raw = store.get("dm_users")
        if raw is None:
            return
        if not isinstance(raw, dict):
            raise ValueError("DM user registry must be a JSON object")
        dm_users = {int(k): dict(v) for k, v in raw.items()}
    except Exception as exc:
        logging.warning("Could not load DM user registry: %s", exc)


def _save_dm_users() -> None:
    try:
        store.set("dm_users", {str(k): v for k, v in dm_users.items()})
    except Exception:
        logging.warning("Could not save DM user registry", exc_info=True)


def _note_dm_user(user) -> None:
    if user is None or getattr(user, "is_bot", False):
        return
    info = {"name": (user.full_name or str(user.id))[:64], "username": (user.username or "").lower()}
    if dm_users.get(user.id) != info:
        dm_users[user.id] = info
        _save_dm_users()


def _forget_dm_user(user_id: int) -> None:
    if dm_users.pop(user_id, None) is not None:
        _save_dm_users()


def _forget_target(chat_id: int) -> None:
    """Drop a recipient that can't be reached: a group (negative id) or a DM user."""
    if chat_id < 0:
        spaces_registry._forget_group(chat_id)
    else:
        _forget_dm_user(chat_id)


def _scope_targets(scope: str) -> list[int]:
    """Who a broadcast goes to: 'groups' = every group I'm in, 'all' = every DM and group, 'dm' = everyone who started me."""
    if scope == "groups":
        return list(spaces_registry.bot_groups)
    if scope == "all":
        return list(dm_users) + list(spaces_registry.bot_groups)
    return list(dm_users)


SCOPE_COMMAND = {"all": "allcast", "dm": "dmcast", "groups": "gcast"}
SCOPE_WHERE = {
    "all": "every DM and every group I'm in",
    "dm": "everyone who started me in DM",
    "groups": "every group I'm in",
}


def _scope_label(scope: str, count: int) -> str:
    return {"all": f"everyone + groups ({count})", "groups": f"every group ({count})"}.get(
        scope, f"everyone ({count})"
    )


def _broadcast_parse(message: Message, with_target: bool):
    """(target token, body, entities) from the command in a text or captioned message."""
    raw = message.text if message.text is not None else (message.caption or "")
    entities = message.entities if message.text is not None else (message.caption_entities or [])
    pattern = r"^/\w+(?:@\w+)?(?:\s+(\S+))?\s*" if with_target else r"^/\w+(?:@\w+)?\s*"
    head = re.match(pattern, raw)
    if head is None:
        return None, "", []
    target = head.group(1) if with_target else None
    body, ents = panel_commands._slice_entities(raw, entities, head.end())
    return target, body, ents


def _broadcast_payload(message: Message, body: str, entities) -> tuple[dict | None, str | None]:
    """What to send: the typed text (formatting and buttons kept), or an exact copy of a replied-to message."""
    clean, rows, kept = _parse_buttons(body, entities)
    if rows:
        if not clean:
            return None, "empty"
        clean, kept, changed = send_mode.swap_emoji_ids(clean, kept)
        if len(clean) > 4096:
            return None, style.reply_line("too_long")
        return {
            "kind": "text",
            "text": clean,
            "entities": kept,
            "reply_markup": InlineKeyboardMarkup(inline_keyboard=rows),
            "preview": clean.strip(),
            "media": False,
            "restyled": changed,
        }, None
    if body.strip():
        text, kept, changed = send_mode.swap_emoji_ids(body, entities)
        if len(body) > 4096:
            return None, style.reply_line("too_long")
        return {
            "kind": "text",
            "text": text,
            "entities": kept,
            "reply_markup": None,
            "preview": body.strip(),
            "media": False,
            "restyled": changed,
        }, None
    replied = message.reply_to_message
    if replied is not None:
        return _snapshot_message(replied), None
    return None, "empty"


def _snapshot_message(msg: Message) -> dict:
    """Everything needed to send msg again exactly as it is: formatting, links, media and its inline buttons."""
    preview = (msg.text or msg.caption or "(attachment)").strip()
    source = {
        "from_chat": msg.chat.id,
        "message_id": msg.message_id,
        "source_user": msg.from_user.id if msg.from_user else None,
    }
    if msg.text is not None:
        clean, rows, kept = _parse_buttons(msg.text, msg.entities or [])
        if rows and clean:  # [Label](buttonurl:URL) lines in the text
            markup = InlineKeyboardMarkup(inline_keyboard=rows)
            text, entities = clean, kept
        else:
            markup = msg.reply_markup
            text, entities = msg.text, list(msg.entities or [])
        text, entities, changed = send_mode.swap_emoji_ids(text, entities)
        return {
            "kind": "text",
            "text": text,
            "entities": entities,
            "reply_markup": markup,
            "preview": preview,
            "media": False,
            "restyled": changed,
            **source,
        }
    payload = {
        "kind": "copy",
        "reply_markup": msg.reply_markup,
        "preview": preview,
        "media": msg.content_type != "text",
        "restyled": False,
        "captionable": msg.content_type not in send_mode.CAPTIONLESS_TYPES,
        **source,
    }
    if payload["captionable"] and msg.caption:
        clean, rows, kept = _parse_buttons(msg.caption, msg.caption_entities or [])
        caption, caption_entities = msg.caption, list(msg.caption_entities or [])
        if rows:  # [Label](buttonurl:URL) lines in a media caption
            caption, caption_entities = clean, kept
            payload["reply_markup"] = InlineKeyboardMarkup(inline_keyboard=rows)
            payload["preview"] = clean.strip() or "(attachment)"
        caption, caption_entities, changed = send_mode.swap_emoji_ids(caption, caption_entities)
        payload.update(caption=caption, caption_entities=caption_entities, restyled=changed)
    return payload


_BUTTON_LINE = re.compile(r"^\[((?:[^\[\]]|\[\d{15,25}\])+)\]\s*\(buttonurl(.*)\)$")  # [Label](buttonurl…)
_BUTTON_COLOURS = {
    "success": "success",
    "green": "success",
    "danger": "danger",
    "red": "danger",
    "primary": "primary",
    "blue": "primary",
}


def _button_spec(spec: str):
    """Parse what follows 'buttonurl' → (url, colour, same_row), or None if there is no usable link.

    Canonical:  buttonurl:URL   buttonurl:COLOUR:URL   buttonurl:COLOUR:URL:same
    Older forms (buttonurl://URL, buttonurl#red://URL, buttonurl:#red:URL) are still read."""
    same = spec.endswith(":same")
    if same:
        spec = spec[:-5]
    spec = spec.lstrip(":").lstrip("#")
    colour = None
    word = re.match(r"^([A-Za-z]+)(?=:|//)", spec)
    if word and word.group(1).lower() in _BUTTON_COLOURS:
        colour = _BUTTON_COLOURS[word.group(1).lower()]
        spec = spec[word.end() :].lstrip(":")
    url = spec.strip()
    if url.startswith("//"):
        url = "https:" + url
    if not url:
        return None
    if "://" not in url:
        url = "https://" + url
    return url, colour, same


def _parse_buttons(text: str, entities=None) -> tuple[str, list[list], list]:
    """[Label](buttonurl:URL) lines become URL buttons. Add a colour (success, danger, primary) before the URL, or :same at the end to share the row above. [custom_emoji_id] in a label becomes the button icon.

    Returns (clean text, button rows, entities). The entities are moved so formatting such as
    blockquotes, bold and links still lands on the same words after the button lines are removed."""
    rows: list[list] = []
    kept_lines: list[str] = []
    segments: list[tuple[int, int, int]] = []  # (old start, new start, length without newline), UTF-16
    old16 = new16 = 0
    lines = text.split("\n")
    for index, line in enumerate(lines):
        line16 = panel_commands._utf16_len(line)
        total16 = line16 + (1 if index < len(lines) - 1 else 0)
        match = _BUTTON_LINE.match(line.strip())
        spec = _button_spec(match.group(2)) if match else None
        if spec is not None:
            label, (url, colour, same) = match.group(1), spec
            label, icon = send_mode.split_button_icon(label)
            extra = {"style": colour} if colour else {}
            if icon:
                extra["icon_custom_emoji_id"] = icon
            button = InlineKeyboardButton(text=label, url=url, **extra)
            if same and rows:
                rows[-1].append(button)
            else:
                rows.append([button])
        else:
            kept_lines.append(line)
            segments.append((old16, new16, line16))
            new16 += total16
        old16 += total16

    joined = "\n".join(kept_lines)
    stripped = joined.strip()
    lead16 = panel_commands._utf16_len(joined[: len(joined) - len(joined.lstrip())])
    limit = panel_commands._utf16_len(stripped)

    def new_start(pos: int) -> int:
        for old_s, new_s, length in segments:
            if old_s + length > pos:
                return new_s + max(0, pos - old_s)
        return new16

    def new_end(pos: int) -> int:
        for old_s, new_s, length in reversed(segments):
            if old_s < pos:
                return new_s + min(length, pos - old_s)
        return 0

    moved = []
    for entity in entities or []:
        s = max(0, new_start(entity.offset) - lead16)
        e = min(limit, new_end(entity.offset + entity.length) - lead16)
        if e > s:
            moved.append(entity.model_copy(update={"offset": s, "length": e - s}))
    return stripped, rows, moved


# ── Multi-send: /send <n>, /cast <n> <target>, /broadcast <n> ───────────────
CAPTURE_MAX = 50
CAPTURE_TTL = 600
capture_sessions: dict[int, dict] = {}  # owner id -> running capture


def _capture_count(token: str) -> int | None:
    return int(token) if token.isdigit() and 1 <= int(token) <= CAPTURE_MAX else None


PURGE_MAX_MESSAGES = 1000


async def _mod_target_free(message: Message, caller_right: str | None = None):
    """Admin + bot-admin + group checks (and the caller's right, if given) for commands without a target."""
    if message.from_user is None:
        await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
        return None
    if message.chat.type not in ("group", "supergroup"):
        await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
        return None
    uid = message.from_user.id
    if not boot_config.is_bot_owner_id(uid) and not await members_settings_admin.admin_rights.is_admin(
        message.chat.id, uid
    ):
        await message.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
        return None
    if caller_right and await members_settings_admin.admin_rights._deny_missing_right(
        message.chat.id, uid, caller_right
    ):
        await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🔒",
                style.replies.pick_fmt("caller_right", right=members_settings_admin.admin_rights.RIGHT_NOTES[caller_right]),
            ),
            parse_mode="HTML",
        )
        return None
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
        return None
    return True
