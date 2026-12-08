"""/spam command and /stop.

Part of bot/mikasa_parts/bits_games_greetings_spam/ (one of several parts)."""

import asyncio
import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from .. import style
from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from .. import mass_actions_members
from .. import scramble_wordseek
from .. import games_menu_hush
from .. import chat_party_games
from .. import hack_game
from bot.games import bombgame
from bot.games import emojiguess
from . import cards
from . import chat_and_spam


@boot_config.dp.message(Command("spam", ignore_mention=False))
async def cmd_spam(message: Message):
    if message.from_user is None:
        return await message.reply(style.reply_line("user_account_only"))
    user_id = message.from_user.id

    if message.chat.type not in {"group", "supergroup"}:
        return await message.reply(style.reply_line("not_admin"))
    try:
        member = await boot_config.bot.get_chat_member(message.chat.id, user_id)
    except TelegramAPIError:
        return await message.reply(style.reply_line("technical"))
    if member.status not in {"administrator", "creator"}:
        return await message.reply(style.reply_line("not_admin"))

    # Check if user already has an active spam
    if user_id in boot_config.spam_tasks and not boot_config.spam_tasks[user_id].done():
        await message.reply(
            "Arre, ek spam chal rahi hai na~ \U0001f60c\nAnyone in this chat can use <code>/stop</code> to stop it!",
            parse_mode="HTML",
        )
        return

    plain = message.text or ""
    plain_parts = plain.split(maxsplit=1)[1:]  # drop "/spam"
    if not plain_parts:
        await message.reply(
            "Bata toh sahi kitna spam karu~ \U0001f97a\n\n"
            "<blockquote expandable>"
            "Usage:\n"
            "<code>/spam 20</code> \u2014 20 stickers\n"
            "<code>/spam 20 text</code> \u2014 text 20 baar\n"
            "<code>/spam 10 hello @user</code> \u2014 tag ke saath\n\n"
            "Max: 1000\n\n"
            "💡 Anyone in this chat can use <code>/stop</code> to cancel"
            "</blockquote>",
            parse_mode="HTML",
        )
        return

    after_cmd = plain_parts[0].split(maxsplit=1)  # ["10"] or ["10", "text..."]

    if not after_cmd[0].isdigit():
        await message.reply(
            "Pehle number likho phir text~ \U0001f624\nExample: <code>/spam 10</code> ya <code>/spam 10 hello</code>",
            parse_mode="HTML",
        )
        return

    count = min(int(after_cmd[0]), 1000)
    if count < 1:
        return await message.reply("Ek toh karo kam se kam~ \U0001f97a")

    if len(after_cmd) < 2:
        final_text = None  # sticker-only mode
    else:
        # Use html_text to get entities already converted to proper HTML links.
        # text_mention (no-username users) → tg://user?id= ping link  ✓
        # @username mention → https://t.me/ link (we upgrade these below)
        html_msg = message.html_text or plain
        # Strip "/spam NUM " prefix from html_text — command and count are plain
        # ASCII so their byte lengths match between plain and html_text.
        prefix_len = len("/spam ") + len(after_cmd[0]) + 1  # +1 for the space
        spam_html = html_msg[prefix_len:].strip()

        # Upgrade https://t.me/username links → tg://user?id= so bot actually pings
        import re as _re

        tme_pattern = _re.compile(r'<a href="https://t\.me/([^"]+)">(@[^<]+)</a>')

        async def _resolve_mention(m):
            username, display = m.group(1), m.group(2)
            try:
                chat = await boot_config.bot.get_chat(username)
                return members_settings_admin.mentions_members.make_mention(chat.id, chat.full_name or display)
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                return m.group(0)  # keep original if resolution fails

        result = spam_html
        for m in list(tme_pattern.finditer(spam_html)):
            result = result.replace(m.group(0), await _resolve_mention(m))
        spam_html = result

        final_text = spam_html or "\U0001f338"

    # Send start confirmation
    start_msg = (
        f"🚀 <b>Spam Started~</b>\n\n"
        f"<blockquote expandable>"
        f"💌 <b>Count:</b> {count}\n"
        f"📝 <b>Content:</b> {('Stickers 🎬' if final_text is None else f'<code>{final_text[:40]}</code>')}\n\n"
        f"<i>Let’s get started~ 😋</i>"
        f"</blockquote>"
    )
    await message.reply(start_msg, parse_mode="HTML")

    # Create and store task so it can be cancelled
    task = boot_config._spawn(chat_and_spam._do_spam(message, count, final_text))
    boot_config.spam_tasks[user_id] = task
    boot_config.spam_task_chats[user_id] = message.chat.id


