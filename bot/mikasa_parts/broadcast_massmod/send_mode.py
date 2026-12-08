"""Send modes for broadcasts (/broadcast, /gcast, /cast and multi-send), and premium emoji ids.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts).

- anonymous (default): the message goes out with no sender name.
- visible: the message shows who sent it. When the message is the owner's own DM message, Telegram
  forwards it (so it reads "Forwarded from <name>"). When a forward isn't possible, a clickable
  "~ <name>" line is added instead.
- [6262292106908278372] anywhere in text, a caption or a button label becomes a premium (custom) emoji.
"""

import logging
import re

from aiogram.types import MessageEntity, User

from .. import store


MODES = ("anonymous", "visible")
MODE_LABELS = {"anonymous": "Anonymous", "visible": "Visible"}
DEFAULT_MODE = "anonymous"
PREMIUM_PLACEHOLDER = "⭐"  # shown in the text; Telegram swaps it for the premium emoji
EMOJI_ID_TOKEN = re.compile(r"\[(\d{15,25})\]")
# An emoji (with optional skin tone / variation selector) at the end of a text, possibly followed by spaces.
TRAILING_GLYPH = re.compile(
    r"((?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\u2B00-\u2BFF\u2190-\u21FF\u2934\u2935\u3030\u303D\u3297\u3299\u00A9\u00AE\u203C\u2049\u2122\u2139\u24C2\u25AA-\u25FE][\uFE0E\uFE0F\U0001F3FB-\U0001F3FF]*))[ \t]*$"
)
CAPTION_MAX = 1024
TEXT_MAX = 4096
CAPTIONLESS_TYPES = {
    "text",
    "sticker",
    "video_note",
    "dice",
    "poll",
    "location",
    "venue",
    "contact",
    "game",
    "invoice",
    "story",
}

_mode: str | None = None


def current_mode() -> str:
    global _mode
    if _mode is None:
        try:
            raw = store.get("send_mode")
            _mode = raw if raw in MODES else DEFAULT_MODE
        except Exception:
            logging.warning("Could not load send mode", exc_info=True)
            _mode = DEFAULT_MODE
    return _mode


def set_mode(mode: str) -> None:
    global _mode
    if mode not in MODES:
        raise ValueError(f"unknown send mode: {mode}")
    _mode = mode
    try:
        store.set("send_mode", mode)
    except Exception:
        logging.warning("Could not save send mode", exc_info=True)


def _u16(text: str) -> int:
    """Telegram counts entity offsets and lengths in UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2


def swap_emoji_ids(text: str, entities=None) -> tuple[str, list, bool]:
    """Turn each [custom_emoji_id] into a premium emoji.

    An emoji typed right before the id (\"🔥 [id]\" or \"🔥[id]\") stays as the visible fallback, so people
    without Premium still see 🔥; the premium emoji is placed over it. Without such an emoji the
    placeholder is used. Returns (text, entities, changed). Existing entities keep covering the same words.
    """
    matches = list(EMOJI_ID_TOKEN.finditer(text))
    if not matches:
        return text, list(entities or []), False
    out: list[str] = []
    spans: list[tuple[int, int, int, int]] = []  # (old start, old end, new start, new end), UTF-16
    customs: list[tuple[int, int, str]] = []  # (new start, length, custom emoji id)
    new16 = 0
    last = 0
    for match in matches:
        before = text[last : match.start()]
        glyph = TRAILING_GLYPH.search(before)
        old_start, old_end = _u16(text[: match.start()]), _u16(text[: match.end()])
        if glyph is not None:
            kept = before[: glyph.start()]
            out.append(kept)
            new16 += _u16(kept)
            width = _u16(glyph.group(1))
            out.append(glyph.group(1))
            customs.append((new16, width, match.group(1)))
            new16 += width
            spans.append((old_start, old_end, new16, new16))  # the typed id disappears
        else:
            out.append(before)
            new16 += _u16(before)
            width = _u16(PREMIUM_PLACEHOLDER)
            spans.append((old_start, old_end, new16, new16 + width))
            customs.append((new16, width, match.group(1)))
            out.append(PREMIUM_PLACEHOLDER)
            new16 += width
        last = match.end()
    out.append(text[last:])
    new_text = "".join(out)

    def remap(pos: int, is_end: bool) -> int:
        shift = 0
        for old_s, old_e, new_s, new_e in spans:
            if pos <= old_s:
                break
            if pos < old_e:
                return new_e if is_end else new_s
            shift = new_e - old_e
        return pos + shift

    moved = []
    for entity in entities or []:
        start = remap(entity.offset, False)
        end = remap(entity.offset + entity.length, True)
        if end > start:
            moved.append(entity.model_copy(update={"offset": start, "length": end - start}))
    for start, length, emoji_id in customs:
        moved.append(MessageEntity(type="custom_emoji", offset=start, length=length, custom_emoji_id=emoji_id))
    return new_text, moved, True


def split_button_icon(label: str) -> tuple[str, str | None]:
    """A button label with [custom_emoji_id] in it → (label without it, the id)."""
    match = EMOJI_ID_TOKEN.search(label)
    if match is None:
        return label, None
    clean = EMOJI_ID_TOKEN.sub("", label).strip()
    return clean or PREMIUM_PLACEHOLDER, match.group(1)


def stamp(payload: dict, message) -> dict:
    """Attach the send mode and the sender (the owner who sent the command) to a payload."""
    user = message.from_user
    payload["mode"] = current_mode()
    payload["sender"] = user
    payload["forwardable"] = bool(
        user is not None
        and payload.get("from_chat") is not None
        and payload.get("from_chat") == user.id
        and payload.get("source_user") == user.id
    )
    return payload


def is_visible(payload: dict) -> bool:
    return payload.get("mode") == "visible" and payload.get("sender") is not None


def can_forward(payload: dict) -> bool:
    """A forward keeps the text and formatting exactly, but it can't carry buttons or a changed text."""
    return bool(
        payload.get("forwardable")
        and payload.get("from_chat") is not None
        and payload.get("message_id") is not None
        and not payload.get("reply_markup")
        and not payload.get("restyled")
    )


def hides_sender(sent) -> bool:
    """True when Telegram forwarded the message but hid the sender's name."""
    origin = getattr(sent, "forward_origin", None)
    return getattr(origin, "type", None) == "hidden_user"


def with_sender(text: str, entities, user: User, limit: int = TEXT_MAX):
    """Text with '~ <name>' added on its own line, the name as a clickable mention. None if it's too long."""
    tag = "~ " + user.full_name
    separator = "\n" if text else ""
    joined = text + separator + tag
    if _u16(joined) > limit:
        return None
    mention = MessageEntity(type="text_mention", offset=_u16(text + separator), length=_u16(tag), user=user)
    return joined, list(entities or []) + [mention]
