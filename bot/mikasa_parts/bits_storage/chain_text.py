"""WordChain: text and refunds.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

from types import SimpleNamespace
import html
import logging
import time

from .. import boot_config
from ..lazy import LazyModule
from . import bits_config
from . import bits_io
from . import chain_state

members_settings_admin = LazyModule("bot.mikasa_parts", "members_settings_admin")


def _chain_turn_seconds(game: dict) -> int:
    # 40s for rounds 1-5, 30s for rounds 6-10, 15s from round 11 on (floor 15s).
    round_no = max(1, bits_config._safe_int(game.get("round", 1)))
    block = (round_no - 1) // bits_config.CHAIN_TIME_DROP_EVERY_ROUNDS
    schedule = bits_config.CHAIN_TURN_SCHEDULE
    return max(bits_config.CHAIN_FLOOR_TURN_SECONDS, schedule[min(block, len(schedule) - 1)])


def _chain_max_difficulty_level(game: dict) -> int:
    return max(
        0,
        (bits_config.CHAIN_MAX_WORD_LENGTH - game.get("base_length", bits_config.CHAIN_START_LENGTH))
        // bits_config.CHAIN_WORD_LENGTH_STEP,
    )


def _chain_player(user) -> dict:
    return {
        "id": int(user.id),
        "name": user.full_name or user.first_name or "Player",
        "username": getattr(user, "username", None),
        "active": True,
        "words": 0,
    }


def _chain_lobby_text(game: dict) -> str:
    players = game["players"]
    mode = {"hard": "hard", "normal": "normal", "chaos": "normal", "easy": "classic"}.get(game.get("mode"), "classic")
    stake = bits_config._safe_int(game.get("stake", 0))
    fee_label = "Bit" if stake == 1 else "Bits"
    remaining = max(0, int(game.get("lobby_deadline", time.time()) - time.time() + 0.999))
    return (
        f"<blockquote>🧠 WORDCHAIN · {bits_config._small_caps(mode)}\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"⚔️ A {html.escape(mode)} word battle is about to begin!\n\n"
        f"👥 Players: {len(players)}/{bits_config.CHAIN_MAX_PLAYERS}\n"
        f"💰 Entry Fee: {stake} {fee_label}\n"
        f"🏆 Prize Pool: {bits_config._safe_int(game.get('pot', 0))} Bits\n"
        f"⏳ Starting In: {remaining} seconds\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        '➤ Send "/join" to enter the game.\n'
        '⚡ Use "/forcestart" to start early.\n\n'
        f"Minimum 2 players · Maximum {bits_config.CHAIN_MAX_PLAYERS}</blockquote>"
    )


def _chain_game_text(game: dict) -> str:
    order = game.get("order", [])
    current_id = game["current_player"]
    current = game["players"][current_id]
    remaining = max(0, int(game["deadline"] - time.time() + 0.999))
    current_index = order.index(current_id) if current_id in order else -1
    next_id = order[(current_index + 1) % len(order)] if len(order) > 1 else None
    next_text = (
        members_settings_admin.mentions_members.make_mention(next_id, game["players"][next_id]["name"])
        if next_id is not None
        else "—"
    )
    required_letter = html.escape(game["current_word"][-1].upper())
    starting_count = bits_config._safe_int(game.get("initial_player_count", len(order)))
    accepted_count = max(0, len(game.get("used_words", [])) - 1)
    return (
        f"<blockquote><b>Turn: {members_settings_admin.mentions_members.make_mention(current_id, current['name'])} "
        f"(Next: {next_text})</b>\n\n"
        f"Your word must start with <b>{required_letter}</b> and include at "
        f"least <b>{bits_config._safe_int(game.get('required_length', bits_config.CHAIN_START_LENGTH))}</b> "
        f"letters. You have <b>{remaining}s</b> to answer.\n\n"
        f"Players remaining: <b>{len(order)}/{starting_count}</b>\n"
        f"Total words: <b>{accepted_count}</b></blockquote>"
    )


async def _send_chain_event(chat_id: int, text: str) -> None:
    try:
        await boot_config.bot.send_message(chat_id, text, parse_mode="HTML")
    except Exception:
        logging.exception("Could not send WordChain event in chat %s", chat_id)


async def _send_chain_turn_prompt(chat_id: int, game_id: str) -> None:
    async with bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or game.get("game_id") != game_id or game.get("status") != "playing":
            return
        text = _chain_game_text(game)
    await _send_chain_event(chat_id, text)


async def _announce_chain_start(chat_id: int, game_id: str) -> None:
    async with bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or game.get("game_id") != game_id or game.get("status") != "playing":
            return
        order = list(game["order"])
        first_word = html.escape(game["current_word"].title())
        turn_order = " ".join(
            members_settings_admin.mentions_members.make_mention(user_id, game["players"][user_id]["name"])
            for user_id in order
        )
        turn_prompt = _chain_game_text(game)
    # Keep the opening announcement visually grouped in Telegram.
    await _send_chain_event(
        chat_id,
        "<blockquote><b>WordChain is starting!</b>\n"
        f"The first word is <b>{first_word}</b>.\n"
        f"Turn order: {turn_order}</blockquote>",
    )
    await _send_chain_event(chat_id, turn_prompt)


async def _refund_chain_game(game_id: str) -> int:
    refunded = 0
    async with bits_config.bits_lock:
        data = bits_io._load_bits()
        escrow = data.get("_chain_escrow", {})
        settlements = data.get("_chain_settled", {})
        entry = escrow.get(game_id) if isinstance(escrow, dict) else None
        if (
            isinstance(entry, dict)
            and isinstance(settlements, dict)
            and settlements.get(game_id) not in {"paid", "refunded"}
        ):
            players = entry.get("players", {})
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
                        username=None,
                        is_bot=False,
                        is_deleted=False,
                    )
                    profile = bits_io._bits_profile(data, user)
                    profile["balance"] += stake
                    refunded += 1
            chain_state._remember_chain_settlement(data, game_id, "refunded")
            escrow.pop(game_id, None)
            data["_chain_escrow"] = escrow
            bits_io._save_bits(data)
    return refunded


async def _refund_chain_player(game_id: str, user_id: int) -> int:
    async with bits_config.bits_lock:
        data = bits_io._load_bits()
        escrow = data.get("_chain_escrow", {})
        if not isinstance(escrow, dict):
            return 0
        entry = escrow.get(game_id)
        if not isinstance(entry, dict):
            return 0
        players = entry.get("players", {})
        payment = players.pop(str(user_id), None) if isinstance(players, dict) else None
        if not isinstance(payment, dict):
            return 0
        stake = bits_config._safe_int(payment.get("stake", 0))
        if stake <= 0:
            return 0
        name = str(payment.get("name", "Player"))
        user = SimpleNamespace(
            id=user_id,
            full_name=name,
            first_name=name,
            username=None,
            is_bot=False,
            is_deleted=False,
        )
        profile = bits_io._bits_profile(data, user)
        profile["balance"] += stake
        entry["pot"] = max(0, bits_config._safe_int(entry.get("pot", 0)) - stake)
        bits_io._save_bits(data)
        return stake
