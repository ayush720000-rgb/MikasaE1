"""WordChain: turns, timers and lobby.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

from types import SimpleNamespace
from typing import Any
import asyncio
import html
import logging
import random
import time

from .. import boot_config
from ..lazy import LazyModule
from . import bits_config
from . import bits_io
from . import chain_state
from . import chain_text

members_settings_admin = LazyModule("bot.mikasa_parts", "members_settings_admin")


def _schedule_chain_turn_timer_locked(chat_id: int, game: dict) -> None:
    game["_turn_task"] = boot_config._spawn(_chain_turn_timer(chat_id, game["game_id"], game["version"]))


def _activate_chain_game_locked(chat_id: int, game: dict) -> None:
    lobby_task = game.get("_lobby_task")
    if lobby_task and lobby_task is not asyncio.current_task():
        lobby_task.cancel()
    game["status"] = "playing"
    game["order"] = list(game["players"])
    random.shuffle(game["order"])
    game["initial_player_count"] = len(game["order"])
    game["started_at"] = time.time()
    game["round"] = 1
    game["valid_turns"] = 0
    game["consecutive_valid_answers"] = 0
    game["difficulty_level"] = 0
    game["required_length"] = game.get("base_length", bits_config.CHAIN_START_LENGTH)
    eligible = [
        word
        for word in bits_config.ENGLISH_WORDS
        if len(word) >= game["required_length"] and len(word) <= game["required_length"] + 4
    ]
    game["current_word"] = random.choice(eligible).upper() if eligible else bits_config.CHAIN_START_WORD
    game["used_words"] = [game["current_word"].casefold()]
    game["longest_word"] = None
    game["longest_word_user_id"] = None
    game["processed_message_ids"] = []
    game["eliminated"] = []
    game["current_player"] = game["order"][0]
    game["deadline"] = time.time() + chain_text._chain_turn_seconds(game)
    game["version"] += 1
    game["last_event"] = "The game is on. Good luck!"
    _schedule_chain_turn_timer_locked(chat_id, game)
    chain_state._save_chain_state()


def _advance_chain_turn_locked(
    chat_id: int,
    game: dict,
    accepted_word: str | None,
    elimination_reason: str | None = None,
) -> int | None:
    current_id = game["current_player"]
    order = game["order"]
    try:
        current_index = order.index(current_id)
    except ValueError:
        return None

    old_task = game.get("_turn_task")
    if old_task and old_task is not asyncio.current_task():
        old_task.cancel()

    if accepted_word is not None:
        normalized = accepted_word.casefold()
        game["used_words"].append(normalized)
        game["current_word"] = accepted_word.upper()
        game["valid_turns"] = game.get("valid_turns", 0) + 1
        game["consecutive_valid_answers"] = game.get("consecutive_valid_answers", 0) + 1
        game["players"][current_id]["words"] += 1
        if not game.get("longest_word") or len(normalized) > len(str(game["longest_word"])):
            game["longest_word"] = accepted_word
            game["longest_word_user_id"] = current_id
        game["last_event"] = (
            f"✅ {members_settings_admin.mentions_members.make_mention(current_id, game['players'][current_id]['name'])} "
            f"played <code>{html.escape(accepted_word.upper())}</code>."
        )
        if game["consecutive_valid_answers"] >= bits_config.CHAIN_VALID_ANSWERS_PER_LEVEL:
            game["consecutive_valid_answers"] = 0
            previous_level = game.get("difficulty_level", 0)
            game["difficulty_level"] = min(
                previous_level + 1,
                chain_text._chain_max_difficulty_level(game),
            )
            base_length = game.get("base_length", bits_config.CHAIN_START_LENGTH)
            game["required_length"] = min(
                bits_config.CHAIN_MAX_WORD_LENGTH,
                base_length + game["difficulty_level"] * bits_config.CHAIN_WORD_LENGTH_STEP,
            )
            if game["difficulty_level"] > previous_level:
                game["last_event"] += f" Difficulty increased to level {game['difficulty_level'] + 1}."
            else:
                game["last_event"] += " Maximum difficulty reached."
        next_index = (current_index + 1) % len(order)
    else:
        game["consecutive_valid_answers"] = 0
        player = game["players"][current_id]
        player["active"] = False
        game["eliminated"].append(
            {
                "id": current_id,
                "name": player["name"],
                "reason": elimination_reason or "invalid word",
            }
        )
        del order[current_index]
        reason_text = html.escape(elimination_reason or "invalid word")
        game["last_event"] = (
            f"❌ {members_settings_admin.mentions_members.make_mention(current_id, player['name'])} was eliminated: "
            f"{reason_text}."
        )
        next_index = current_index % len(order) if order else 0

    game["round"] += 1
    game["version"] += 1

    if len(order) <= 1:
        game["status"] = "settling"
        game["deadline"] = 0
        game["_turn_task"] = None
        winner_id = order[0] if order else None
        chain_state._save_chain_state()
        return winner_id

    game["current_player"] = order[next_index]
    game["deadline"] = time.time() + chain_text._chain_turn_seconds(game)
    _schedule_chain_turn_timer_locked(chat_id, game)
    chain_state._save_chain_state()
    return None


async def _chain_turn_timer(chat_id: int, game_id: str, version: int) -> None:
    while True:
        async with bits_config.chain_lock:
            game = boot_config.active_chains.get(chat_id)
            if (
                not game
                or game.get("game_id") != game_id
                or game.get("status") != "playing"
                or game.get("version") != version
            ):
                return
            delay = max(0, game["deadline"] - time.time())
        await asyncio.sleep(min(5, max(0.25, delay)))

        winner_id = None
        timed_out_user = None
        timed_out_name = "Player"
        turn_prompt = None
        async with bits_config.chain_lock:
            game = boot_config.active_chains.get(chat_id)
            if (
                not game
                or game.get("game_id") != game_id
                or game.get("status") != "playing"
                or game.get("version") != version
            ):
                return
            if time.time() >= game["deadline"]:
                timed_out_user = game["current_player"]
                timed_out_name = game["players"].get(timed_out_user, {}).get("name", "Player")
                winner_id = _advance_chain_turn_locked(chat_id, game, None, "ran out of time")
                should_finish = game["status"] == "settling"
                if game.get("status") == "playing":
                    turn_prompt = chain_text._chain_game_text(game)
            else:
                should_finish = False

        if timed_out_user is not None:
            await chain_text._send_chain_event(
                chat_id,
                f"{members_settings_admin.mentions_members.make_mention(timed_out_user, timed_out_name)} ran out of time! "
                "They have been eliminated.",
            )
            if should_finish and winner_id is not None:
                await _settle_chain_game(chat_id, game_id, winner_id)
            elif turn_prompt:
                await chain_text._send_chain_event(chat_id, turn_prompt)
            return


async def _chain_lobby_timer(chat_id: int, game_id: str) -> None:
    while True:
        countdown = None
        should_start = False
        expired = False
        async with bits_config.chain_lock:
            game = boot_config.active_chains.get(chat_id)
            if not game or game.get("game_id") != game_id or game.get("status") != "lobby":
                return
            remaining = game["lobby_deadline"] - time.time()
            if remaining <= 0:
                if len(game["players"]) >= 2:
                    _activate_chain_game_locked(chat_id, game)
                    should_start = True
                else:
                    game["status"] = "refunding"
                    expired = True
                    chain_state._save_chain_state()
                delay = 0
            else:
                sent_countdowns = set(game.get("lobby_countdowns_sent", []))
                for threshold in (30, 15):
                    if remaining <= threshold and threshold not in sent_countdowns:
                        sent_countdowns.add(threshold)
                        game["lobby_countdowns_sent"] = sorted(sent_countdowns)
                        countdown = threshold
                        chain_state._save_chain_state()
                        break
                if countdown is not None:
                    delay = 0
                elif remaining > 30:
                    delay = remaining - 30
                elif remaining > 15:
                    delay = remaining - 15
                else:
                    delay = remaining

        if countdown is not None:
            await chain_text._send_chain_event(chat_id, f"{countdown}s left to /join.")
            continue
        if should_start:
            await chain_text._announce_chain_start(chat_id, game_id)
            return
        if expired:
            await chain_text._refund_chain_game(game_id)
            async with bits_config.chain_lock:
                game = boot_config.active_chains.get(chat_id)
                if game and game.get("game_id") == game_id:
                    boot_config.active_chains.pop(chat_id, None)
                    chain_state._save_chain_state()
            await chain_text._send_chain_event(
                chat_id,
                "<b>WordChain lobby closed.</b>\nNot enough players joined; all entry fees were refunded.",
            )
            return
        await asyncio.sleep(max(0.1, delay))


async def _settle_chain_game(
    chat_id: int,
    game_id: str,
    winner_id: int,
) -> None:
    async with bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or game.get("game_id") != game_id or game.get("status") != "settling":
            return
        winner = game["players"].get(winner_id)
        if winner is None:
            return
        winner_name = winner.get("name", "Player")
        initial_count = max(1, bits_config._safe_int(game.get("initial_player_count", len(game.get("players", {})))))
        total_words = max(0, len(game.get("used_words", [])) - 1)
        longest_word = game.get("longest_word")
        longest_user_id = game.get("longest_word_user_id")
        longest_player = game.get("players", {}).get(longest_user_id, {})
        if longest_word and longest_user_id is not None:
            longest_text = (
                f"<code>{html.escape(str(longest_word))}</code> from "
                f"{members_settings_admin.mentions_members.make_mention(longest_user_id, longest_player.get('name', 'Player'))}"
            )
        else:
            longest_text = "—"
        elapsed = max(0, int(time.time() - _safe_float(game.get("started_at", time.time()))))
        duration = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
        turn_task = game.get("_turn_task")
        if turn_task and turn_task is not asyncio.current_task():
            turn_task.cancel()

        payout = 0
        async with bits_config.bits_lock:
            data = bits_io._load_bits()
            escrow = data.get("_chain_escrow", {})
            settlements = data.get("_chain_settled", {})
            entry = escrow.get(game_id) if isinstance(escrow, dict) else None
            settlement = settlements.get(game_id) if isinstance(settlements, dict) else None
            if settlement == "paid":
                logging.warning("WordChain game %s was already settled", game_id)
            elif settlement == "refunded":
                logging.error("WordChain game %s was refunded before payout", game_id)
            elif isinstance(entry, dict):
                payout = bits_config._safe_int(entry.get("pot", 0))
                user = SimpleNamespace(
                    id=winner_id,
                    full_name=winner_name,
                    first_name=winner_name,
                    username=winner.get("username"),
                    is_bot=False,
                    is_deleted=False,
                )
                profile = bits_io._bits_profile(data, user)
                if payout > 0:
                    profile["balance"] += payout
                    profile["chain_wins"] = bits_config._safe_int(profile.get("chain_wins", 0)) + 1
                    profile["chain_winnings"] = bits_config._safe_int(profile.get("chain_winnings", 0)) + payout
                    bits_io._award_xp(profile, 25 + bits_io._xp_for_value(payout))
                chain_state._remember_chain_settlement(data, game_id, "paid")
                escrow.pop(game_id, None)
                data["_chain_escrow"] = escrow
                bits_io._save_bits(data)
            boot_config.active_chains.pop(chat_id, None)
            chain_state._save_chain_state()

    if payout <= 0:
        async with bits_config.bits_lock:
            data = bits_io._load_bits()
            profile = data.get(str(winner_id), {})
            if isinstance(profile, dict):
                profile["chain_wins"] = bits_config._safe_int(profile.get("chain_wins", 0)) + 1
                bits_io._award_xp(profile, 25)
                bits_io._save_bits(data)
    result = (
        f"<b>{members_settings_admin.mentions_members.make_mention(winner_id, winner_name)} won the game out of "
        f"{initial_count} players!</b>\n\n"
        f"Total words: <b>{total_words}</b>\n"
        f"Longest word: {longest_text}\n"
        f"Game length: <b>{duration}</b>"
    )
    await chain_text._send_chain_event(chat_id, result)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return default
