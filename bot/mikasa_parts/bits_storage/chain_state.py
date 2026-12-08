"""WordChain: saved state, stakes, refunds and recovery.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

from types import SimpleNamespace
import logging

from .. import boot_config
from .. import store
from . import bits_config
from . import bits_io


def _save_chain_state() -> None:
    snapshot = {
        str(chat_id): {key: value for key, value in game.items() if not key.endswith("_task")}
        for chat_id, game in boot_config.active_chains.items()
    }
    store.set("word_atlas_state", snapshot)


def _record_chain_stake(data: dict, game_id: str, user, stake: int) -> dict | None:
    profile = bits_io._bits_profile(data, user)
    if profile["balance"] < stake:
        return None
    escrow = data.setdefault("_chain_escrow", {})
    if not isinstance(escrow, dict):
        raise ValueError("WordChain escrow data is corrupt")
    entry = escrow.setdefault(game_id, {"players": {}, "pot": 0})
    user_id = str(user.id)
    if user_id in entry["players"]:
        raise ValueError("Player is already recorded in this game's escrow")
    profile["balance"] -= stake
    entry["players"][user_id] = {"stake": stake, "name": profile["name"]}
    entry["pot"] = bits_config._safe_int(entry.get("pot", 0)) + stake
    bits_io._save_bits(data)
    return profile


def _remember_chain_settlement(data: dict, game_id: str, status: str) -> None:
    settlements = data.setdefault("_chain_settled", {})
    if not isinstance(settlements, dict):
        settlements = {}
        data["_chain_settled"] = settlements
    settlements[game_id] = status
    while len(settlements) > bits_config.CHAIN_SETTLEMENT_HISTORY:
        settlements.pop(next(iter(settlements)))


async def _forfeit_chain_player(game_id: str, user_id: int) -> int:
    """Mark a player's escrowed entry fee as forfeited without reducing the pot."""
    async with bits_config.bits_lock:
        data = bits_io._load_bits()
        escrow = data.get("_chain_escrow", {})
        entry = escrow.get(game_id) if isinstance(escrow, dict) else None
        players = entry.get("players", {}) if isinstance(entry, dict) else {}
        payment = players.get(str(user_id)) if isinstance(players, dict) else None
        if not isinstance(payment, dict):
            return 0
        payment["forfeited"] = True
        bits_io._save_bits(data)
        return bits_config._safe_int(payment.get("stake", 0))


async def _refund_chain_escrows() -> int:
    refunded_players = 0
    async with bits_config.bits_lock:
        data = bits_io._load_bits()
        escrow = data.get("_chain_escrow", {})
        if not isinstance(escrow, dict):
            escrow = {}
        settlements = data.get("_chain_settled", {})
        if not isinstance(settlements, dict):
            settlements = {}
        had_entries = bool(escrow)
        for game_id, entry in list(escrow.items()):
            if settlements.get(game_id) not in {"paid", "refunded"}:
                players = entry.get("players", {}) if isinstance(entry, dict) else {}
                if isinstance(players, dict):
                    for raw_id, payment in players.items():
                        try:
                            user_id = int(raw_id)
                            stake = bits_config._safe_int(payment.get("stake", 0))
                        except (TypeError, ValueError, AttributeError):
                            continue
                        if stake <= 0 or payment.get("forfeited"):
                            continue
                        name = str(payment.get("name", "Player"))
                        user = SimpleNamespace(
                            id=user_id,
                            full_name=name,
                            first_name=name,
                            is_bot=False,
                            is_deleted=False,
                        )
                        profile = bits_io._bits_profile(data, user)
                        profile["balance"] += stake
                        refunded_players += 1
                _remember_chain_settlement(data, game_id, "refunded")
            escrow.pop(game_id, None)
        data["_chain_escrow"] = escrow
        data["_chain_settled"] = settlements
        if had_entries:
            bits_io._save_bits(data)
    boot_config.active_chains.clear()
    try:
        _save_chain_state()
    except Exception:
        logging.exception("Could not clear persisted WordChain games after refunds")
    return refunded_players


def _chain_games_open_at_stop() -> list[tuple[int, str]]:
    """(chat_id, game_id) for every WordChain game that was open when the bot last stopped.

    Read from the saved chain state, before the startup refund clears it.
    """
    saved = store.get("word_atlas_state") or {}
    found: list[tuple[int, str]] = []
    if isinstance(saved, dict):
        for chat_id, game in saved.items():
            if isinstance(game, dict) and game.get("game_id"):
                try:
                    found.append((int(chat_id), str(game["game_id"])))
                except (TypeError, ValueError):
                    continue
    return found


async def _announce_chain_recovery(bot, open_games: list[tuple[int, str]]) -> None:
    """Tell each chat whose WordChain was cancelled by a restart, so the refund is not a silent surprise."""
    for chat_id, _game_id in open_games:
        try:
            await bot.send_message(
                chat_id,
                "🔗 <b>WordChain cancelled</b>\nMikasa restarted, so the game was closed and every entry fee was refunded.",
                parse_mode="HTML",
            )
        except Exception:
            logging.warning("Could not announce the WordChain refund in %s", chat_id, exc_info=True)
