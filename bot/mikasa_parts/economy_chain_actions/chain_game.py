"""WordChain game: lobby, joining, turns and messages.

Part of bot/mikasa_parts/economy_chain_actions/ (one of several parts)."""

import asyncio
import html
import logging
import secrets
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin


def _new_chain_game(chat_id: int, user, stake: int, hard_mode: bool, mode: str = "easy") -> dict:
    game_id = secrets.token_hex(6)
    return {
        "game_id": game_id,
        "chat_id": chat_id,
        "host_id": int(user.id),
        "stake": stake,
        "pot": 0,
        "hard_mode": hard_mode,
        "mode": mode,
        "base_length": bits_storage.bits_config.CHAIN_HARD_START_LENGTH
        if mode == "hard"
        else bits_storage.bits_config.CHAIN_START_LENGTH,
        "valid_turns": 0,
        "extended_user_ids": [],
        "status": "lobby",
        "players": {},
        "lobby_deadline": time.time() + bits_storage.bits_config.CHAIN_LOBBY_SECONDS,
        "lobby_countdowns_sent": [],
        "message_id": None,
        "version": 0,
    }


@boot_config.dp.message(Command("chain", ignore_mention=False))
@boot_config.dp.message(Command("chainhard", ignore_mention=False))
async def cmd_chain(message: Message):
    raw = (message.text or "").split()
    mode = "hard" if raw[0].split("@", 1)[0].lower() == "/chainhard" else "easy"
    if len(raw) < 2:
        return await message.reply("Set an entry fee: /chain <bits> or /chainhard <bits>.")
    try:
        stake = int(raw[1])
    except ValueError:
        return await message.reply("Usage: /chain <bits> or /chainhard <bits>.")
    await cmd_chain_start(message, mode, stake)


async def cmd_chain_start(message: Message, mode: str, stake: int = 0):
    user = message.from_user
    if user is None:
        return
    if message.chat.type not in {"group", "supergroup"}:
        return await message.reply("WordChain is a group game. Use /start easy in a group.")
    mode = "normal" if mode == "chaos" else mode
    if mode not in {"easy", "normal", "hard"}:
        return await message.reply(
            "Choose /start <bits>, /start easy <bits>, /start normal <bits>, or /start hard <bits>."
        )
    if stake <= 0:
        return await message.reply("The entry fee must be at least 1 $Bits.")
    chat_id = message.chat.id
    if await boot_config._gate_reply(message, "Word Chain", True):
        return
    async with bits_storage.bits_config.chain_lock:
        if chat_id in boot_config.active_chains:
            return await message.reply("A WordChain game is already open here.")
        game = _new_chain_game(chat_id, user, stake, mode == "hard", mode=mode)
        boot_config.active_chains[chat_id] = game
        try:
            bits_storage.chain_state._save_chain_state()
        except Exception as e:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            boot_config.active_chains.pop(chat_id, None)
            return await message.reply(
                members_settings_admin.admin_rights._oops_note(e, "wordchain save"), parse_mode="HTML"
            )
    try:
        sent = await message.reply(bits_storage.chain_text._chain_lobby_text(game), parse_mode="HTML")
    except Exception:
        async with bits_storage.bits_config.chain_lock:
            if boot_config.active_chains.get(chat_id, {}).get("game_id") == game["game_id"]:
                boot_config.active_chains.pop(chat_id, None)
                bits_storage.chain_state._save_chain_state()
        await bits_storage.chain_text._refund_chain_game(game["game_id"])
        logging.exception("Could not post WordChain lobby")
        return
    async with bits_storage.bits_config.chain_lock:
        current = boot_config.active_chains.get(chat_id)
        if current and current.get("game_id") == game["game_id"]:
            current["message_id"] = sent.message_id
            current["_lobby_task"] = boot_config._spawn(
                bits_storage.chain_turns._chain_lobby_timer(chat_id, game["game_id"])
            )
            bits_storage.chain_state._save_chain_state()


