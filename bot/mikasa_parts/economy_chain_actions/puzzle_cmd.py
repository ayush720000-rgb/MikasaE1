"""/puzzle command.

Part of bot/mikasa_parts/economy_chain_actions/ (one of several parts)."""

import html
import logging

from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import bits_storage
from bot.games import emojiguess
from bot.games import local_games


async def _generate_groq_puzzle() -> tuple[str, str]:
    """Local riddle generator (name kept for callers); no AI call is made."""
    used_questions = {
        bits_storage.chain_settle._normalize_puzzle_text(previous) for previous in boot_config.puzzle_history
    }
    for _ in range(6):
        question, answer = local_games.riddle_puzzle()
        if bits_storage.chain_settle._normalize_puzzle_text(question) in used_questions:
            continue
        boot_config.puzzle_history.append(question)
        boot_config.puzzle_history[:] = boot_config.puzzle_history[-bits_storage.bits_config.PUZZLE_HISTORY_LIMIT :]
        bits_storage.chain_settle._save_puzzle_history()
        return question, answer
    question, answer = local_games.riddle_puzzle()
    boot_config.puzzle_history.append(question)
    boot_config.puzzle_history[:] = boot_config.puzzle_history[-bits_storage.bits_config.PUZZLE_HISTORY_LIMIT :]
    bits_storage.chain_settle._save_puzzle_history()
    return question, answer


@boot_config.dp.message(Command("puzzle", ignore_mention=False))
async def cmd_puzzle(message: Message):
    chat_id = message.chat.id
    if chat_id in boot_config.active_chains:
        return await message.reply("Finish WordChain before starting a puzzle.")
    if chat_id in boot_config.active_scramble or emojiguess.emoji_config.is_busy(chat_id):
        return await message.reply("Finish the active game before starting a puzzle.")
    if chat_id in boot_config.puzzle_generating:
        return await message.reply("🧩 Mikasa is already making a puzzle for this chat~")

    boot_config.puzzle_generating.add(chat_id)
    try:
        question, answer = await _generate_groq_puzzle()
        await message.reply(
            "🧩 <b>Mikasa's Puzzle</b>\n\n"
            f"{html.escape(question)}\n\n"
            f"<blockquote><tg-spoiler>Answer: {html.escape(answer)}</tg-spoiler></blockquote>",
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Groq puzzle generation failed")
        await message.reply(
            "<blockquote>🥀 <b>ᴘᴜᴢᴢʟᴇ ᴜɴᴀᴠᴀɪʟᴀʙʟᴇ</b>\n┊ I couldn’t create a puzzle right now.\n┊ Please try again shortly.</blockquote>",
            parse_mode="HTML",
        )
    finally:
        boot_config.puzzle_generating.discard(chat_id)
