"""Reactions, /start and /help.

Part of bot/mikasa_parts/keyboards_assets_start/ (one of several parts)."""

import logging
import random

from aiogram import F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
    ReactionTypeEmoji,
)

from .. import boot_config
from .. import bits_storage
from ..lazy import LazyModule
from . import assets_welcome
from . import keyboards

economy_chain_actions = LazyModule("bot.mikasa_parts", "economy_chain_actions")
scramble_wordseek = LazyModule("bot.mikasa_parts", "scramble_wordseek")


async def _big_reaction(message: Message, emoji: str) -> None:
    """Full-screen (big) reaction on a message. Best effort: never blocks or breaks the command."""
    try:
        await boot_config.bot.set_message_reaction(
            message.chat.id,
            message.message_id,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
            is_big=True,
        )
    except Exception:
        logging.warning("Full-screen reaction failed", exc_info=True)


_WELCOME_FILE_ID: str | None = None


async def _start_super_reaction(message: Message) -> None:
    """Full-screen reaction on /start, in DM and in groups alike."""
    try:
        await boot_config.bot.set_message_reaction(
            message.chat.id,
            message.message_id,
            reaction=[ReactionTypeEmoji(emoji=random.choice(["❤️", "🔥"]))],
            is_big=True,
        )
    except Exception:
        logging.warning("Full-screen /start reaction failed", exc_info=True)


_WIN_REACTIONS = ("🎉", "❤️", "🔥", "💯")


async def _win_big_reaction(message: Message) -> None:
    """Full-screen (big) random reaction on a correct word-game guess."""
    try:
        await boot_config.bot.set_message_reaction(
            message.chat.id,
            message.message_id,
            reaction=[ReactionTypeEmoji(emoji=random.choice(_WIN_REACTIONS))],
            is_big=True,
        )
    except Exception:
        logging.warning("Win big reaction failed", exc_info=True)


def _card_blockquote(card: str) -> str:
    """Banner plain; description in one blockquote; bullet list in its own blockquote; closing line plain."""
    body = card.replace("<blockquote>", "", 1).replace("</blockquote>", "")
    head, _, rest = body.partition("\n\n")
    desc, _, tail = rest.partition("\n\n")
    bullets, _, closing = tail.partition("\n\n") if "\n\n" in tail else (tail, "", "")
    out = f"{head}\n\n<blockquote>{desc}</blockquote>"
    if bullets.strip():
        out += f"\n\n<blockquote>{bullets}</blockquote>"
    if closing.strip():
        out += f"\n\n{closing}"
    return out


