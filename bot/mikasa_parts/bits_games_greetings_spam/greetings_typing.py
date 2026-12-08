"""Automatic greetings and the typing indicator.

Part of bot/mikasa_parts/bits_games_greetings_spam/ (one of several parts)."""

from contextlib import asynccontextmanager
from typing import Any
import asyncio
import logging
import random
import re
import time

from aiogram.types import Message

from .. import boot_config
from .. import members_settings_admin
from .. import chat_party_games


# ════════════════════════════════════════════════════════════
#  Open greetings in groups: "hi everyone", "gm", "gn", "bye all"…
#  Answered only when said to the group (no reply target, no @mention, not to Mikasa),
#  with a cooldown per chat and per person so she never floods a conversation.
# ════════════════════════════════════════════════════════════

GREET_CHAT_COOLDOWN = 120  # seconds between greeting replies in one chat
GREET_USER_COOLDOWN = 900  # seconds before the same person gets another greeting reply
GREET_CHANCE = 0.75  # sometimes stay quiet, like a real person would


def _greet_squash(text: str) -> str:
    """Lowercase, drop punctuation and emoji, and collapse repeated letters (hiii -> hi, byee -> bye)."""
    text = re.sub(r"[^\w\s]", " ", text.lower())
    text = re.sub(r"(\w)\1+", r"\1", text)
    return " ".join(text.split())


_GREET_SUFFIX = {
    _greet_squash(w)
    for w in (
        "everyone",
        "everybody",
        "all",
        "guys",
        "sab",
        "log",
        "logo",
        "friends",
        "folks",
        "group",
        "yaar",
        "bhai",
        "bro",
        "ji",
        "there",
        "ppl",
        "sabko",
    )
}

_GREET_PHRASES = {
    "morning": ("good morning", "gm", "morning", "good mrng", "suprabhat", "shubh prabhat", "subah bakhair"),
    "night": ("good night", "gn", "night", "good nite", "goodnight", "shubh ratri", "shubh raatri", "gud night"),
    "evening": ("good evening", "ge", "good eve"),
    "bye": ("bye", "bye bye", "goodbye", "good bye", "tc", "take care", "alvida", "cya", "see you", "chalo bye"),
    "hello": ("hi", "hey", "hello", "helo", "hola", "namaste", "namaskar", "yo"),
}
_GREET_TABLE: dict[str, str] = {
    _greet_squash(phrase): kind for kind, phrases in _GREET_PHRASES.items() for phrase in phrases
}


def _greeting_kind(text: str) -> str | None:
    words = _greet_squash(text).split()
    while words and words[-1] in _GREET_SUFFIX:  # "gm everyone", "bye all sab"
        words.pop()
    if not words or len(words) > 4:
        return None
    return _GREET_TABLE.get(" ".join(words))


_GREET_REPLIES: dict[str, dict[str, tuple[str, ...]]] = {
    "normal": {
        "hello": (
            "Heyy! kya scene hai? 👀",
            "Hii 🙂 sab theek?",
            "Hey! aaj ka plan kya hai?",
            "Hello 😌 kaisa chal raha hai?",
        ),
        "morning": (
            "Good morning ☀️ chai ho gayi?",
            "Gm ✨ aaj ka din set hai?",
            "Morning! uth gaye ya abhi bhi bed pe ho? 😏",
        ),
        "night": ("Good night 🌙 ab so jao", "Gn ✨ meethe sapne", "Night! kal milte hain 😴"),
        "evening": ("Good evening 🌆 kaisi rahi shaam?", "Evening vibes 🌇 sab theek?"),
        "bye": ("Bye 👋 jaldi wapas aana", "Take care 💗 kal milte hain", "Chal bye 😌 miss mat karna"),
    },
    "romantic": {
        "hello": ("Hiii 💕 kaisa din raha?", "Heyy 🥰 sab theek?"),
        "morning": ("Gm 💖 sabka din achha ho", "Good morning 🌸 chai pee?"),
        "night": ("Gn 🌙 sweet dreams 💤", "Good night 🥰 kal milte hain"),
        "evening": ("Evening 🌆💕 sab theek?", "Good evening 🥰"),
        "bye": ("Bye 💕 jaldi wapas aana", "Take care 🥰"),
    },
    "rude": {
        "hello": ("Hm, kya chahiye? 🙄", "Hello, bolo jaldi 💅"),
        "morning": ("Gm, ab uth bhi jao 😒", "Good morning, shor mat karo 🙄"),
        "night": ("Gn, shor band karo ab 😴", "Good night, bore mat karo"),
        "evening": ("Evening, bore mat karo 🙄", "Evening, kya chahiye ab 💅"),
        "bye": ("Bye, aur mat aana 😌", "Chal bye 💅"),
    },
}
_greet_chat_last: dict[int, float] = {}
_greet_user_last: dict[tuple[int, int], float] = {}
_greet_last_pick: dict[tuple[int, str], int] = {}


