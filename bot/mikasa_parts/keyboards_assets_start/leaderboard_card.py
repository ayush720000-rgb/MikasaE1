"""Leaderboard card rendering and posting.

Part of bot/mikasa_parts/keyboards_assets_start/ (one of several parts)."""

from typing import Any
import asyncio
import html
import json
import logging
import re
import time

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, FSInputFile, ReplyParameters
import aiohttp

from .. import boot_config
from .. import bits_storage
from .. import premium_emoji
from . import assets_welcome
from . import keyboards


_lb_file_id: str | None = None  # cached Telegram file_id of the leaderboard image


def _leaderboard_rich_content(caption: str) -> str:
    """Render leaderboard text with Telegram Rich Messages and preserve player mentions/table layout."""
    rows = []
    other = []
    for line in (caption or "").splitlines():
        match = re.search(r'<a href="tg://user\?id=(\d+)">(.*?)</a>\s*[•·]\s*(.*)', line)
        if match:
            uid, name, score = match.groups()
            name = re.sub(r"<[^>]+>", "", html.unescape(name)).replace("|", r"\|")
            score = re.sub(r"<[^>]+>", "", html.unescape(score)).replace("|", r"\|")
            rank_match = re.search(r"(🥇|🥈|🥉|[0-9]️⃣|🔟|#\d+)", line)
            rank = rank_match.group(1) if rank_match else str(len(rows) + 1)
            rows.append((rank, f"[{name}](tg://user?id={uid})", score))
        else:
            clean = re.sub(r'<a href="tg://user\?id=\d+">(.*?)</a>', r"\1", line)
            clean = re.sub(r"</?(?:b|strong)>", "**", clean)
            clean = re.sub(r"</?(?:i|em)>", "*", clean)
            clean = re.sub(r"</?(?:u|s|code|blockquote|pre)(?:\s+[^>]*)?>", "", clean)
            clean = html.unescape(clean).strip()
            if clean:
                other.append(clean)
    if rows:
        table = ["| Rank | Player | Score |", "|:--|:--|--:|"]
        table.extend(f"| {rank} | {name} | {score} |" for rank, name, score in rows)
        header, footer = other[:4], other[4:]
        content = "\n\n".join(part for part in ("\n".join(header), "\n".join(table), "\n".join(footer)) if part)
    else:
        content = "\n".join(other) or "🏆 **Leaderboard**"
    # Embed the actual local image as media in the same Rich Message, not a separate photo.
    return "![🏆 Mikasa Leaderboard](tg://photo?id=leaderboard_image)\n\n" + content[:12000]


_tg_session: aiohttp.ClientSession | None = None


async def _tg_http() -> aiohttp.ClientSession:
    """One keep-alive HTTP session for raw Bot API calls (no new TLS handshake per request)."""
    global _tg_session
    if _tg_session is None or _tg_session.closed:
        _tg_session = aiohttp.ClientSession()
    return _tg_session


_RICH_LEADERBOARD_OFF_UNTIL = 0.0  # after a Rich send fails, skip straight to the photo for a while

_LB_IMAGE_FILE_ID: str | None = None  # Telegram's id for the leaderboard image: uploaded once, then reused


async def _post_rich_leaderboard(chat_id, caption, reply_markup, reply_to_message_id, file_id) -> Message:
    """The leaderboard card as one Rich Message with its buttons. Premium emoji added where it applies."""

    def card(photo_ref: str) -> dict:
        return {
            "markdown": _leaderboard_rich_content(caption),
            "media": [{"id": "leaderboard_image", "media": {"type": "photo", "media": photo_ref}}],
        }

    rich = card(file_id or "attach://leaderboard_photo")
    markup = reply_markup.model_dump(mode="json", exclude_none=True) if reply_markup is not None else None
    payload = {"rich_message": rich}
    if markup is not None:
        payload["reply_markup"] = markup
    changed = premium_emoji.transform_payload(payload)
    if changed is not None:
        try:
            return await _post_rich_leaderboard_once(
                chat_id, changed["rich_message"], changed.get("reply_markup"), reply_to_message_id, file_id
            )
        except RuntimeError as exc:
            if not premium_emoji.should_resend(exc):
                raise
            premium_emoji.note_rejected(str(exc))
            logging.warning("Premium emoji leaderboard was refused; sending it as written: %s", exc)
    return await _post_rich_leaderboard_once(chat_id, rich, markup, reply_to_message_id, file_id)


async def _post_rich_leaderboard_once(chat_id, rich, markup, reply_to_message_id, file_id) -> Message:
    global _LB_IMAGE_FILE_ID
    form = aiohttp.FormData()
    form.add_field("chat_id", str(chat_id))
    form.add_field("rich_message", json.dumps(rich, ensure_ascii=False))
    if markup is not None:
        form.add_field("reply_markup", json.dumps(markup, ensure_ascii=False))
    if reply_to_message_id is not None:
        form.add_field(
            "reply_parameters", json.dumps({"message_id": reply_to_message_id, "allow_sending_without_reply": True})
        )
    url = f"https://api.telegram.org/bot{boot_config.BOT_TOKEN}/sendRichMessage"
    session = await _tg_http()
    timeout = aiohttp.ClientTimeout(total=30)
    if file_id:
        async with session.post(url, data=form, timeout=timeout) as response:
            result = await response.json(content_type=None)
    else:
        image_bytes = await asyncio.to_thread(assets_welcome.LEADERBOARD_IMAGE.read_bytes)
        form.add_field(
            "leaderboard_photo",
            image_bytes,
            filename=assets_welcome.LEADERBOARD_IMAGE.name,
            content_type="image/png",
        )
        async with session.post(url, data=form, timeout=timeout) as response:
            result = await response.json(content_type=None)
    if not result.get("ok") or not isinstance(result.get("result"), dict):
        raise RuntimeError(
            f"Telegram sendRichMessage failed ({result.get('error_code')}): "
            f"{result.get('description', 'unknown error')}"
        )
    sent = Message.model_validate(result["result"])
    if _LB_IMAGE_FILE_ID is None and sent.photo:
        _LB_IMAGE_FILE_ID = sent.photo[-1].file_id
    return sent


