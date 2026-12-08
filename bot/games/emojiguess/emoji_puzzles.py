"""Emoji Guess: emoji text, hints and puzzle bank.

Part of bot/games/emojiguess/ (one of several parts)."""

from typing import Any
import html
import json
import logging
import os
import re
import unicodedata

from aiogram import Bot
from aiogram.enums import ChatMemberStatus

from .. import local_games
from . import emoji_config
from . import emoji_state


def _emoji_components(value: str | list[str]) -> list[str]:
    if isinstance(value, list):
        return [component for part in value for component in _emoji_components(str(part).strip())]

    text = re.sub(r"\s*=\s*\?$", "", str(value).strip())
    if not text:
        return []
    if "+" in text:
        return [component for part in text.split("+") for component in _emoji_components(part.strip())]

    components: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        index += 1
        if char.isspace() or char in ",;":
            continue

        component = char
        code = ord(char)
        if 0x1F1E6 <= code <= 0x1F1FF and index < len(text):
            next_code = ord(text[index])
            if 0x1F1E6 <= next_code <= 0x1F1FF:
                component += text[index]
                index += 1

        while index < len(text) and _is_emoji_extension(text[index]):
            component += text[index]
            index += 1

        while index < len(text) and text[index] == "\u200d":
            component += text[index]
            index += 1
            if index < len(text):
                component += text[index]
                index += 1
                while index < len(text) and _is_emoji_extension(text[index]):
                    component += text[index]
                    index += 1

        components.append(component)
    return components


def format_emoji_question(value: str | list[str]) -> str:
    parts = _emoji_components(value)
    return f"{' + '.join(parts)} = ?" if parts else "🤔 = ?"


def _letters(answer: str) -> list[str]:
    return [ch for ch in answer if not ch.isspace()]


def max_hints(answer: str) -> int:
    return max(1, len(_letters(answer)) - 1)  # never reveal the full answer


def make_hint(answer: str, n: int) -> str:
    """Same look as Word Scramble hints: the first n letters shown, the rest as ＿."""
    shown = 0
    parts = []
    for word in answer.split():
        cells = []
        for ch in word:
            cells.append(ch.upper() if shown < n else "＿")
            shown += 1
        parts.append(" ".join(cells))
    return "   ".join(parts)


def _mention(user_id: int, name: str) -> str:
    """Clickable mention, same as the other word games (drops broken half-surrogates from fancy fonts)."""
    clean = str(name or "").encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
    return f'<a href="tg://user?id={user_id}">{html.escape(clean, quote=False)}</a>'


async def is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    if chat_id > 0:
        return True
    try:
        m = await bot.get_chat_member(chat_id, user_id)
        return m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return False


async def can_control(bot: Bot, game: emoji_config.Game, user_id: int) -> bool:
    return user_id == game.starter_id or await is_admin(bot, game.chat_id, user_id)


def _is_emoji_extension(char: str) -> bool:
    code = ord(char)
    return (
        unicodedata.category(char) in {"Mn", "Mc", "Me"}
        or 0xFE00 <= code <= 0xFE0F
        or 0xE0100 <= code <= 0xE01EF
        or 0x1F3FB <= code <= 0x1F3FF
        or 0xE0020 <= code <= 0xE007F
    )


def _is_emoji_component(value: str) -> bool:
    component = value.strip()
    if not component or _emoji_components(component) != [component]:
        return False

    has_emoji_base = False
    is_keycap = "\u20e3" in component
    for char in component:
        code = ord(char)
        if char == "\u200d" or _is_emoji_extension(char):
            continue
        if is_keycap and char in "#*0123456789":
            has_emoji_base = True
            continue
        if 0x1F000 <= code <= 0x1FAFF or 0x2600 <= code <= 0x27BF or unicodedata.category(char) == "So":
            has_emoji_base = True
            continue
        return False
    return has_emoji_base


def _is_single_word_answer(value: str) -> bool:
    answer = value.strip()
    return len(answer) <= 24 and re.fullmatch(r"[^\W\d_]+(?:['’.-][^\W\d_]+)*", answer, re.UNICODE) is not None


