"""Premium (custom) emoji on the messages the bot sends.

Part of bot/mikasa_parts/ (one module, imported by boot_config.py and mikasa_bot.py).

Where each kind of emoji goes:

- Normal messages, captions and media captions are changed by PremiumEmojiMiddleware, which sits on
  the bot's HTTP session. A plain-text message gets a custom_emoji entity over the normal emoji (the
  text itself does not change). An HTML message gets <tg-emoji emoji-id="..."> around the emoji.
- Rich messages (sendRichMessage, rich_message in raw payloads) get <tg-emoji> in HTML, and
  ![emoji](tg://emoji?id=...) in Markdown. Labels inside <tg-button> get the same tags.
- Inline keyboard buttons cannot hold custom emoji in their text, so the first premium emoji of a
  label becomes the button's icon (icon_custom_emoji_id) and is taken out of the label.
  Reply keyboard buttons are left alone: pressing one sends its text back to the bot.

Data: bot/data/premium_emoji_ids.csv. People without Telegram Premium still see normal emoji.
Emoji inside links, code, blocks and existing custom emoji are left as they are.
Messages from Emoji Guess (bot/games/emojiguess) are never changed: that game uses its own emoji
database and stays exactly as it is.

If Telegram rejects a changed message, the same message is sent again exactly as it was written.
If the rejection is about emoji or icons, premium emoji pause for a few minutes. Nothing else stops.
"""

import csv
import logging
import re
import sys
import time
from pathlib import Path

from aiogram.client.default import Default
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import MessageEntity

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "premium_emoji_ids.csv"
EXCLUDED_MODULES = ("bot.games.emojiguess",)  # this game keeps its own emoji database
MAX_EMOJI_PER_MESSAGE = 100
PAUSE_SECONDS = 300

_VARIATION = frozenset("\ufe0e\ufe0f")
_ESCAPED_CODE_POINT = re.compile(r"\\u([0-9a-fA-F]{4})")  # the CSV stores ZWJ as the text \u200d
_HTML_TAG = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)[^>]*>")
_HTML_SKIP_TAGS = frozenset({"a", "code", "pre", "tg-emoji"})
_MARKDOWN_PROTECTED = re.compile(
    r"```.*?```|`[^`\n]*`|!?\[[^\]\n]*\]\([^)\n]*\)|<[^>\n]*>|\$\$.*?\$\$|\$[^$\n]+\$"
    r"|(?:https?|tg)://\S+|t\.me/\S+",
    re.S,
)
_ATOMIC_ENTITY_TYPES = frozenset(
    {
        "code",
        "pre",
        "text_link",
        "text_mention",
        "custom_emoji",
        "url",
        "email",
        "phone_number",
        "mention",
        "hashtag",
        "cashtag",
        "bot_command",
    }
)
_PAUSE_WORDS = ("entit", "emoji", "icon")


def _decode(text: str) -> str:
    return _ESCAPED_CODE_POINT.sub(lambda match: chr(int(match.group(1), 16)), text)


def _strip_variation(text: str) -> str:
    return "".join(ch for ch in text if ch not in _VARIATION)


def _load_premium_ids(path: Path) -> dict[str, str]:
    """{emoji without variation selectors: premium emoji id}. Main id first, personal id as fallback."""
    ids: dict[str, str] = {}
    if not path.exists():
        logging.warning("Premium emoji list not found at %s; premium emoji are off", path)
        return ids
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            emoji = _strip_variation(_decode(row.get("emoji") or "").strip())
            premium = (row.get("main_premium_id") or "").strip() or (row.get("personal_premium_id") or "").strip()
            if emoji and premium.isdigit() and emoji not in ids:
                ids[emoji] = premium
    return ids


_PREMIUM_IDS = _load_premium_ids(DATA_FILE)
_STARTERS = frozenset(key[0] for key in _PREMIUM_IDS)
_paused_until = 0.0


def enabled() -> bool:
    return time.monotonic() >= _paused_until


def note_rejected(error_text: str) -> None:
    """Pause premium emoji if Telegram's refusal is about emoji, entities or icons."""
    global _paused_until
    text = error_text.lower()
    if any(word in text for word in _PAUSE_WORDS):
        _paused_until = time.monotonic() + PAUSE_SECONDS
        logging.warning("Premium emoji paused for %s seconds after a refusal", PAUSE_SECONDS)


def _is_regional_indicator(ch: str) -> bool:
    return "\U0001f1e6" <= ch <= "\U0001f1ff"