async def _join_chain_lobby(chat_id: int, game_id: str, user) -> tuple[bool, str]:
    error = ""
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or game.get("game_id") != game_id or game.get("status") != "lobby":
            return False, "That lobby has closed."
        if user.id in game["players"]:
            return False, "You have already joined this game."
        if len(game["players"]) >= bits_storage.bits_config.CHAIN_MAX_PLAYERS:
            return False, "This lobby is full."
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            charged = bits_storage.chain_state._record_chain_stake(
                data, game_id, user, bits_storage.bits_config._safe_int(game.get("stake", 0))
            )
        if charged is None:
            return False, f"You need {game.get('stake', 0)} $Bits to join this game."
        game["players"][int(user.id)] = bits_storage.chain_text._chain_player(user)
        game["pot"] = bits_storage.bits_config._safe_int(game.get("pot", 0)) + bits_storage.bits_config._safe_int(
            game.get("stake", 0)
        )
        try:
            bits_storage.chain_state._save_chain_state()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            game["players"].pop(int(user.id), None)
            game["pot"] -= bits_storage.bits_config._safe_int(game.get("stake", 0))
            error = "Could not save your entry; refunding your stake."
    if error:
        await bits_storage.chain_text._refund_chain_player(game_id, user.id)
        return False, error
    return True, "Joined."


async def _start_chain_lobby(chat_id: int, user_id: int, game_id: str | None = None) -> tuple[bool, str]:
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or (game_id and game.get("game_id") != game_id):
            return False, "There is no open game lobby here."
        if game.get("status") != "lobby":
            return False, "This WordChain game has already started."
        if user_id != game["host_id"]:
            try:
                member = await boot_config.bot.get_chat_member(chat_id, user_id)
                if getattr(member, "status", None) not in {"administrator", "creator"}:
                    return False, "Only the host or a group admin can force-start."
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                return False, "Only the host or a group admin can force-start."
        if len(game["players"]) < 2:
            return False, "At least two players must join before the game can start."
        bits_storage.chain_turns._activate_chain_game_locked(chat_id, game)
    return True, "Game started."