@boot_config.dp.message(Command("start", ignore_mention=False))
async def cmd_start(message: Message):
    if message.from_user is None:
        return
    boot_config._spawn(_start_super_reaction(message))  # fire-and-forget: never delays the reply
    parts = (message.text or "").split()
    if len(parts) >= 2 and parts[1].startswith("describe_") and message.chat.type == "private":
        try:
            target_chat = int(parts[1].split("_", 1)[1])
        except ValueError:
            target_chat = None
        if target_chat is not None and target_chat in scramble_wordseek.describe_game.active_describer:
            scramble_wordseek.describe_game.describe_custom_sessions[message.from_user.id] = target_chat
            await message.reply(
                "✍️ <b>ᴄᴜꜱᴛᴏᴍ ᴡᴏʀᴅ</b>\n\nSend me the exact word you want the group to describe. "
                "It will replace the current word for this game.",
                parse_mode="HTML",
            )
            return
        await message.reply("🥀 That WordDescriber game is no longer active.")
        return
    if message.chat.type in {"group", "supergroup"} and len(parts) >= 2:
        first = parts[1].split("@", 1)[0].lower()
        if first in {"easy", "normal", "chaos", "hard"}:
            if len(parts) < 3:
                return await message.reply("Set an entry fee: /start <bits> or /start <easy|normal|hard> <bits>.")
            try:
                stake = int(parts[2])
            except ValueError:
                return await message.reply("Usage: /start <bits> or /start <easy|normal|hard> <bits>.")
            return await economy_chain_actions.chain_game.cmd_chain_start(message, first, stake)
        try:
            stake = int(first)
        except ValueError:
            stake = None
        if stake is not None:
            return await economy_chain_actions.chain_game.cmd_chain_start(message, "easy", stake)
    user = message.from_user
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        bits_storage.bits_io._bits_profile(data, user)
        bits_storage.bits_io._save_bits(data)
    # /start has its own rotating English welcome cards; member-join welcomes
    # are sent only by the membership update handler below.
    start_cards = [
        "<blockquote>╭━━━ 𓆩♡𓆪 ━━━╮\n"
        "　<b>ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ᴍɪᴋᴀꜱᴀ</b> ✨\n"
        "╰━━━━━━━━━━━━╯\n\n"
        "Your all-in-one group companion.\n"
        "• 🎮 Play games and challenge friends\n"
        "• 🏆 Track scores and leaderboards\n"
        "• 💰 Earn and manage Bits\n"
        "• 🛡️ Explore group tools and moderation\n\n"
        "Choose <b>Help</b> to explore commands. 💗</blockquote>",
        "<blockquote>┏━━━━━━━ ✦ ━━━━━━━┓\n"
        "　<b>シ ᴍɪᴋᴀꜱᴀ · ʀᴇᴀᴅʏ!</b> 🌸\n"
        "┗━━━━━━━━━━━━━━━━┛\n\n"
        "Games, rankings, group utilities and more—all in one bot.\n\n"
        "• 🎯 Start a game with <code>/games</code>\n"
        "• 👑 View rankings with <code>/leaderboard</code>\n"
        "• 📚 Browse commands with <code>/help</code>\n\n"
        "Tap <b>Help</b> to get started. ✨</blockquote>",
        "<blockquote>╭──────────────╮\n"
        "　<b>𓆩♡𓆪 MEET MIKASA</b> 🦋\n"
        "╰──────────────╯\n\n"
        "Your space for friendly competition and useful group tools.\n\n"
        "• 🎮 Multiplayer games\n"
        "• 🏆 Player rankings\n"
        "• 💰 Bits and rewards\n"
        "• ⚙️ Handy group commands\n\n"
        "Open <b>Help</b> for the command guide. 💕</blockquote>",
        "<blockquote>┌─────── ⋆｡°✩ ───────┐\n"
        "　<b>ᴍɪᴋᴀꜱᴀ ɪꜱ ᴏɴʟɪɴᴇ</b> 💫\n"
        "└───────────────────┘\n\n"
        "Ready to play, compete and keep your group organized?\n\n"
        "• <code>/games</code> — explore games\n"
        "• <code>/leaderboard</code> — check the rankings\n"
        "• <code>/help</code> — see available commands\n\n"
        "Select <b>Help</b> below for more. 🌷</blockquote>",
        "<blockquote>✧･ﾟ: *✧･ﾟ:* 𓆩♡𓆪 *:･ﾟ✧*:･ﾟ✧\n"
        "　<b>ᴡᴇʟᴄᴏᴍᴇ, ᴛʀᴀᴠᴇʟʟᴇʀ!</b> 🌙\n\n"
        "Mikasa brings games, leaderboards, rewards and group tools together.\n\n"
        "• 🎲 Find your next game\n"
        "• 🥇 Compete for the top rank\n"
        "• 🛠️ Discover useful commands\n\n"
        "Tap <b>Help</b> to see what you can do. 💗</blockquote>",
    ]
    start_key = message.chat.id
    last_start_index = assets_welcome._last_start_card.get(start_key, -1)
    choices = [i for i in range(len(start_cards)) if i != last_start_index]
    start_index = random.choice(choices)
    assets_welcome._last_start_card[start_key] = start_index
    start_text = _card_blockquote(start_cards[start_index])

    # Telegram clients that support button styles render this as green.
    help_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📚 Help",
                    callback_data="start_help_btn",
                    style="success",
                ),
            ]
        ]
    )

    if assets_welcome.WELCOME_VIDEO.exists():
        global _WELCOME_FILE_ID
        sent = await message.reply_animation(
            animation=_WELCOME_FILE_ID or FSInputFile(str(assets_welcome.WELCOME_VIDEO)),
            caption=start_text,
            parse_mode="HTML",
            reply_markup=help_kb,
        )
        if _WELCOME_FILE_ID is None and sent.animation is not None:
            _WELCOME_FILE_ID = sent.animation.file_id  # later /start calls skip the 2 MB upload
    else:
        logging.warning("Welcome video missing at %s; sending text only", assets_welcome.WELCOME_VIDEO)
        await message.reply(start_text, parse_mode="HTML", reply_markup=help_kb)


HELP_CAPTION = (
    "📚 𝐌𝐢𝐤𝐚𝐬𝐚 — 𝐂𝐨𝐦𝐦𝐚𝐧𝐝 𝐆𝐮𝐢𝐝𝐞\n\n"
    "<blockquote>"
    "ᴄʜᴏᴏsᴇ ᴀ sᴇᴄᴛɪᴏɴ ʙᴇʟᴏᴡ ғᴏʀ ᴛʜᴇ ᴍᴇɴᴜs. ᴜsᴇ /start ғᴏʀ ᴛʜᴇ ᴡᴇʟᴄᴏᴍᴇ ᴍᴇssᴀɢᴇ.\n"
    "ғᴏʀ ɢᴀᴍᴇs, ᴛʀʏ /games; ғᴏʀ sᴄᴏʀᴇs, ᴜsᴇ /leaderboard."
    "</blockquote>"
)


async def send_help_message(message: Message, user_id: int, reply: bool = False) -> Message:
    send = message.reply_photo if reply else message.answer_photo
    sent = await send(
        photo=FSInputFile(str(assets_welcome.HELP_IMAGE)),
        caption=HELP_CAPTION,
        parse_mode="HTML",
        reply_markup=keyboards.start_keyboard(),
    )
    boot_config.register_navigation_message(
        sent,
        user_id,
        "help",
        parent="home",
        root_parent="home",
    )
    return sent


@boot_config.dp.message(Command("help", ignore_mention=False))
async def cmd_help(message: Message):
    if message.from_user is None:
        return
    await send_help_message(message, message.from_user.id, reply=True)


@boot_config.dp.callback_query(F.data == "start_help_btn")
async def cb_start_help_btn(call: CallbackQuery):
    """Help button on /start — send help as a NEW message, never edit the welcome."""
    if call.message is None or call.from_user is None:
        return await call.answer()
    await call.answer()  # acknowledge immediately; no edit
    await send_help_message(call.message, call.from_user.id)