def _is_modifier(ch: str) -> bool:
    code = ord(ch)
    return ch in _VARIATION or ch == "\u20e3" or 0x1F3FB <= code <= 0x1F3FF or 0xE0020 <= code <= 0xE007F


def _cluster_end(text: str, start: int) -> int:
    """End of one emoji: a flag pair, or a base with its modifiers and any ZWJ-joined parts."""
    n = len(text)
    end = start + 1
    if _is_regional_indicator(text[start]) and end < n and _is_regional_indicator(text[end]):
        end += 1
    while True:
        while end < n and _is_modifier(text[end]):
            end += 1
        if end + 1 < n and text[end] == "\u200d":
            end += 2  # the joiner and the next emoji
            continue
        return end


def _find(text: str, blocked: list[bool] | None = None) -> list[tuple[int, int, str]]:
    """(start, end, premium id) for each emoji in text that has a premium id, as Python string indexes."""
    found = []
    i, n = 0, len(text)
    while i < n:
        if text[i] not in _STARTERS:
            i += 1
            continue
        end = _cluster_end(text, i)
        premium = _PREMIUM_IDS.get(_strip_variation(text[i:end]))
        if premium and not (blocked and any(blocked[i:end])):
            found.append((i, end, premium))
        i = end  # an emoji that is not in the list is skipped whole, so its parts are not touched
    return found


# ---- HTML (messages and rich messages) -------------------------------------------------------


def _html_wrap(chunk: str, budget: list[int]) -> str:
    if not chunk or budget[0] <= 0:
        return chunk
    matches = _find(chunk)[: budget[0]]
    budget[0] -= len(matches)
    pieces, last = [], 0
    for start, end, premium in matches:
        pieces.append(chunk[last:start])
        pieces.append(f'<tg-emoji emoji-id="{premium}">{chunk[start:end]}</tg-emoji>')
        last = end
    pieces.append(chunk[last:])
    return "".join(pieces)


def _html_text(markup: str, budget: list[int]) -> str:
    """Wrap emoji in the text parts of HTML markup, leaving tags and the skipped tags' content alone."""
    out, open_skip, last = [], [], 0
    for tag in _HTML_TAG.finditer(markup):
        chunk = markup[last : tag.start()]
        out.append(chunk if open_skip else _html_wrap(chunk, budget))
        name = tag.group(2).lower()
        if name in _HTML_SKIP_TAGS:
            if tag.group(1):
                if name in open_skip:
                    open_skip.remove(name)
            else:
                open_skip.append(name)
        out.append(tag.group(0))
        last = tag.end()
    tail = markup[last:]
    out.append(tail if open_skip else _html_wrap(tail, budget))
    return "".join(out)


# ---- Markdown (rich messages) ----------------------------------------------------------------


def _markdown_wrap(chunk: str, budget: list[int]) -> str:
    if not chunk or budget[0] <= 0:
        return chunk
    matches = _find(chunk)[: budget[0]]
    budget[0] -= len(matches)
    pieces, last = [], 0
    for start, end, premium in matches:
        pieces.append(chunk[last:start])
        pieces.append(f"![{chunk[start:end]}](tg://emoji?id={premium})")
        last = end
    pieces.append(chunk[last:])
    return "".join(pieces)


def _markdown_text(markdown: str, budget: list[int]) -> str:
    """Wrap emoji in the plain parts of Markdown; code, links, math, URLs and HTML tags stay as they are."""
    pieces, last = [], 0
    for protected in _MARKDOWN_PROTECTED.finditer(markdown):
        pieces.append(_markdown_wrap(markdown[last : protected.start()], budget))
        pieces.append(protected.group(0))
        last = protected.end()
    pieces.append(_markdown_wrap(markdown[last:], budget))
    return "".join(pieces)


def _rich_update(rich: dict, budget: list[int]) -> dict | None:
    """A rich_message dict ({html: ...} or {markdown: ...}) with premium emoji, or None if unchanged."""
    if isinstance(rich.get("html"), str):
        new = _html_text(rich["html"], budget)
        return None if new == rich["html"] else {**rich, "html": new}
    if isinstance(rich.get("markdown"), str):
        new = _markdown_text(rich["markdown"], budget)
        return None if new == rich["markdown"] else {**rich, "markdown": new}
    return None


# ---- Inline keyboard buttons -----------------------------------------------------------------


def _icon_split(label) -> tuple[str, str] | None:
    """(label without its first premium emoji, premium id), or None when the label has none.

    An emoji-only label keeps its text, because Telegram needs some text on a button.
    """
    if not isinstance(label, str) or not label:
        return None
    matches = _find(label)
    if not matches:
        return None
    start, end, premium = matches[0]
    rest = re.sub(r"\s{2,}", " ", label[:start] + label[end:]).strip()
    return (rest or label), premium