async def _stop_chain_game(chat_id: int) -> bool:
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if not game or game.get("status") not in {"lobby", "playing"}:
            return False
        game_id = game["game_id"]
        game["status"] = "refunding"
        for task_key in ("_lobby_task", "_turn_task"):
            task = game.get(task_key)
            if task and task is not asyncio.current_task():
                task.cancel()
        try:
            bits_storage.chain_state._save_chain_state()
        except Exception:
            logging.exception("Could not save stopped WordChain state")

    refunded = await bits_storage.chain_text._refund_chain_game(game_id)
    async with bits_storage.bits_config.chain_lock:
        game = boot_config.active_chains.get(chat_id)
        if game and game.get("game_id") == game_id:
            boot_config.active_chains.pop(chat_id, None)
            bits_storage.chain_state._save_chain_state()
    await bits_storage.chain_text._send_chain_event(
        chat_id,
        f"🛑 <b>WordChain stopped.</b>\nAll entry fees were refunded ({refunded} player(s)).",
    )
    return True


@boot_config.dp.message(Command("stop", ignore_mention=False))
async def cmd_stop(message: Message):
    return await _cmd_stop(message)


async def _cmd_stop(message: Message):
    """Stop active games and cancellable operations in this chat.

    Completed one-shot commands cannot be undone. Active games can be stopped
    by their starter or a group admin; moderation jobs remain admin-only.
    """
    if message.from_user is None:
        return await message.reply(style.reply_line("user_account_only"))
    chat_id = message.chat.id
    uid = message.from_user.id
    is_mod = uid == boot_config.OWNER_ID or await members_settings_admin.admin_rights.is_admin(chat_id, uid)
    stopped: list[str] = []
    denied: list[str] = []

    # Pending custom-round prompts are active command flows too; clear them so
    # a later ordinary message cannot unexpectedly start a game.
    pending_rounds = games_menu_hush.scramble_game.pending_custom_rounds.get(chat_id)
    if pending_rounds is not None:
        if is_mod or uid == pending_rounds.get("starter"):
            games_menu_hush.scramble_game.pending_custom_rounds.pop(chat_id, None)
            stopped.append("🧩 Custom-round setup")
        else:
            denied.append("Custom-round setup")

    # Rapid Typing was previously omitted from /stop. Clear its state and
    # cancel its round timer so no later timeout can advance the stopped game.
    rapid_game = chat_party_games.rapid_typing.active_rapidtyping.get(chat_id)
    if rapid_game is not None:
        if is_mod or uid == rapid_game.get("starter"):
            chat_party_games.rapid_typing.active_rapidtyping.pop(chat_id, None)
            timeout_task = rapid_game.get("timeout_task")
            if timeout_task and not timeout_task.done():
                timeout_task.cancel()
            stopped.append("⌨️ Rapid Typing")
        else:
            denied.append("Rapid Typing")

    describe_game = scramble_wordseek.describe_game.active_describer.get(chat_id)
    if describe_game is not None:
        if is_mod or uid == describe_game.get("starter"):
            scramble_wordseek.describe_game.active_describer.pop(chat_id, None)
            for owner_id, target_chat in list(scramble_wordseek.describe_game.describe_custom_sessions.items()):
                if target_chat == chat_id:
                    scramble_wordseek.describe_game.describe_custom_sessions.pop(owner_id, None)
            stopped.append("🎭 WordDescriber")
        else:
            denied.append("WordDescriber")

    # Stop every Hilu session in this chat; each player's state is independent.
    for session_key, card_game in list(cards.active_card.items()):
        if session_key[0] != chat_id:
            continue
        if is_mod or uid == card_game.get("owner"):
            card_game["closed"] = True
            cards.active_card.pop(session_key, None)
            stopped.append("🃏 Hilu")
        else:
            denied.append("Hilu")

    hush_game = games_menu_hush.hush_game.active_hush.get(chat_id)
    if hush_game is not None:
        if is_mod or uid == hush_game.get("started_by"):
            games_menu_hush.hush_game.active_hush.pop(chat_id, None)
            stopped.append("🤫 WordHush")
        else:
            denied.append("WordHush")

    xo_game = chat_party_games.xo_and_fourdots.active_xo.get(chat_id)
    if xo_game is not None:
        if is_mod or uid == xo_game.get("host"):
            chat_party_games.xo_and_fourdots.active_xo.pop(chat_id, None)
            stopped.append("⭕ XO")
        else:
            denied.append("XO")

    four_game = chat_party_games.xo_and_fourdots.active_four.get(chat_id)
    if four_game is not None:
        if is_mod or uid == four_game.get("host"):
            chat_party_games.xo_and_fourdots.active_four.pop(chat_id, None)
            stopped.append("🔴 4 Dots")
        else:
            denied.append("4 Dots")

    wordseek_game = boot_config.active_wordseek.get(chat_id)
    if wordseek_game is not None:
        if is_mod or uid == wordseek_game.get("started_by"):
            boot_config.active_wordseek.pop(chat_id, None)
            timeout_task = wordseek_game.get("timeout_task")
            if timeout_task and not timeout_task.done():
                timeout_task.cancel()
            stopped.append("🔤 WordSeek")
        else:
            denied.append("WordSeek")

    delall_task = mass_actions_members.mass_delall.delall_tasks.get(chat_id)
    if delall_task and not delall_task.done():
        if is_mod:
            delall_task.cancel()
            stopped.append("⛔ Delete-all")
        else:
            denied.append("delete-all")

    # Hack: the host or an admin can stop it. Stakes are never taken up front, so nothing is refunded.
    hack = hack_game._games.get(chat_id)
    if hack is not None:
        if is_mod or uid == hack.get("host_id"):
            hack_game._games.pop(chat_id, None)
            stopped.append("🛸 Hack (no payout)")
        else:
            denied.append("Hack")

    if chat_id in mass_actions_members.mass_kick_ban._mass_running:
        if is_mod:
            mass_actions_members.mass_kick_ban._mass_cancel.add(chat_id)
            stopped.append("🛑 Mass moderation scan")
        else:
            denied.append("mass moderation")

    if chat_id in mass_actions_members.admin_mass._admin_mass_running:
        if is_mod:
            mass_actions_members.admin_mass._admin_mass_cancel.add(chat_id)
            stopped.append("🛑 Admin mass action")
        else:
            denied.append("admin mass action")

    if await _stop_chain_game(chat_id):
        stopped.append("🧠 WordChain (entry fees refunded)")

    if bombgame.is_active(chat_id):
        if is_mod:
            await bombgame.try_stop(chat_id, (uid, message.from_user.full_name))
            stopped.append("💣 Bomb Game (entry fees refunded)")
        else:
            denied.append("Bomb Game")

    if chat_id in boot_config.active_scramble:
        if is_mod:
            await scramble_wordseek.scramble_game._end_scramble(
                chat_id, stopped=True, stopped_by=(uid, message.from_user.full_name)
            )
            stopped.append("🔤 Word Scramble")
        else:
            denied.append("Word Scramble")

    emoji_game = emojiguess.emoji_config.games.get(chat_id)
    if emoji_game is not None:
        if await emojiguess.emoji_puzzles.can_control(message.bot, emoji_game, uid):
            await emojiguess.emoji_rounds.stop_game(message.bot, emoji_game, (uid, message.from_user.full_name))
            stopped.append("🎭 Emoji Guesser")
        else:
            denied.append("Emoji Guesser")

    spam = [
        task
        for owner_id, task in list(boot_config.spam_tasks.items())
        if not task.done() and boot_config.spam_task_chats.get(owner_id) == chat_id
    ]
    for task in spam:
        task.cancel()
    if spam:
        stopped.append(f"💢 Spam ({len(spam)})")

    if stopped:
        text = "✋ <b>Stopped</b>\n<blockquote>" + "\n".join(stopped) + "</blockquote>"
        if denied:
            text += "\n<i>Not allowed for you: " + ", ".join(denied) + ".</i>"
        return await message.reply(text, parse_mode="HTML")
    if denied:
        return await message.reply("Only the game starter or an admin can stop " + ", ".join(denied) + "~ 😤")
    await message.reply("Nothing is running right now~ 🤔")
