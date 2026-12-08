"""Bits: in-memory state, loading, saving and per-user profile.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

from collections.abc import MutableMapping
import asyncio
import json
import os
import time

from .. import store
from ..lazy import LazyModule
from . import bits_config

members_settings_admin = LazyModule("bot.mikasa_parts", "members_settings_admin")
main_database = LazyModule("bot.mikasa_parts", "main_database")


# ── Bits storage ──────────────────────────────────────────────────────────────────────────────
# With MONGODB_URI set, every top-level key of the Bits data (one per user, plus the "_…" settings
# keys) is its own document in collection mikasa_bits. Only the profiles a command actually touches are parsed
# and only those rows are written back, so memory, CPU and disk stay flat as the player count grows.
# Without a database the original single-file store below is used unchanged.
_BITS_DB = False  # True once Bits are being served from MongoDB
_BITS_ROWS: dict[str, str] = {}  # key -> compact JSON text: the live copy of the data
_bits_dirty: set[str] = set()  # keys changed since the last database write
_bits_gone: set[str] = set()  # keys deleted since the last database write


def _bits_text(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class _BitsView(MutableMapping):
    """Dict-like stand-in for the old whole-file dict: a profile is parsed the first time it is read."""

    __slots__ = ("_parsed", "_removed")

    def __init__(self) -> None:
        self._parsed: dict = {}
        self._removed: set = set()

    def __getitem__(self, key):
        if key in self._parsed:
            return self._parsed[key]
        if key in self._removed or key not in _BITS_ROWS:
            raise KeyError(key)
        value = json.loads(_BITS_ROWS[key])
        self._parsed[key] = value
        return value

    def __setitem__(self, key, value) -> None:
        self._removed.discard(key)
        self._parsed[key] = value

    def __delitem__(self, key) -> None:
        if key not in self:
            raise KeyError(key)
        self._parsed.pop(key, None)
        self._removed.add(key)

    def __contains__(self, key) -> bool:
        return key in self._parsed or (key in _BITS_ROWS and key not in self._removed)

    def _keys(self) -> list:
        stored = [k for k in _BITS_ROWS if k not in self._removed]
        return stored + [k for k in self._parsed if k not in _BITS_ROWS]

    def __iter__(self):
        return iter(self._keys())

    def __len__(self) -> int:
        return len(self._keys())


def _bits_kick() -> None:
    if main_database.DB_ENABLED and (main_database._db_flusher is None or main_database._db_flusher.done()):
        main_database._db_flusher = asyncio.get_running_loop().create_task(main_database._db_flush())


def _bits_commit(view: "_BitsView") -> None:
    global _BITS_VERSION
    for key in list(view._removed):
        if _BITS_ROWS.pop(key, None) is not None:
            _bits_dirty.discard(key)
            _bits_gone.add(key)
            _BITS_VERSION += 1
    view._removed.clear()
    for key, value in view._parsed.items():
        text = _bits_text(value)
        if _BITS_ROWS.get(key) != text:
            _BITS_ROWS[key] = text
            _bits_dirty.add(key)
            _bits_gone.discard(key)
            _BITS_VERSION += 1


_BITS_VERSION = 0  # bumps whenever stored Bits data really changes; leaderboards cache against it
_LB_CACHE: dict[tuple, dict] = {}


def _load_bits() -> dict[str, dict]:
    if _BITS_DB:
        return _BitsView()
    return _load_bits_file()


def _save_bits(data: dict[str, dict]) -> None:
    global _BITS_VERSION
    if not _BITS_DB:
        _BITS_VERSION += 1
        return _save_bits_file(data)
    if not isinstance(data, _BitsView):  # a plain dict is treated as the complete data set
        view = _BitsView()
        for key in list(_BITS_ROWS):
            if key not in data:
                del view[key]
        for key, value in data.items():
            view[key] = value
        data = view
    _bits_commit(data)
    _bits_kick()


class _BitsFileSnapshot(dict):
    """Bits read from the single-file store. Only snapshots of the live store are leaderboard-cacheable."""


def _load_bits_file() -> dict[str, dict]:
    if not os.path.exists(bits_config.BITS_FILE):
        return _BitsFileSnapshot()
    with open(bits_config.BITS_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError("Bits data must be a JSON object")
    return _BitsFileSnapshot(data)


def _save_bits_file(data: dict[str, dict]) -> None:
    store.write_text_atomic(bits_config.BITS_FILE, json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def _award_xp(profile: dict, amount: int) -> int:
    """Persisted XP: every 100 XP advances one level."""
    amount = max(0, bits_config._safe_int(amount))
    old_level = bits_config._safe_int(profile.get("level", 0))
    profile["xp"] = max(0, bits_config._safe_int(profile.get("xp", 0))) + amount
    profile["level"] = profile["xp"] // 100
    return max(0, profile["level"] - old_level)


GAME_POINTS_PER_CORRECT = 2
_LEGACY_POINT_FIELDS = (
    "describer_points",
    "scramble_points",
    "rapidtyping_points",
    "word_hush_points",
    "wordseek_points",
)


def _award_points(profile: dict, amount: int = GAME_POINTS_PER_CORRECT) -> int:
    """Leaderboard Points: +2 for every correct game answer (games only)."""
    profile["points"] = max(0, bits_config._safe_int(profile.get("points", 0))) + max(0, bits_config._safe_int(amount))
    return profile["points"]


async def _grant_game_points(user, amount: int = GAME_POINTS_PER_CORRECT) -> None:
    async with bits_config.bits_lock:
        data = _load_bits()
        _award_points(_bits_profile(data, user), amount)
        _save_bits(data)


def _xp_for_value(value: int) -> int:
    """Small, bounded XP award based on the value of an economy action."""
    return min(100, max(1, int(max(0, value) ** 0.5))) if value > 0 else 0


def _bits_profile(data: dict[str, dict], user) -> dict:
    uid = str(user.id)
    profile = data.setdefault(
        uid,
        {
            "name": members_settings_admin.mentions_members.clean_name(user.full_name or user.first_name or "Player"),
            "balance": bits_config.STARTING_BITS,
            "inventory": {},
            "last_dart": 0,
            "last_daily": 0,
            "kills": 0,
            "deaths": 0,
            "dead": False,
            "protected_until": 0,
            "is_bot": bool(getattr(user, "is_bot", False)),
            "is_deleted": bool(members_settings_admin.mod_target._is_deleted_account(user)),
            "username": getattr(user, "username", None),
            "dart_wins": 0,
            "scramble_wins": 0,
            "scramble_points": 0,
            "chain_wins": 0,
            "chain_winnings": 0,
            "emoji_points": 0,
            "emoji_correct_guesses": 0,
            "xp": 0,
            "level": 0,
            "points": 0,
            "word_hush_wins": 0,
            "word_hush_points": 0,
            "rapidtyping_points": 0,
            "describer_points": 0,
        },
    )
    profile["name"] = user.full_name or user.first_name or "Player"
    profile.setdefault("balance", bits_config.STARTING_BITS)
    profile.setdefault("inventory", {})
    profile.setdefault("last_dart", 0)
    profile.setdefault("last_daily", 0)
    profile.setdefault("kills", 0)
    profile.setdefault("deaths", 0)
    profile.setdefault("dead", False)
    profile.setdefault("protected_until", 0)
    profile["is_bot"] = bool(getattr(user, "is_bot", profile.get("is_bot", False)))
    profile["is_deleted"] = bool(getattr(user, "is_deleted", profile.get("is_deleted", False)))
    profile["username"] = getattr(user, "username", None)
    profile.setdefault("dart_wins", 0)
    profile.setdefault("scramble_wins", 0)
    profile.setdefault("scramble_points", 0)
    profile.setdefault("word_hush_points", 0)
    profile.setdefault("rapidtyping_points", 0)
    profile.setdefault("describer_points", 0)
    profile.setdefault("chain_wins", 0)
    profile.setdefault("chain_winnings", 0)
    profile.setdefault("emoji_points", 0)
    profile.setdefault("emoji_correct_guesses", 0)
    profile.setdefault("xp", 0)
    profile.setdefault("level", 0)
    if "points" not in profile:  # one-time migration of the old per-game +2 counters
        profile["points"] = sum(bits_config._safe_int(profile.get(key, 0)) for key in _LEGACY_POINT_FIELDS)
    profile["points"] = max(0, bits_config._safe_int(profile.get("points", 0)))
    profile.setdefault("word_hush_wins", 0)
    profile.setdefault("rapidtyping_wins", 0)
    profile.setdefault("wordseek_wins", 0)
    profile["xp"] = max(0, bits_config._safe_int(profile.get("xp", 0)))
    profile["level"] = profile["xp"] // 100
    profile["word_hush_wins"] = max(0, bits_config._safe_int(profile.get("word_hush_wins", 0)))
    profile["wordseek_wins"] = max(0, bits_config._safe_int(profile.get("wordseek_wins", 0)))
    try:
        profile["balance"] = max(0, int(profile["balance"]))
    except (TypeError, ValueError, OverflowError):
        profile["balance"] = bits_config.STARTING_BITS
    if not isinstance(profile["inventory"], dict):
        profile["inventory"] = {}
    else:
        inventory = {}
        for item_name, quantity in profile["inventory"].items():
            try:
                quantity = int(quantity)
            except (TypeError, ValueError, OverflowError):
                continue
            if quantity > 0:
                inventory[str(item_name).casefold()] = quantity
        profile["inventory"] = inventory
    try:
        protected_until = float(profile.get("protected_until", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        protected_until = 0
    if not protected_until > time.time():
        profile["protected_until"] = 0
    return profile
