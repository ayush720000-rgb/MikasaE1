"""WordChain settlement and the emoji-guess bits helpers.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

import logging

from .. import boot_config
from .. import store
from bot.games import emojiguess
from . import bits_config
from . import bits_io


def _emoji_chat_has_other_game(chat_id: int) -> bool:
    # Emoji Guess itself may be "generating" at this point, so it is ignored in the count.
    return boot_config._game_gate(chat_id, "Emoji Guess", True, ignore="Emoji Guess") is not None


def _emoji_block_reason(chat_id: int) -> tuple[str, str] | None:
    return boot_config._game_gate(chat_id, "Emoji Guess", True)


async def _deduct_emoji_hint_bits(user, amount: int) -> bool:
    async with bits_config.bits_lock:
        data = bits_io._load_bits()
        profile = bits_io._bits_profile(data, user)
        if profile["balance"] < amount:
            bits_io._save_bits(data)
            return False
        profile["balance"] -= amount
        bits_io._save_bits(data)
        return True


async def _record_emoji_guess(user, points: int) -> None:
    async with bits_config.bits_lock:
        data = bits_io._load_bits()
        profile = bits_io._bits_profile(data, user)
        profile["emoji_points"] = bits_config._safe_int(profile.get("emoji_points")) + points
        profile["emoji_correct_guesses"] = bits_config._safe_int(profile.get("emoji_correct_guesses")) + 1
        bits_io._award_points(profile)
        # Emoji Guesser has no bet argument; its default correct-answer reward is 100 Bits.
        profile["balance"] = bits_config._safe_int(profile.get("balance", 0)) + 100
        bits_io._award_xp(profile, 10)
        bits_io._save_bits(data)


emojiguess.emoji_config.configure_integrations(
    deduct_bits=_deduct_emoji_hint_bits,
    record_score=_record_emoji_guess,
    chat_is_busy=_emoji_chat_has_other_game,
    block_reason=_emoji_block_reason,
)


def _load_puzzle_history() -> None:
    try:
        saved = store.get("puzzle_history")
        if saved is None:
            return
        if not isinstance(saved, list):
            raise ValueError("Puzzle history must be a JSON array")
        boot_config.puzzle_history = [value.strip() for value in saved if isinstance(value, str) and value.strip()][
            -bits_config.PUZZLE_HISTORY_LIMIT :
        ]
    except Exception as exc:
        logging.warning("Could not load puzzle history: %s", exc)
        boot_config.puzzle_history = []


def _save_puzzle_history() -> None:
    store.set("puzzle_history", boot_config.puzzle_history[-bits_config.PUZZLE_HISTORY_LIMIT :])


def _normalize_puzzle_text(value: str) -> str:
    return "".join(character.casefold() for character in value if character.isalnum())
