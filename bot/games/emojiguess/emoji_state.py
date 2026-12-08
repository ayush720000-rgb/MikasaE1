"""Emoji Guess: game state and small helpers.

Part of bot/games/emojiguess/ (one of several parts)."""

from typing import Any
import re
import unicodedata


pending_hint_reveals: dict[tuple[int, int, int, int], str] = {}
pending_custom_categories: dict[tuple[int, int], dict[str, Any]] = {}
pending_custom_rounds: dict[tuple[int, int], dict[str, Any]] = {}

# ───────────── HELPERS ─────────────


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s)