async def _maybe_greet(message: Message) -> None:
    """Greet the group when someone says hi / gm / gn / bye to everyone, without flooding."""
    if message.chat.type not in ("group", "supergroup") or message.from_user is None:
        return
    if message.reply_to_message is not None:  # a reply is a conversation with someone, not an open greeting
        return
    if any(ent.type in ("mention", "text_mention") for ent in (message.entities or [])):
        return  # tagging someone: not an open greeting
    kind = _greeting_kind(message.text or "")
    if kind is None:
        return
    now = time.time()
    chat_id, uid = message.chat.id, message.from_user.id
    if now - _greet_chat_last.get(chat_id, 0) < GREET_CHAT_COOLDOWN:
        return
    if now - _greet_user_last.get((chat_id, uid), 0) < GREET_USER_COOLDOWN:
        return
    if random.random() > GREET_CHANCE:
        return
    mode = members_settings_admin.persona_prompts.get_settings(chat_id)["mode"]
    pool = _GREET_REPLIES.get(mode, {}).get(kind) or _GREET_REPLIES["normal"][kind]
    last = _greet_last_pick.get((chat_id, kind))
    options = [i for i in range(len(pool)) if i != last] or list(range(len(pool)))
    pick = random.choice(options)
    _greet_last_pick[(chat_id, kind)] = pick
    _greet_chat_last[chat_id] = now
    _greet_user_last[(chat_id, uid)] = now
    if len(_greet_user_last) > 5000:  # keep the memory small on very busy bots
        _greet_user_last.clear()
    sent = await message.reply(pool[pick])  # threaded to the greeter
    chat_party_games.conversation_replies._remember_conversation_reply(chat_id, sent.message_id)


# ── Typing indicator while Mikasa thinks ───────────────────────────────────
TYPING_SHOW_AFTER = 2.0  # seconds before "typing…" appears (quick replies never show it)
TYPING_MIN_SHOW = 2.0  # once shown, it stays on screen at least this long (reply waits for it)
TYPING_REFRESH = 4.0  # Telegram clears the indicator after ~5s, so it is re-sent before that
# Normal AI chat replies come back in about a second, so the animation is held on screen for a fixed time.
TYPING_CHAT_SHOW_AFTER = 0.0  # "typing…" appears right away for AI chat replies
TYPING_CHAT_MIN_SHOW = 2.5  # and stays on screen for at least this long before the reply lands


@asynccontextmanager
async def _typing_indicator(
    chat_id: int,
    show_after: float = TYPING_SHOW_AFTER,
    min_show: float = TYPING_MIN_SHOW,
    thread_id: int | None = None,
    business_connection_id: str | None = None,
):
    """Show Telegram's 'typing…' status while the block runs. Failures here never break the reply.

    The first action is sent before the block starts (when show_after is 0), then refreshed for the
    whole time it is on screen, including the minimum hold that keeps a fast reply from landing before
    the animation has been seen. Topic chats need message_thread_id or Telegram ignores the action.
    """
    started = time.monotonic()
    extra: dict[str, Any] = {}
    if thread_id:
        extra["message_thread_id"] = thread_id
    if business_connection_id:
        extra["business_connection_id"] = business_connection_id

    async def _send() -> bool:
        try:
            await boot_config.bot.send_chat_action(chat_id, "typing", **extra)
            return True
        except Exception as exc:
            logging.error("Typing indicator failed for chat %s: %r", chat_id, exc)
            return False

    async def _loop(first_sent: bool):
        try:
            if not first_sent:
                await asyncio.sleep(show_after)
                await _send()
            while True:
                await asyncio.sleep(TYPING_REFRESH)
                await _send()
        except asyncio.CancelledError:
            raise

    first_sent = False
    if show_after <= 0:
        first_sent = await _send()  # on the wire before the AI call starts
    task = asyncio.create_task(_loop(first_sent))
    try:
        yield
    finally:
        # Keep the typing animation on screen until min_show seconds have passed, then let the reply land.
        remaining = min_show - (time.monotonic() - started)
        if remaining > 0:
            await asyncio.sleep(remaining)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
