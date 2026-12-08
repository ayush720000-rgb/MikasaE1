"""
💣 Bomb Game — hot-potato betting game with a winner-takes-all pot.

Flow:
  /bomb <bits>   opens a lobby and charges the entry fee
  /join [bits]   joins the open lobby (pays the same fee)
  lobby closes after 60s; the game needs 2+ players, otherwise fees are refunded
  a random player holds the bomb; the fuse is lit for a hidden random time
  /pass          the holder passes the bomb to a random other alive player
  fuse blows     the holder is eliminated and a new round starts
  last player alive wins the whole pot
  /stop          admins / owner cancel the game and every entry fee is refunded
  5 /pass presses in a row while NOT holding the bomb = kicked out (fee forfeited)

This module keeps its own state. Economy functions and the game gate are injected by
mikasa_bot through configure(), the same way emojiguess is wired up.
"""

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
import asyncio
import logging
import random

from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import Message

BOMB_LOBBY_SECONDS = 60
BOMB_FUSE_MIN = 8  # seconds before a lit fuse can blow
BOMB_FUSE_MAX = 20
BOMB_MIN_PLAYERS = 2
BOMB_MAX_PLAYERS = 20
BOMB_SPAM_WARN = 3  # warning after this many wrong /pass presses in a row
BOMB_SPAM_LIMIT = 5  # kicked out at this many wrong /pass presses in a row

# Injected by mikasa_bot.configure(); None until then.
_cfg: dict[str, Any] = {}
_state_key: str | None = None  # store namespace for open games

games: dict[int, "BombGame"] = {}

@dataclass
class BombGame:
    chat_id: int
    stake: int
    starter_id: int
    status: str = "lobby"  # lobby | running
    players: dict = field(default_factory=dict)  # uid -> {"name", "alive", "paid"}
    holder: int | None = None
    round_no: int = 0
    pot: int = 0
    streaks: dict = field(default_factory=dict)  # uid -> consecutive wrong /pass presses
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    lobby_task: asyncio.Task | None = None
    fuse_task: asyncio.Task | None = None

# ───────────── helpers ─────────────

def configure(
    *,
    bot,
    load_bits,
    save_bits,
    bits_lock,
    bits_profile,
    make_mention,
    small_caps,
    game_gate,
    is_admin,
    owner_id,
    state_key,
    state_get,
    state_set,
) -> None:
    global _state_key
    _cfg.update(
        bot=bot,
        load_bits=load_bits,
        save_bits=save_bits,
        bits_lock=bits_lock,
        bits_profile=bits_profile,
        make_mention=make_mention,
        small_caps=small_caps,
        game_gate=game_gate,
        is_admin=is_admin,
        owner_id=owner_id,
        state_get=state_get,
        state_set=state_set,
    )
    _state_key = state_key

def is_active(chat_id: int) -> bool:
    return chat_id in games

def _sc(text: str) -> str:
    return _cfg["small_caps"](text)

def _mention(uid: int, name: str) -> str:
    return _cfg["make_mention"](int(uid), name or "Player")

def _user_ns(uid: int, name: str):
    return SimpleNamespace(
        id=int(uid),
        full_name=name,
        first_name=name,
        username=None,
        is_bot=False,
        is_deleted=False,
    )

async def _charge(user, amount: int) -> bool:
    """Take `amount` bits from the user. False if they can't afford it."""
    async with _cfg["bits_lock"]:
        data = _cfg["load_bits"]()
        profile = _cfg["bits_profile"](data, user)
        balance = int(profile.get("balance", 0))
        if balance < amount:
            return False
        profile["balance"] = balance - amount
        _cfg["save_bits"](data)
        return True

async def _credit(uid: int, name: str, amount: int) -> None:
    if amount <= 0:
        return
    async with _cfg["bits_lock"]:
        data = _cfg["load_bits"]()
        profile = _cfg["bits_profile"](data, _user_ns(uid, name))
        profile["balance"] = int(profile.get("balance", 0)) + amount
        _cfg["save_bits"](data)

def _save_state() -> None:
    """Persist open games so a restart can refund entry fees."""
    if not _state_key:
        return
    payload = {
        str(chat_id): {
            "stake": g.stake,
            "players": {str(uid): {"name": p["name"], "paid": p["paid"]} for uid, p in g.players.items()},
        }
        for chat_id, g in games.items()
    }
    try:
        _cfg["state_set"](_state_key, payload)
    except Exception:
        logging.exception("Could not save Bomb game state")