@boot_config.dp.callback_query(F.data.startswith("atlas:"))
async def cb_atlas_action(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    await call.answer("Use /join or /forcestart in the group.", show_alert=True)


@boot_config.dp.message(Command("join", ignore_mention=False))
async def cmd_chain_join(message: Message):
    user = message.from_user
    if user is None:
        return
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(message.chat.id)
        game_id = game.get("game_id") if game and game.get("status") == "lobby" else None
    if not game_id:
        return await message.reply("There is no open game lobby here.")
    joined, note = await _join_chain_lobby(message.chat.id, game_id, user)
    if joined:
        async with bits_storage.bits_config.chain_lock:
            game = boot_config.active_chains.get(message.chat.id)
            player_count = len(game["players"]) if game and game.get("game_id") == game_id else 0
        await message.reply(
            f"{members_settings_admin.mentions_members.make_mention(user.id, user.full_name)} joined. "
            f"There {'is' if player_count == 1 else 'are'} now {player_count} "
            f"player{'s' if player_count != 1 else ''}.",
            parse_mode="HTML",
        )
    else:
        await message.reply(note)


@boot_config.dp.message(Command("extend", ignore_mention=False))
async def cmd_chain_extend(message: Message):
    user = message.from_user
    if user is None:
        return
    chat_id = message.chat.id
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or game.get("status") != "lobby":
            return await message.reply("There is no open game lobby to extend.")
        if user.id not in game["players"] and user.id != game["host_id"]:
            return await message.reply("Only players in the lobby can extend it.")
        extended = game.setdefault("extended_user_ids", [])
        if user.id in extended:
            return await message.reply("You can extend the lobby only once.")
        extended.append(user.id)
        game["lobby_deadline"] = max(time.time(), game["lobby_deadline"]) + 30
        game["lobby_countdowns_sent"] = []
        task = game.get("_lobby_task")
        if task and task is not asyncio.current_task():
            task.cancel()
        game["_lobby_task"] = boot_config._spawn(bits_storage.chain_turns._chain_lobby_timer(chat_id, game["game_id"]))
        bits_storage.chain_state._save_chain_state()
    await message.reply("Lobby extended by 30 seconds.")


@boot_config.dp.message(Command("forcestart", ignore_mention=False))
async def cmd_chain_forcestart(message: Message):
    if message.from_user is None:
        return
    started, note = await _start_chain_lobby(message.chat.id, message.from_user.id)
    await message.reply(note)
    if started:
        game = boot_config.active_chains.get(message.chat.id)
        if game:
            await bits_storage.chain_text._announce_chain_start(message.chat.id, game["game_id"])


def _chain_word_error(game: dict, raw_word: str) -> str | None:
    submitted = raw_word.strip()
    word = submitted.casefold()
    if not word or not word.isascii() or not word.isalpha():
        return "Send one English word using letters A–Z."
    display_word = html.escape(submitted)
    if len(word) < game["required_length"]:
        return f"<code>{display_word}</code> is too short. Use at least {game['required_length']} letters."
    if not word.startswith(game["current_word"][-1].casefold()):
        return (
            f"<code>{display_word}</code> does not start with <b>{html.escape(game['current_word'][-1].upper())}</b>."
        )
    if word in game["used_words"]:
        return f"<code>{display_word}</code> has already been used."
    if word not in bits_storage.bits_config.ENGLISH_WORDS:
        return f"<code>{display_word}</code> is not in my list of words."
    return None


async def _submit_chain_word(
    message: Message,
    raw_word: str,
    expected_game_id: str | None = None,
) -> bool:
    user = message.from_user
    if user is None or getattr(user, "is_bot", False):
        return False
    chat_id = message.chat.id
    error = None
    game_id = None
    winner_id = None
    timed_out = False
    accepted_word = None
    timed_out_name = "Player"
    turn_prompt = None

    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if (
            not game
            or game.get("status") != "playing"
            or (expected_game_id and game.get("game_id") != expected_game_id)
        ):
            return False
        if user.id not in game.get("order", []) or user.id != game.get("current_player"):
            return False

        game_id = game["game_id"]
        message_id = bits_storage.bits_config._safe_int(getattr(message, "message_id", 0))
        processed_ids = game.setdefault("processed_message_ids", [])
        if message_id and message_id in processed_ids:
            return True
        if message_id:
            processed_ids.append(message_id)
            if len(processed_ids) > 512:
                del processed_ids[:-512]
            bits_storage.chain_state._save_chain_state()

        if time.time() >= game["deadline"]:
            timed_out = True
            timed_out_user = game["current_player"]
            timed_out_name = game["players"].get(timed_out_user, {}).get("name", "Player")
            winner_id = bits_storage.chain_turns._advance_chain_turn_locked(chat_id, game, None, "ran out of time")
            if game.get("status") == "playing":
                turn_prompt = bits_storage.chain_text._chain_game_text(game)
        else:
            error = _chain_word_error(game, raw_word)
            if error:
                game["consecutive_valid_answers"] = 0
                bits_storage.chain_state._save_chain_state()
            else:
                accepted_word = raw_word.strip()
                winner_id = bits_storage.chain_turns._advance_chain_turn_locked(chat_id, game, accepted_word)
                if winner_id is None:
                    turn_prompt = bits_storage.chain_text._chain_game_text(game)

    if timed_out:
        await bits_storage.chain_text._send_chain_event(
            chat_id,
            f"{members_settings_admin.mentions_members.make_mention(user.id, timed_out_name)} ran out of time! "
            "They have been eliminated.",
        )
        if winner_id is not None and game_id:
            await bits_storage.chain_turns._settle_chain_game(chat_id, game_id, winner_id)
        elif turn_prompt:
            await bits_storage.chain_text._send_chain_event(chat_id, turn_prompt)
        return True

    if error:
        await message.reply(
            f"<blockquote>{error}</blockquote>",
            parse_mode="HTML",
        )
        return True

    if accepted_word:
        await bits_storage.bits_io._grant_game_points(user)
        await message.reply(
            f"<code>{html.escape(accepted_word)}</code> is accepted.",
            parse_mode="HTML",
        )
        if winner_id is not None and game_id:
            await bits_storage.chain_turns._settle_chain_game(chat_id, game_id, winner_id)
        elif turn_prompt:
            await bits_storage.chain_text._send_chain_event(chat_id, turn_prompt)
        return True
    return False


async def _handle_chain_message(message: Message) -> bool:
    text = (message.text or "").strip()
    if text.startswith("/") or len(text.split()) != 1:
        return False
    user = message.from_user
    if user is None or getattr(user, "is_bot", False):
        return False
    if not text.isascii() or not text.isalpha():
        return False
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(message.chat.id)
        if not game or game.get("status") != "playing" or user.id != game.get("current_player"):
            return False
        expected_game_id = game.get("game_id")
    return await _submit_chain_word(message, text, expected_game_id)


@boot_config.dp.message(Command("flee", "leave", ignore_mention=False))
async def cmd_chain_flee(message: Message):
    user = message.from_user
    if user is None:
        return
    chat_id = message.chat.id
    game_id = None
    close_empty_lobby = False
    note = None
    winner_id = None

    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game:
            note = "There is no WordChain game to flee."
        elif game["status"] == "lobby":
            game_id = game["game_id"]
            if user.id not in game["players"]:
                note = "You are not in this WordChain lobby."
            else:
                game["players"].pop(user.id, None)
                # The entry fee stays in escrow and remains part of the prize pool.
                await bits_storage.chain_state._forfeit_chain_player(game_id, user.id)
                if user.id == game["host_id"] and game["players"]:
                    game["host_id"] = next(iter(game["players"]))
                if not game["players"]:
                    game["status"] = "refunding"
                    task = game.get("_lobby_task")
                    if task and task is not asyncio.current_task():
                        task.cancel()
                    close_empty_lobby = True
                bits_storage.chain_state._save_chain_state()
                note = "You fled the lobby. Your entry fee is forfeited and will not be refunded."
        elif game["status"] == "playing":
            if user.id not in game["order"]:
                note = "You are not an active player in this WordChain game."
            else:
                game_id = game["game_id"]
                await bits_storage.chain_state._forfeit_chain_player(game_id, user.id)
                player = game["players"][user.id]
                if user.id == game["current_player"]:
                    winner_id = bits_storage.chain_turns._advance_chain_turn_locked(
                        chat_id, game, None, "fled the game"
                    )
                else:
                    old_task = game.get("_turn_task")
                    if old_task and old_task is not asyncio.current_task():
                        old_task.cancel()
                    game["order"].remove(user.id)
                    player["active"] = False
                    game["eliminated"].append(
                        {
                            "id": user.id,
                            "name": player["name"],
                            "reason": "fled the game",
                        }
                    )
                    game["last_event"] = (
                        f"🏃 {members_settings_admin.mentions_members.make_mention(user.id, player['name'])} fled and was eliminated."
                    )
                    game["version"] += 1
                    if len(game["order"]) <= 1:
                        game["status"] = "settling"
                        game["deadline"] = 0
                        game["_turn_task"] = None
                        winner_id = game["order"][0] if game["order"] else None
                    else:
                        bits_storage.chain_turns._schedule_chain_turn_timer_locked(chat_id, game)
                    bits_storage.chain_state._save_chain_state()
                note = "You fled the game. Your stake stays in the pot."
        else:
            note = "This WordChain game is already closing."

    if close_empty_lobby and game_id:
        # No one remains to win; burn entry fees rather than refunding fleeing players.
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            escrow = data.get("_chain_escrow", {})
            if isinstance(escrow, dict):
                escrow.pop(game_id, None)
                data["_chain_escrow"] = escrow
            bits_storage.chain_state._remember_chain_settlement(data, game_id, "forfeited")
            bits_storage.bits_io._save_bits(data)
        async with bits_storage.bits_config.chain_lock:
            game = boot_config.active_chains.get(chat_id)
            if game and game.get("game_id") == game_id:
                boot_config.active_chains.pop(chat_id, None)
                bits_storage.chain_state._save_chain_state()
        await bits_storage.chain_text._send_chain_event(
            chat_id,
            "🛑 <b>WordChain lobby closed.</b>\nThe last player fled; forfeited entry fees were not refunded.",
        )
    if note:
        await message.reply(html.escape(note))
    if game_id and not close_empty_lobby:
        if winner_id is not None:
            await bits_storage.chain_turns._settle_chain_game(chat_id, game_id, winner_id)
        else:
            await bits_storage.chain_text._send_chain_turn_prompt(chat_id, game_id)
