"""Bits: constants and shop items.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

from typing import Any
import asyncio
import os

import cmudict

from .. import boot_config
from .. import style


# ── Dart Bits economy ────────────────────────────────────────
BITS_FILE = os.path.join(boot_config.DATA_DIR, "bits_data.json")
STARTING_BITS = 100
DART_COOLDOWN_SECONDS = 5
DAILY_REWARD = 1_000
DAILY_COOLDOWN_SECONDS = 24 * 60 * 60
REVIVE_COST = 500
PROTECTION_COST_PER_HOUR = 100
PROTECTION_HOURS = 24
KILL_REWARD_MIN = 100
KILL_REWARD_MAX = 500
STEAL_LIMIT = 100_000
STEAL_TAX_PERCENT = 10
ECONOMY_ACTIONS_KEY = "_processed_economy_actions"
ECONOMY_ACTION_HISTORY_LIMIT = 10_000
PUZZLE_HISTORY_LIMIT = 250
CHAIN_START_WORD = "ATLAS"
CHAIN_START_LENGTH = 3
CHAIN_HARD_START_LENGTH = 10
CHAIN_LOBBY_SECONDS = 60
CHAIN_TIME_DROP_EVERY_ROUNDS = 5
CHAIN_TURN_SCHEDULE = (40, 30, 15)
CHAIN_FLOOR_TURN_SECONDS = 15
CHAIN_VALID_ANSWERS_PER_LEVEL = 3
CHAIN_WORD_LENGTH_STEP = 1
CHAIN_MAX_WORD_LENGTH = 12
CHAIN_MAX_PLAYERS = 50
CHAIN_SETTLEMENT_HISTORY = 500


class _LazyWordSet:
    """English word list that loads cmudict only on first use (saves RAM at boot)."""

    _words = None

    def _load(self):
        if self._words is None:
            self._words = frozenset(word.casefold() for word in cmudict.words() if word.isascii() and word.isalpha())
        return self._words

    def __contains__(self, item):
        return item in self._load()

    def __iter__(self):
        return iter(self._load())

    def __len__(self):
        return len(self._load())


ENGLISH_WORDS = _LazyWordSet()
bits_lock = asyncio.Lock()
chain_lock = asyncio.Lock()
dart_user_locks: dict[int, asyncio.Lock] = {}
dice_last_roll: dict[int, float] = {}
SHOP_ITEMS = {
    "teddy": {"emoji": "🧸", "price": 150, "desc": "A cuddly teddy bear"},
    "rose": {"emoji": "🌹", "price": 50, "desc": "A single red rose"},
    "ring": {"emoji": "💍", "price": 500, "desc": "A shiny ring"},
    "crown": {"emoji": "👑", "price": 1000, "desc": "Fit for a champion"},
    "trophy": {"emoji": "🏆", "price": 750, "desc": "Brag-worthy trophy"},
    "diamond": {"emoji": "💎", "price": 2000, "desc": "The ultimate flex"},
}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


_SMALL_CAPS = style.SMALL_CAPS_MAP


_small_caps = style.small_caps


_BOLD_SERIF = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳",
)
_BOLD_SANS = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇",
)


def _bold_serif(text: str) -> str:
    return str(text).translate(_BOLD_SERIF)


def _bold_sans(text: str) -> str:
    return str(text).translate(_BOLD_SANS)