async def recover(bot) -> None:
    """On startup, refund fees of games that were open when the bot last stopped."""
    if not _state_key:
        return
    payload = _cfg["state_get"](_state_key) or {}
    if not payload:
        return
    for chat_id, entry in payload.items():
        refunded = 0
        for uid, p in (entry.get("players") or {}).items():
            paid = int(p.get("paid", 0))
            await _credit(int(uid), p.get("name", "Player"), paid)
            refunded += paid
        try:
            await bot.send_message(
                int(chat_id),
                f"💣 <b>{_sc('bomb game cancelled')}</b>\n"
                f"Mikasa restarted, so every entry fee was refunded ({refunded} $Bits).",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            logging.warning("Could not announce Bomb refund", exc_info=True)
    _cfg["state_set"](_state_key, None)  # refunded: nothing left to recover

def _lobby_text(game: BombGame) -> str:
    names = [f"  ✦ {_mention(uid, p['name'])}" for uid, p in game.players.items()]
    return (
        f"💣 <b>{_sc('bomb game lobby')}</b>\n\n"
        f"✦ Entry fee: <b>{game.stake}</b> $Bits\n"
        f"✦ Pot: <b>{game.pot}</b> $Bits\n"
        f"✦ Players ({len(game.players)}):\n" + "\n".join(names) + "\n\n"
        f"➤ <code>/join</code> to enter • starts in {BOMB_LOBBY_SECONDS}s\n"
        f"➤ Needs {BOMB_MIN_PLAYERS}+ players, otherwise fees are refunded"
    )

async def _announce(game: BombGame, text: str) -> None:
    try:
        await _cfg["bot"].send_message(game.chat_id, text, parse_mode=ParseMode.HTML)
    except Exception:
        logging.warning("Bomb announce failed", exc_info=True)

def _alive(game: BombGame) -> list[int]:
    return [uid for uid, p in game.players.items() if p["alive"]]

def _forget(game: BombGame) -> None:
    games.pop(game.chat_id, None)
    for t in (game.lobby_task, game.fuse_task):
        if t and t is not asyncio.current_task():
            t.cancel()
    _save_state()

# ───────────── round flow ─────────────

def _schedule_fuse(game: BombGame) -> None:
    if game.fuse_task and game.fuse_task is not asyncio.current_task():
        game.fuse_task.cancel()
    game.fuse_task = asyncio.create_task(_fuse(game, game.round_no))

async def _fuse(game: BombGame, round_no: int) -> None:
    await asyncio.sleep(random.uniform(BOMB_FUSE_MIN, BOMB_FUSE_MAX))
    async with game.lock:
        if games.get(game.chat_id) is not game or game.round_no != round_no or game.status != "running":
            return
        await _explode(game)

async def _explode(game: BombGame) -> None:
    """Caller must hold game.lock."""
    victim = game.holder
    if victim is None:
        return
    name = game.players[victim]["name"]
    game.players[victim]["alive"] = False
    game.streaks.pop(victim, None)
    await _announce(
        game, f"💥 <b>BOOM!</b> The bomb blew up in {_mention(victim, name)}'s hands.\n➤ Out of the game 💀"
    )
    alive = _alive(game)
    if len(alive) <= 1:
        return await _finish(game)
    await _new_round(game)

async def _new_round(game: BombGame) -> None:
    alive = _alive(game)
    game.holder = random.choice(alive)
    game.round_no += 1
    await _announce(
        game,
        f"🔥 <b>New round!</b> The fuse is lit.\n"
        f"💣 The bomb is with {_mention(game.holder, game.players[game.holder]['name'])}\n"
        f"➤ Pass it with <code>/pass</code> and hope it doesn't blow up on you~",
    )
    _schedule_fuse(game)
    _save_state()

async def _finish(game: BombGame) -> None:
    """Caller must hold game.lock."""
    alive = _alive(game)
    winner = alive[0] if alive else None
    _forget(game)
    game.status = "finished"
    if winner is None:
        return await _announce(game, "💣 Nobody survived the bomb. The pot is lost.")
    name = game.players[winner]["name"]
    await _credit(winner, name, game.pot)
    await _announce(
        game,
        f"🏆 <b>{_sc('last one standing')}</b>\n✦ {_mention(winner, name)} wins the pot of <b>{game.pot}</b> $Bits 💰",
    )

# ───────────── lobby ─────────────

async def _lobby_timer(game: BombGame) -> None:
    await asyncio.sleep(BOMB_LOBBY_SECONDS)
    await _close_lobby(game)

async def _close_lobby(game: BombGame) -> None:
    async with game.lock:
        if games.get(game.chat_id) is not game or game.status != "lobby":
            return
        if len(game.players) < BOMB_MIN_PLAYERS:
            await _refund_all(game)
            _forget(game)
            return await _announce(game, "💣 <b>Lobby closed.</b> Not enough players, so every entry fee was refunded.")
        game.status = "running"
        game.holder = random.choice(list(game.players))
        game.round_no = 1
        await _announce(
            game,
            f"💣 <b>{_sc('the bomb is armed')}</b>\n"
            f"✦ {len(game.players)} players • pot {game.pot} $Bits\n"
            f"✦ The bomb is with {_mention(game.holder, game.players[game.holder]['name'])}",
        )
        _schedule_fuse(game)
        _save_state()

async def _refund_all(game: BombGame) -> None:
    for uid, p in game.players.items():
        await _credit(uid, p["name"], p["paid"])

# ───────────── commands ─────────────

def _parse_bits(message: Message) -> int | None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None

async def cmd_bomb(message: Message):
    user = message.from_user
    if user is None:
        return
    if message.chat.type not in {"group", "supergroup"}:
        return await message.reply("💣 The Bomb Game is a group game.")
    stake = _parse_bits(message)
    if stake is None or stake < 1:
        return await message.reply(
            "💣 Usage: <code>/bomb &lt;bits&gt;</code> (entry fee, at least 1 $Bits).",
            parse_mode=ParseMode.HTML,
        )
    chat_id = message.chat.id
    gate = _cfg["game_gate"](chat_id, "Bomb")
    if gate:
        return await message.reply(gate[0], parse_mode=ParseMode.HTML)
    if chat_id in games:
        return await message.reply(
            "💣 A Bomb game is already open here. Use <code>/join</code>.", parse_mode=ParseMode.HTML
        )
    if not await _charge(user, stake):
        return await message.reply(f"You need {stake} $Bits to open a Bomb game.")

    game = BombGame(chat_id=chat_id, stake=stake, starter_id=int(user.id))
    game.players[int(user.id)] = {"name": user.full_name, "alive": True, "paid": stake}
    game.pot = stake
    games[chat_id] = game
    _save_state()
    await message.reply(_lobby_text(game), parse_mode=ParseMode.HTML)
    game.lobby_task = asyncio.create_task(_lobby_timer(game))

async def cmd_forcestart(message: Message):
    """/forcestart: start the open Bomb lobby now. If no Bomb lobby is open, WordChain gets the command."""
    game = games.get(message.chat.id)
    if game is None or game.status != "lobby":
        raise SkipHandler
    if game.lobby_task and not game.lobby_task.done():
        game.lobby_task.cancel()
    await _close_lobby(game)

async def cmd_join(message: Message):
    """Joins a Bomb lobby if one is open here; otherwise lets the Word Chain /join handle it."""
    game = games.get(message.chat.id)
    if game is None or game.status != "lobby":
        raise SkipHandler
    user = message.from_user
    if user is None:
        return
    async with game.lock:
        if game.status != "lobby" or games.get(game.chat_id) is not game:
            return await message.reply("💣 That lobby has already started.")
        uid = int(user.id)
        if uid in game.players:
            return await message.reply("You have already joined this Bomb game.")
        if len(game.players) >= BOMB_MAX_PLAYERS:
            return await message.reply("💣 This lobby is full.")
        requested = _parse_bits(message)
        if requested is not None and requested != game.stake:
            return await message.reply(f"💣 This lobby's entry fee is {game.stake} $Bits.")
        if not await _charge(user, game.stake):
            return await message.reply(f"You need {game.stake} $Bits to join this game.")
        game.players[uid] = {"name": user.full_name, "alive": True, "paid": game.stake}
        game.pot += game.stake
        _save_state()
        count = len(game.players)
    await message.reply(
        f"💣 {_mention(uid, user.full_name)} joined! {count} player{'s' if count != 1 else ''} • pot {game.pot} $Bits",
        parse_mode=ParseMode.HTML,
    )

async def cmd_pass(message: Message):
    game = games.get(message.chat.id)
    user = message.from_user
    if game is None or game.status != "running" or user is None:
        return
    uid = int(user.id)
    async with game.lock:
        if games.get(game.chat_id) is not game or game.status != "running":
            return
        record = game.players.get(uid)
        if record is None or not record["alive"]:
            return  # not playing: ignore

        if game.holder == uid:
            others = [u for u in _alive(game) if u != uid]
            if not others:
                return
            target = random.choice(others)
            game.holder = target
            game.streaks.pop(uid, None)
            await message.reply(
                f"💣 {_mention(uid, record['name'])} passed the bomb to "
                f"{_mention(target, game.players[target]['name'])}!",
                parse_mode=ParseMode.HTML,
            )
            return

        streak = game.streaks.get(uid, 0) + 1
        game.streaks[uid] = streak
        if streak >= BOMB_SPAM_LIMIT:
            record["alive"] = False
            game.streaks.pop(uid, None)
            await _announce(
                game,
                f"🚫 {_mention(uid, record['name'])} was kicked out for spamming <code>/pass</code>.\n"
                f"➤ Their entry fee is forfeited 💸",
            )
            if len(_alive(game)) <= 1:
                return await _finish(game)
            return
        if streak >= BOMB_SPAM_WARN:
            return await message.reply(
                f"⚠️ You don't have the bomb! Spamming <code>/pass</code> "
                f"({streak}/{BOMB_SPAM_LIMIT}) gets you kicked out.",
                parse_mode=ParseMode.HTML,
            )
        await message.reply("🙃 You don't have the bomb right now.")

async def try_stop(chat_id: int, stopped_by: tuple[int, str]) -> bool:
    """Admin stop: refund every entry fee. Returns True if a Bomb game was stopped."""
    game = games.get(chat_id)
    if game is None:
        return False
    async with game.lock:
        if games.get(chat_id) is not game:
            return False
        await _refund_all(game)
        _forget(game)
        game.status = "finished"
        await _announce(
            game,
            f"🛑 <b>Bomb game stopped</b> by {_mention(stopped_by[0], stopped_by[1])}\n"
            f"➤ Every entry fee was refunded 💸",
        )
    return True

async def cmd_flee(message: Message):
    """Leave a Bomb game. In the lobby the fee is refunded; once it is running the fee stays in the pot."""
    user = message.from_user
    game = games.get(message.chat.id)
    if user is None or game is None:
        raise SkipHandler
    uid = int(user.id)
    if uid not in game.players or not game.players[uid]["alive"]:
        raise SkipHandler
    name = game.players[uid]["name"]
    async with game.lock:
        record = game.players.get(uid)
        if games.get(game.chat_id) is not game or record is None or not record["alive"]:
            raise SkipHandler
        if game.status == "lobby":
            # Nothing has been played yet, so leaving the lobby gets the entry fee back.
            paid = int(game.players.pop(uid)["paid"])
            game.pot -= paid
            await _credit(uid, name, paid)
            if not game.players:
                game.status = "finished"
                _forget(game)
                return await message.reply(
                    "💣 Everyone left the lobby, so the Bomb game is closed. Fees were refunded."
                )
            _save_state()
            return await message.reply(
                f"🏃 {_mention(uid, name)} left the lobby. Their {paid} $Bits entry fee was refunded.",
                parse_mode=ParseMode.HTML,
            )
        record["alive"] = False  # out of the running game
        game.streaks.pop(uid, None)
        await message.reply(
            f"🏃 {_mention(uid, name)} fled the game. Their fee stays in the pot 💸",
            parse_mode=ParseMode.HTML,
        )
        alive = _alive(game)
        if len(alive) <= 1:
            return await _finish(game)
        if game.holder == uid:  # the bomb can't leave with them
            game.holder = random.choice(alive)
            await _announce(game, f"💣 The bomb is now with {_mention(game.holder, game.players[game.holder]['name'])}")
        _save_state()

def register_handlers(dispatcher) -> None:
    # Registered straight on the dispatcher (like Emoji Guess), not as a sub-router: sub-routers run AFTER
    # the dispatcher's own handlers, so WordChain's /join and /flee would answer first and Bomb never saw them.
    dispatcher.message.register(cmd_bomb, Command("bomb", ignore_mention=False))
    dispatcher.message.register(cmd_join, Command("join", ignore_mention=False))
    dispatcher.message.register(cmd_pass, Command("pass", ignore_mention=False))
    dispatcher.message.register(cmd_flee, Command("flee", "leave", ignore_mention=False))
    dispatcher.message.register(cmd_forcestart, Command("forcestart", ignore_mention=False))