async def _send_leaderboard_rich_photo(
    chat_id: int,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    reply_to_message_id: int | None = None,
) -> Message:
    """Send the image, native Rich Message formatting/table, and buttons as one Telegram message."""
    global _LB_IMAGE_FILE_ID
    try:
        return await _post_rich_leaderboard(chat_id, caption, reply_markup, reply_to_message_id, _LB_IMAGE_FILE_ID)
    except RuntimeError:
        if _LB_IMAGE_FILE_ID is None:
            raise
        _LB_IMAGE_FILE_ID = None  # the cached id was refused: upload the image again, once
        return await _post_rich_leaderboard(chat_id, caption, reply_markup, reply_to_message_id, None)


async def _send_leaderboard_photo(
    chat_id: int,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    reply_to_message_id: int | None = None,
) -> Message:
    """Send the leaderboard image and content together, keeping the supplied buttons."""
    global _RICH_LEADERBOARD_OFF_UNTIL
    if time.time() >= _RICH_LEADERBOARD_OFF_UNTIL:
        try:
            return await _send_leaderboard_rich_photo(chat_id, caption, reply_markup, reply_to_message_id)
        except Exception as exc:
            _RICH_LEADERBOARD_OFF_UNTIL = time.time() + 600  # skip Rich for 10 min after a failure
            logging.warning(
                "Rich leaderboard image failed (%s); using photo-caption fallback",
                type(exc).__name__,
            )
    # Keep the image attached even when Telegram's Rich Message endpoint is unavailable.
    global _LB_IMAGE_FILE_ID
    kwargs: dict[str, Any] = {
        "chat_id": chat_id,
        "photo": _LB_IMAGE_FILE_ID or FSInputFile(str(assets_welcome.LEADERBOARD_IMAGE)),
        "caption": caption[:1024],
        "parse_mode": "HTML",
    }
    if reply_markup is not None:
        kwargs["reply_markup"] = reply_markup
    if reply_to_message_id is not None:
        kwargs["reply_parameters"] = ReplyParameters(message_id=reply_to_message_id, allow_sending_without_reply=True)
    try:
        sent = await boot_config.bot.send_photo(**kwargs)
    except TelegramAPIError:
        if not _LB_IMAGE_FILE_ID:
            raise
        _LB_IMAGE_FILE_ID = None
        kwargs["photo"] = FSInputFile(str(assets_welcome.LEADERBOARD_IMAGE))
        sent = await boot_config.bot.send_photo(**kwargs)
    if _LB_IMAGE_FILE_ID is None and sent.photo:
        _LB_IMAGE_FILE_ID = sent.photo[-1].file_id
    return sent


async def _send_leaderboard_card(
    chat_id: int,
    data: dict,
    viewer_id: int | None,
    scope: str,
    metric: str,
    reply_markup: InlineKeyboardMarkup,
    reply_to_message_id: int | None = None,
) -> Message:
    """Send each leaderboard with its image/content attached and preserve its buttons."""
    caption = bits_storage.leaderboard._leaderboard_text(data, chat_id, viewer_id, scope, metric)
    return await _send_leaderboard_photo(chat_id, caption, reply_markup, reply_to_message_id)


async def _lb_render(call: CallbackQuery, category: str, scope: str) -> None:
    """Render every leaderboard scope with its image and native Rich formatting attached."""
    if call.message is None or call.from_user is None:
        return
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        bits_storage.bits_io._bits_profile(data, call.from_user)
        bits_storage.bits_io._save_bits(data)
    msg = call.message
    user_id = call.from_user.id
    keyboard = keyboards.leaderboard_scope_keyboard(category, scope, back_callback="lb:categories")
    state = boot_config.navigation_message_context.get((msg.chat.id, msg.message_id), {})
    parent = state.get("parent") or "leaderboard_categories"
    root_parent = state.get("root_parent") or "economy"
    reply_to = leaderboard_reply_to.get((msg.chat.id, msg.message_id))
    sent = await _send_leaderboard_card(msg.chat.id, data, user_id, scope, category, keyboard, reply_to)
    _lb_remember(sent, reply_to)
    boot_config.register_navigation_message(sent, user_id, "leaderboard_detail", parent=parent, root_parent=root_parent)
    try:
        await msg.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


async def _show_leaderboard_categories(call: CallbackQuery) -> None:
    """Show category picker with the same attached image and native Rich Message style."""
    if call.message is None or call.from_user is None:
        return
    reply_to = leaderboard_reply_to.get((call.message.chat.id, call.message.message_id))
    sent = await _send_leaderboard_photo(
        call.message.chat.id, keyboards.leaderboard_category_text(), keyboards.leaderboard_category_keyboard(), reply_to
    )
    _lb_remember(sent, reply_to)
    boot_config.register_navigation_message(
        sent, call.from_user.id, "leaderboard_categories", parent="economy", root_parent="economy"
    )
    try:
        await call.message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


# leaderboard message id -> the /leaderboard command message it came from (for replies)
leaderboard_reply_to: dict[tuple[int, int], int] = {}


def _lb_remember(sent: Message, reply_to: int | None) -> None:
    if reply_to is not None:
        leaderboard_reply_to[(sent.chat.id, sent.message_id)] = reply_to
