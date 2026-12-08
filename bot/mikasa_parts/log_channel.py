"""Mikasa log channel: readable log updates in a Telegram channel, with errors pinned.

Part of bot/mikasa_parts/ (one of several parts).

  * Every WARNING and above from the bot's own logging is sent to LOG_CHANNEL_ID as a
    blockquote card. Tracebacks go in an expandable quote so the card stays short.
  * ERROR and CRITICAL cards are pinned (silently) so they stay visible in the channel.
  * Identical messages within a minute are sent once.
  * Startup, shutdown and /logtest post cards too.

Set LOG_CHANNEL_ID to 0 (or leave it empty) to turn the channel off. The bot must be an admin
in the channel with permission to post and to pin messages.
"""

import asyncio
import html
import logging
import os
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone

from aiogram.filters import Command
from aiogram.types import Message

from . import boot_config

_raw_id = os.getenv("LOG_CHANNEL_ID", "-1003457841516").strip()
LOG_CHANNEL_ID = int(_raw_id) if _raw_id.lstrip("-").isdigit() else 0

IST = timezone(timedelta(hours=5, minutes=30))
DEDUPE_SECONDS = 60
MAX_QUEUE = 300  # if the channel falls far behind, extra warnings are dropped, not queued forever
SEND_GAP = 0.4  # seconds between posts, to stay well under Telegram's limit for one chat
_IGNORED_LOGGERS = ("aiohttp", "telethon", "httpx", "asyncio", "aiogram")
_LEVEL_NAMES = {logging.WARNING: "WARNING", logging.ERROR: "ERROR", logging.CRITICAL: "CRITICAL"}
_LEVEL_ICONS = {logging.WARNING: "⚠️", logging.ERROR: "🚨", logging.CRITICAL: "🚨"}

_queue: asyncio.Queue | None = None
_loop: asyncio.AbstractEventLoop | None = None
_recent: dict[str, float] = {}
_handler: "_ChannelHandler | None" = None


def _esc(value) -> str:
    return html.escape(str(value), quote=False)


def _now() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def card(icon: str, title: str, lines=(), detail: str | None = None) -> str:
    """One readable log card: a title quote, an optional body quote, and an expandable detail quote."""
    out = [f"<blockquote>{icon} <b>{_esc(title)}</b>\n🕒 {_esc(_now())}</blockquote>"]
    body = "\n".join(f"<b>{_esc(label)}:</b> {_esc(value)}" for label, value in lines)
    if body:
        out.append(f"<blockquote>{body}</blockquote>")
    if detail:
        out.append(f"<blockquote expandable>{_esc(detail[-2500:])}</blockquote>")
    return "\n".join(out)


async def send_card(text: str, pin: bool = False) -> str | None:
    """Post a card to the log channel. Returns None on success, or the error text."""
    if not LOG_CHANNEL_ID:
        return "the log channel is turned off (LOG_CHANNEL_ID is 0 or empty)"
    try:
        sent = await boot_config.bot.send_message(
            LOG_CHANNEL_ID, text[:4000], parse_mode="HTML", disable_web_page_preview=True
        )
        if pin:
            await boot_config.bot.pin_chat_message(LOG_CHANNEL_ID, sent.message_id, disable_notification=True)
        return None
    except Exception as exc:
        return str(exc)


async def post_event(icon: str, title: str, lines=(), pin: bool = False) -> None:
    """Fire-and-forget event card (startup, shutdown). Never raises."""
    error = await send_card(card(icon, title, lines), pin=pin)
    if error:
        sys.stderr.write(f"log channel: could not post '{title}': {error}\n")


class _ChannelHandler(logging.Handler):
    """Forwards WARNING and above to the event loop, where the sender posts them."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if record.levelno < logging.WARNING or _loop is None or _loop.is_closed():
                return
            if record.name == __name__ or record.name.startswith(_IGNORED_LOGGERS):
                return
            detail = None
            if record.exc_info and record.exc_info[1] is not None:
                detail = "".join(traceback.format_exception(*record.exc_info))
            payload = (record.levelno, record.name, record.getMessage(), detail)
            _loop.call_soon_threadsafe(_enqueue, payload)
        except Exception:
            pass  # a logging handler must never raise back into the bot


def _enqueue(payload) -> None:
    if _queue is None or _queue.qsize() >= MAX_QUEUE:
        return
    level, name, message, detail = payload
    key = f"{level}:{name}:{message[:120]}"
    now = time.monotonic()
    if now - _recent.get(key, -DEDUPE_SECONDS * 2) < DEDUPE_SECONDS:
        return
    _recent[key] = now
    if len(_recent) > 500:
        _recent.clear()
    _queue.put_nowait(payload)


async def _sender() -> None:
    while True:
        level, name, message, detail = await _queue.get()
        lines = [("module", name.split(".")[-1]), ("message", message[:1500])]
        text = card(
            _LEVEL_ICONS.get(level, "⚠️"),
            f"{_LEVEL_NAMES.get(level, 'LOG')} · {name.split('.')[-1]}",
            lines[:1],
            detail=detail,
        )
        if message:
            text += f"\n<blockquote>{_esc(message[:1500])}</blockquote>"
        error = await send_card(text, pin=level >= logging.ERROR)
        if error:
            sys.stderr.write(f"log channel: post failed: {error}\n")
        await asyncio.sleep(SEND_GAP)


def start() -> None:
    """Attach the handler and start the sender. Call once, from inside the running event loop."""
    global _queue, _loop, _handler
    if not LOG_CHANNEL_ID or _handler is not None:
        return
    _loop = asyncio.get_running_loop()
    _queue = asyncio.Queue()
    _handler = _ChannelHandler(level=logging.WARNING)
    logging.getLogger().addHandler(_handler)
    boot_config._spawn(_sender())


def stop() -> None:
    """Detach the handler so shutdown messages are not lost to a dead loop."""
    global _handler
    if _handler is not None:
        logging.getLogger().removeHandler(_handler)
        _handler = None


@boot_config.dp.message(Command("logtest", ignore_mention=False))
async def cmd_logtest(message: Message):
    """Owner only, in DM: send a test card to the log channel."""
    if message.chat.type != "private" or message.from_user is None:
        return
    if not boot_config.is_bot_owner_id(message.from_user.id):
        return
    error = await send_card(
        card("🧪", "log channel test", [("status", "connected"), ("sent by", "owner")]), pin=False
    )
    if error:
        await message.reply(
            f"❌ <b>Could not post to the log channel</b>\n{_esc(error)}\n"
            "Check that the bot is an admin there with permission to post.",
            parse_mode="HTML",
        )
    else:
        await message.reply("✅ Test card sent to the log channel.")