def _is_reasoning_part(value: str) -> bool:
    part = value.strip()
    return len(part) <= 40 and re.fullmatch(r"[^\W\d_]+(?:[ '-][^\W\d_]+)*", part, re.UNICODE) is not None




# ───────────── CURATED PUZZLE BANK (primary source for built-in categories) ─────────────
PUZZLE_BANK_FILE = os.path.join(emoji_config.BOT_DIR, "data", "emoji_puzzle_bank.txt")
_PUZZLE_BANK: dict[tuple[str, str], list[dict[str, Any]]] | None = None
_recent_bank_answers: dict[tuple[str, str], list[str]] = {}


def _load_puzzle_bank() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Parse the hand-written bank, dropping any line that fails validation."""
    global _PUZZLE_BANK
    if _PUZZLE_BANK is not None:
        return _PUZZLE_BANK
    bank: dict[tuple[str, str], list[dict[str, Any]]] = {}
    key = None
    try:
        with open(PUZZLE_BANK_FILE, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        logging.getLogger(__name__).exception("Could not read emoji puzzle bank")
        lines = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]") and ":" in line:
            cat, diff = line[1:-1].split(":", 1)
            key = (cat.strip().casefold(), diff.strip().casefold())
            bank.setdefault(key, [])
            continue
        cols = [c.strip() for c in line.split("|")]
        if key is None or len(cols) != 4:
            continue
        emojis = _emoji_components(cols[0].split())
        parts = [x.strip().upper() for x in cols[2].split("/")]
        answer, answer_emoji = cols[1], cols[3]
        expected = 3 if key[1] == "hard" else 2
        if (
            len(emojis) == expected
            and len(set(emojis)) == expected
            and all(_is_emoji_component(e) for e in emojis)
            and len(parts) == expected
            and all(_is_reasoning_part(x) for x in parts)
            and _is_emoji_component(answer_emoji)
            and _is_single_word_answer(answer)
        ):
            bank[key].append(
                {
                    "emojis": emojis,
                    "emoji_parts": parts,
                    "answer": answer,
                    "answer_emoji": answer_emoji,
                }
            )
        else:
            logging.getLogger(__name__).warning("Skipping invalid bank puzzle: %r", line)
    _PUZZLE_BANK = bank
    return bank


_CATEGORY_ALIASES = {
    "movie": "movies",
    "film": "movies",
    "films": "movies",
    "company": "companies",
    "brand": "companies",
    "brands": "companies",
    "item": "items",
    "object": "items",
    "objects": "items",
}


def _bank_pick(difficulty: str, category: str, n: int) -> list[dict[str, Any]]:
    """Distinct bank puzzles, least-recently-played first; history persists across restarts."""
    cat = category.strip().casefold()
    cat = _CATEGORY_ALIASES.get(cat, cat)
    pool = _load_puzzle_bank().get((cat, difficulty), [])
    if not pool:
        return []
    picks = local_games.get_engine().pick(
        f"emoji:{cat}:{difficulty}",
        pool,
        n=min(n, len(pool)),
        key=lambda p: emoji_state.norm(p["answer"]),
        game="emoji",
    )
    local_games.get_engine().ok("emoji")
    return [{**p, "emojis": list(p["emojis"]), "emoji_parts": list(p["emoji_parts"])} for p in picks]


def _parse_json_object(raw: str) -> dict | None:
    """Tolerant JSON parse: strips <think> blocks and code fences."""
    text = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        payload = json.loads(text[start : end + 1])
    except (TypeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


# NOTE: legacy AI helper, no longer called by the game flow (kept for compatibility).


async def generate_puzzles(difficulty: str, n: int, category: str) -> list:
    """Curated, validated bank only (no AI). Unknown custom categories return no puzzles."""
    if difficulty not in emoji_config.POINTS:
        raise ValueError("Unknown Emoji Guesser difficulty")
    if not category or len(category.strip()) > 40:
        raise ValueError("Emoji Guesser category is missing or too long")
    # Local-only: curated, validated bank. No AI call is made for any category.
    return _bank_pick(difficulty, category, n)