def _button_obj(button, budget: list[int]):
    if budget[0] <= 0 or getattr(button, "icon_custom_emoji_id", None):
        return None
    split = _icon_split(getattr(button, "text", None))
    if split is None:
        return None
    budget[0] -= 1
    text, premium = split
    return button.model_copy(update={"text": text, "icon_custom_emoji_id": premium})


def _markup_obj(markup, budget: list[int]):
    """Inline keyboard object with icons, or None. Reply keyboards are never changed."""
    if "inline_keyboard" not in type(markup).model_fields:
        return None
    changed, rows = False, []
    for row in markup.inline_keyboard or []:
        new_row = []
        for button in row:
            new = _button_obj(button, budget)
            if new is not None:
                button, changed = new, True
            new_row.append(button)
        rows.append(new_row)
    return markup.model_copy(update={"inline_keyboard": rows}) if changed else None


def _markup_dict(markup: dict, budget: list[int]) -> dict | None:
    rows = markup.get("inline_keyboard")
    if not isinstance(rows, list):
        return None
    changed, new_rows = False, []
    for row in rows:
        if not isinstance(row, list):
            new_rows.append(row)
            continue
        new_row = []
        for button in row:
            if isinstance(button, dict) and budget[0] > 0 and not button.get("icon_custom_emoji_id"):
                split = _icon_split(button.get("text"))
                if split is not None:
                    budget[0] -= 1
                    button = {**button, "text": split[0], "icon_custom_emoji_id": split[1]}
                    changed = True
            new_row.append(button)
        new_rows.append(new_row)
    return {**markup, "inline_keyboard": new_rows} if changed else None


# ---- Plain text entities (normal messages) ---------------------------------------------------


def _plain_text(text: str, entities, budget: list[int]):
    """Add custom_emoji entities over the emoji. The text is not changed. Returns the new entity list or None."""
    offsets = [0]
    for ch in text:
        offsets.append(offsets[-1] + (2 if ord(ch) > 0xFFFF else 1))  # Telegram counts UTF-16 units
    index_of = {offset: i for i, offset in enumerate(offsets)}
    blocked = [False] * len(text)
    for entity in entities:
        if getattr(entity, "type", None) not in _ATOMIC_ENTITY_TYPES:
            continue
        start = index_of.get(entity.offset)
        end = index_of.get(entity.offset + entity.length)
        if start is None or end is None:
            return None  # cannot place safely; leave this text alone
        for k in range(start, end):
            blocked[k] = True
    matches = _find(text, blocked)[: budget[0]]
    if not matches:
        return None
    budget[0] -= len(matches)
    added = [
        MessageEntity(
            type="custom_emoji",
            offset=offsets[start],
            length=offsets[end] - offsets[start],
            custom_emoji_id=premium,
        )
        for start, end, premium in matches
    ]
    return list(entities) + added


def _mode_name(parse_mode, bot_default) -> str:
    """The parse mode a send really uses: an unset value (aiogram's Default) takes the bot's default."""
    value = bot_default if isinstance(parse_mode, Default) else parse_mode
    return str(getattr(value, "value", value) or "").upper()


def _field_update(value, entities, parse_mode, bot_default, budget: list[int]):
    """(new text, new entities) for one text or caption, or None when nothing changes."""
    if not isinstance(value, str) or not value:
        return None
    mode = _mode_name(parse_mode, bot_default)
    if mode == "":
        new_entities = _plain_text(value, entities or [], budget)
        return None if new_entities is None else (value, new_entities)
    if mode == "HTML":
        new_text = _html_text(value, budget)
        return None if new_text == value else (new_text, None)
    return None  # Markdown modes for normal messages: left as they are


def _transform(method, bot_default=None):
    """The aiogram method with premium emoji added, or None when nothing in it changes."""
    fields = type(method).model_fields
    budget = [MAX_EMOJI_PER_MESSAGE]
    updates: dict = {}
    parse_mode = getattr(method, "parse_mode", None) if "parse_mode" in fields else None

    if "text" in fields and "entities" in fields:
        result = _field_update(
            getattr(method, "text", None), getattr(method, "entities", None), parse_mode, bot_default, budget
        )
        if result:
            updates["text"], updates["entities"] = result

    if "caption" in fields and "caption_entities" in fields:
        result = _field_update(
            getattr(method, "caption", None),
            getattr(method, "caption_entities", None),
            parse_mode,
            bot_default,
            budget,
        )
        if result:
            updates["caption"], updates["caption_entities"] = result

    media = getattr(method, "media", None) if "media" in fields else None
    if media is not None:
        items = media if isinstance(media, list) else [media]
        changed, new_items = False, []
        for item in items:
            item_fields = type(item).model_fields
            if "caption" in item_fields and "caption_entities" in item_fields:
                result = _field_update(
                    item.caption,
                    item.caption_entities,
                    getattr(item, "parse_mode", None),
                    bot_default,
                    budget,
                )
                if result:
                    item = item.model_copy(update={"caption": result[0], "caption_entities": result[1]})
                    changed = True
            new_items.append(item)
        if changed:
            updates["media"] = new_items if isinstance(media, list) else new_items[0]

    markup = getattr(method, "reply_markup", None) if "reply_markup" in fields else None
    if markup is not None:
        new_markup = _markup_obj(markup, budget)
        if new_markup is not None:
            updates["reply_markup"] = new_markup

    return method.model_copy(update=updates) if updates else None


# ---- Raw Bot API payloads (rich messages sent by hand, guest answers) ------------------------


def transform_payload(payload: dict) -> dict | None:
    """Premium emoji for a raw Bot API payload, or None when nothing changes or premium emoji are paused."""
    if not enabled():
        return None
    budget = [MAX_EMOJI_PER_MESSAGE]
    out = dict(payload)
    changed = False
    rich = payload.get("rich_message")
    if isinstance(rich, dict):
        new = _rich_update(rich, budget)
        if new is not None:
            out["rich_message"], changed = new, True
    markup = payload.get("reply_markup")
    if isinstance(markup, dict):
        new = _markup_dict(markup, budget)
        if new is not None:
            out["reply_markup"], changed = new, True
    result = payload.get("result")
    if isinstance(result, dict):
        new_result = _result_update(result, budget)
        if new_result is not None:
            out["result"], changed = new_result, True
    return out if changed else None


def _result_update(result: dict, budget: list[int]) -> dict | None:
    """A guest or inline result: its rich content and its inline keyboard."""
    out = dict(result)
    changed = False
    content = result.get("input_message_content")
    if isinstance(content, dict) and isinstance(content.get("rich_message"), dict):
        new = _rich_update(content["rich_message"], budget)
        if new is not None:
            out["input_message_content"] = {**content, "rich_message": new}
            changed = True
    markup = result.get("reply_markup")
    if isinstance(markup, dict):
        new = _markup_dict(markup, budget)
        if new is not None:
            out["reply_markup"], changed = new, True
    return out if changed else None


def should_resend(exc: Exception) -> bool:
    """A Telegram 400 answer to a changed payload: send the payload as written instead."""
    return "(400)" in str(exc)


async def send_raw(post, method: str, payload: dict):
    """Send a raw payload with premium emoji. If Telegram refuses the changed version, send it as written.

    post(method, payload) must raise RuntimeError with Telegram's error text (as the raw helpers do).
    """
    changed = transform_payload(payload)
    if changed is None:
        return await post(method, payload)
    try:
        return await post(method, changed)
    except RuntimeError as exc:
        if not should_resend(exc):
            raise
        note_rejected(str(exc))
        logging.warning("Premium emoji version of %s was refused; sending it as written: %s", method, exc)
        return await post(method, payload)


# ---- Middleware on the aiogram session -------------------------------------------------------


def _called_from_excluded_game() -> bool:
    """True when the send was started by Emoji Guess, found by walking up the call stack."""
    frame = sys._getframe(1)
    for _ in range(300):
        if frame is None:
            return False
        if str(frame.f_globals.get("__name__", "")).startswith(EXCLUDED_MODULES):
            return True
        frame = frame.f_back
    return False


class PremiumEmojiMiddleware(BaseRequestMiddleware):
    async def __call__(self, make_request, bot, method):
        if not enabled():
            return await make_request(bot, method)
        try:
            default = getattr(getattr(bot, "default", None), "parse_mode", None)
            updated = None if _called_from_excluded_game() else _transform(method, default)
        except Exception:
            logging.warning("Premium emoji skipped for %s", type(method).__name__, exc_info=True)
            updated = None
        if updated is None:
            return await make_request(bot, method)
        try:
            return await make_request(bot, updated)
        except TelegramBadRequest as exc:
            note_rejected(str(exc))
            logging.warning(
                "Telegram refused the premium emoji version of %s; sent as written: %s", type(method).__name__, exc
            )
            return await make_request(bot, method)


def install(bot) -> None:
    """Attach the middleware to the bot's session. Called once, from boot_config."""
    bot.session.middleware.register(PremiumEmojiMiddleware())
