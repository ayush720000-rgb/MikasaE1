import asyncio
import datetime
import logging
import os
import signal

from pymongo import DeleteMany, ReplaceOne

from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
)

from . import boot_config
from . import store
from . import bits_storage
from . import members_settings_admin
from . import member_store
from . import callbacks_fun_meters
from . import spaces_registry
from . import panel_core
from . import broadcast_massmod
from . import mass_actions_members
from . import chat_party_games
from . import stickers_join_inline
from . import hack_game
from . import log_channel
from bot.games import bombgame
from bot.games import local_games


# ════════════════════════════════════════════════════════════
#  MAIN
# ════════════════════════════════════════════════════════════

BOT_COMMANDS_GROUP = [
    BotCommand(command="font", description="✨ ᴄᴏɴᴠᴇʀᴛ ᴛᴇxᴛ ɪɴᴛᴏ ᴄᴜᴛᴇ ꜰᴏɴᴛs"),
    # Fun Commands
    BotCommand(command="start", description="🌸 ᴍᴀɪɴ ᴍᴇɴᴜ"),
    BotCommand(command="help", description="📚 ʜᴇʟᴘ ᴀɴᴅ ᴄᴏᴍᴍᴀɴᴅ ɢᴜɪᴅᴇ"),
    BotCommand(command="bomb", description="💣 ʙᴏᴍʙ ɢᴀᴍᴇ"),
    BotCommand(command="pass", description="🎫 ᴘᴀꜱꜱ ᴛʜᴇ ʙᴏᴍʙ ᴛᴏ ᴀɴᴏᴛʜᴇʀ ᴘʟᴀʏᴇʀ"),
    BotCommand(command="claim", description="🪙 ᴄʟᴀɪᴍ 10ᴋ $ʙɪᴛꜱ"),
    BotCommand(command="tr", description="🌐 ᴛʀᴀɴꜱʟᴀᴛᴇ"),
    BotCommand(command="looks", description="👀 ʟᴏᴏᴋ ʀᴀᴛɪɴɢ ᴏꜰ ᴀ ᴜꜱᴇʀ"),
    BotCommand(command="crush", description="💞 ꜱᴇᴄʀᴇᴛ ᴄʀᴜꜱʜ ᴍᴇᴛᴇʀ"),
    BotCommand(command="love", description="❤️ ʟᴏᴠᴇ ᴄᴏᴍᴘᴀᴛɪʙɪʟɪᴛʏ ᴍᴇᴛᴇʀ"),
    BotCommand(command="iq", description="🧠 ɪǫ ʟᴇᴠᴇʟ ᴄʜᴇᴄᴋ"),
    BotCommand(command="stupid_meter", description="😵‍💫 ꜱᴛᴜᴘɪᴅ ᴍᴇᴛᴇʀ ꜱᴄᴀɴ"),
    BotCommand(command="couple", description="💘 ꜰɪɴᴅ ᴀ ᴍᴀᴛᴄʜ"),
    BotCommand(command="ask", description="🔍 ᴀꜱᴋ ᴍɪᴋᴀꜱᴀ"),
    BotCommand(command="say", description="🎙️ ᴍɪᴋᴀꜱᴀ ꜱᴘᴇᴀᴋꜱ ʏᴏᴜʀ ᴛᴇxᴛ"),
    BotCommand(command="stop", description="⏹️ ꜱᴛᴏᴘ ɢᴀᴍᴇ"),
    BotCommand(command="games", description="🎮 ɢᴀᴍᴇ ɢᴜɪᴅᴇ ᴀɴᴅ ɢᴀᴍᴇꜱ"),
    BotCommand(command="xo", description="⭕ ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴍᴀᴛᴄʜ"),
    BotCommand(command="fourdots", description="🔴 4 ᴅᴏᴛs ᴍᴀᴛᴄʜ"),
    BotCommand(command="rapidtyping", description="⌨️ ᴘʟᴀʏ ʀᴀᴘɪᴅ ᴛʏᴘɪɴɢ"),
    BotCommand(command="describe", description="🎭 ᴘʟᴀʏ ᴡᴏʀᴅᴅᴇꜱᴄʀɪʙᴇʀ"),
    BotCommand(command="ludo", description="🎲 ᴏᴘᴇɴ ʟᴜᴅᴏ ᴍɪɴɪ ᴀᴘᴘ"),
    BotCommand(command="ping", description="🏓 ᴄʜᴇᴄᴋ ʙᴏᴛ ᴘɪɴɢ"),
    BotCommand(command="scramble", description="🔤 ꜱᴛᴀʀᴛ ᴡᴏʀᴅ ꜱᴄʀᴀᴍʙʟᴇ"),
    BotCommand(command="leaderboard", description="🏆 ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ"),
    BotCommand(command="emojiguess", description="🤔 ᴘʟᴀʏ ᴇᴍᴏᴊɪ ɢᴜᴇssᴇʀ"),
    BotCommand(command="skip", description="⏭ ꜱᴋɪᴘ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ʀᴏᴜɴᴅ"),
    BotCommand(command="end", description="🛑 ᴇɴᴅ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ɢᴀᴍᴇ"),
    BotCommand(command="dart", description="🏹 ɢᴀᴍʙʟᴇ: ᴛʜʀᴏᴡ ᴀ ᴅᴀʀᴛ"),
    BotCommand(command="dice", description="🎯 ɢᴀᴍʙʟᴇ: ʙᴇᴛ ᴏɴ ᴇᴠᴇɴ ᴏʀ ᴏᴅᴅ"),
    BotCommand(command="slot", description="🎰 ᴘʟᴀʏ sʟᴏᴛ ᴍᴀᴄʜɪɴᴇ"),
    BotCommand(command="basket", description="🏀 ᴘʟᴀʏ ʙᴀsᴋᴇᴛ"),
    BotCommand(command="bowling", description="🎳 ᴘʟᴀʏ ʙᴏᴡʟɪɴɢ"),
    BotCommand(command="football", description="⚽ ᴘʟᴀʏ ғᴏᴏᴛʙᴀʟʟ"),
    BotCommand(command="economy", description="💰 ᴇᴄᴏɴᴏᴍʏ ᴄᴏᴍᴍᴀɴᴅꜱ ᴀɴᴅ ʀᴜʟᴇꜱ"),
    BotCommand(command="entertainment", description="🎪 ᴇɴᴛᴇʀᴛᴀɪɴᴍᴇɴᴛ ᴍᴇɴᴜ"),
    BotCommand(command="chess", description="♟️ ᴘʟᴀʏ ᴄʜᴇꜱꜱ"),
    BotCommand(command="settings", description="⚙️ ᴍɪᴋᴀꜱᴀ ꜱᴇᴛᴛɪɴɢꜱ"),
    BotCommand(command="bal", description="💳 ᴄʜᴇᴄᴋ ʏᴏᴜʀ ᴠɪʀᴛᴜᴀʟ ʙɪᴛꜱ"),
    BotCommand(command="detail", description="🧾 ᴘʟᴀʏᴇʀ ɪɴꜰᴏ"),
    BotCommand(command="id", description="🆔 ꜰɪɴᴅ ᴜꜱᴇʀ, ʙᴏᴛ, ɢʀᴏᴜᴘ, ᴏʀ ᴄʜᴀɴɴᴇʟ ɪᴅ"),
    BotCommand(command="stats", description="👤 ᴠɪᴇᴡ ᴀ ᴘʟᴀʏᴇʀ ᴘʀᴏꜰɪʟᴇ ᴀɴᴅ ʀᴀɴᴋꜱ"),
    BotCommand(command="daily", description="📅 ᴄʟᴀɪᴍ 1,000 ʙɪᴛꜱ ᴇᴠᴇʀʏ 24 ʜᴏᴜʀꜱ"),
    BotCommand(command="chain", description="🔗 ꜱᴛᴀʀᴛ ᴄʟᴀꜱꜱɪᴄ ᴡᴏʀᴅ ᴀᴛʟᴀꜱ ᴡɪᴛʜ ᴀ ʙᴇᴛ"),
    BotCommand(command="chainhard", description="💀 ꜱᴛᴀʀᴛ ʜᴀʀᴅ ᴡᴏʀᴅ ᴀᴛʟᴀꜱ"),
    BotCommand(command="forcestart", description="▶ ꜱᴛᴀʀᴛ ᴛʜᴇ ʟᴏʙʙʏ ɴᴏᴡ"),
    BotCommand(command="join", description="🙋 ᴊᴏɪɴ ɢᴀᴍᴇ"),
    BotCommand(command="hack", description="🛸 ꜱᴛᴀʀᴛ ᴀ ʜᴀᴄᴋ ɢᴀᴍᴇ"),
    BotCommand(command="g", description="🔢 ɢᴜᴇꜱꜱ ᴛʜᴇ ɴᴜᴍʙᴇʀ"),
    BotCommand(command="extend", description="⏱ ᴇxᴛᴇɴᴅ ᴛʜᴇ ᴡᴏʀᴅ ᴄʜᴀɪɴ ʟᴏʙʙʏ"),
    BotCommand(command="flee", description="🏃 ʟᴇᴀᴠᴇ ᴛʜᴇ ʟᴏʙʙʏ ᴏʀ ꜰᴏʀꜰᴇɪᴛ ᴛʜᴇ ɢᴀᴍᴇ"),
    BotCommand(command="shop", description="🛍 ᴠɪᴇᴡ ᴛʜᴇ ʙɪᴛꜱ ꜱʜᴏᴘ"),
    BotCommand(command="buy", description="🧸 ʙᴜʏ ᴀɴ ɪᴛᴇᴍ ᴡɪᴛʜ ʙɪᴛꜱ"),
    BotCommand(command="inventory", description="🎒 ᴠɪᴇᴡ ʏᴏᴜʀ ᴄᴏʟʟᴇᴄᴛɪᴏɴ"),
    BotCommand(command="give", description="💸 ɢɪᴠᴇ ʙɪᴛꜱ"),
    BotCommand(command="gift", description="🎁 ɢɪꜰᴛ ʏᴏᴜʀ ɪᴛᴇᴍs ᴛᴏ ᴀ ᴘʟᴀʏᴇʀ"),
    BotCommand(command="kill", description="⚔️ ᴋɪʟʟ ᴀ ᴘʟᴀʏᴇʀ; ᴇᴀʀɴ $100–$500"),
    BotCommand(command="protect", description="🧿 ʙᴜʏ 1 ᴅᴀʏ ᴏꜰ ᴘʀᴏᴛᴇᴄᴛɪᴏɴ"),
    BotCommand(command="steal", description="🥷 sᴛᴇᴀʟ ᴀ ʀᴀɴᴅᴏᴍ ᴏʀ sᴇᴛ ᴀᴍᴏᴜɴᴛ"),
    BotCommand(command="rob", description="💸 ᴀʟɪᴀꜱ ꜰᴏʀ /ꜱᴛᴇᴀʟ"),
    BotCommand(command="revive", description="💖 ʀᴇᴠɪᴠᴇ ʏᴏᴜʀꜱᴇʟꜰ ᴏʀ ᴀ ᴘʟᴀʏᴇʀ"),
    BotCommand(command="puzzle", description="🧩 ꜱᴏʟᴠᴇ ᴀ ɢʀᴏǫ ʀɪᴅᴅʟᴇ ꜰᴏʀ ʙɪᴛꜱ"),
    # Moderation Commands
    BotCommand(command="mod", description="🛡 ᴍᴏᴅᴇʀᴀᴛɪᴏɴ ᴘᴀɴᴇʟ ᴀɴᴅ ᴛᴏᴏʟꜱ"),
    BotCommand(command="ban", description="🚫 ʙᴀɴ ᴀ ᴜꜱᴇʀ ꜰʀᴏᴍ ᴛʜᴇ ɢʀᴏᴜᴘ"),
    BotCommand(command="unban", description="✅ ᴜɴʙᴀɴ ᴀ ᴜꜱᴇʀ"),
    BotCommand(command="kick", description="👢 ᴋɪᴄᴋ ᴀ ᴜꜱᴇʀ ꜰʀᴏᴍ ᴛʜᴇ ɢʀᴏᴜᴘ"),
    BotCommand(command="mute", description="🔇 ᴍᴜᴛᴇ ᴀ ᴜꜱᴇʀ"),
    BotCommand(command="unmute", description="🔊 ᴜɴᴍᴜᴛᴇ ᴀ ᴜꜱᴇʀ"),
    BotCommand(command="purge", description="🧹 ᴅᴇʟᴇᴛᴇ ᴍᴇꜱꜱᴀɢᴇꜱ"),
    BotCommand(command="del", description="🗑 ᴅᴇʟᴇᴛᴇ ᴀ ꜱɪɴɢʟᴇ ᴍᴇꜱꜱᴀɢᴇ"),
    BotCommand(command="unbanall", description="🔓 ᴜɴʙᴀɴ ᴀʟʟ ᴜꜱᴇʀꜱ"),
    BotCommand(command="promoteall", description="⭐ ᴘʀᴏᴍᴏᴛᴇ ᴀʟʟ ᴇʟɪɢɪʙʟᴇ ᴍᴇᴍʙᴇʀꜱ ᴛᴏ ᴀᴅᴍɪɴ"),
    BotCommand(command="demoteall", description="⬇️ ʀᴇᴍᴏᴠᴇ ᴀʟʟ ᴀᴅᴍɪɴ ᴘʀɪᴠɪʟᴇɢᴇꜱ"),
    BotCommand(command="lockall", description="🔒 ʀᴇsᴛʀɪᴄᴛ ᴍᴇᴍʙᴇʀ ᴍᴇsꜱᴀɢɪɴɢ"),
    BotCommand(command="unlockall", description="🔓 ʀᴇsᴛᴏʀᴇ ꜱᴀᴠᴇᴅ ɢʀᴏᴜᴘ ᴘᴇʀᴍɪꜱꜱɪᴏɴꜱ"),
    BotCommand(command="zombies", description="🧟 ʀᴇᴍᴏᴠᴇ ᴅᴇʟᴇᴛᴇᴅ ᴀᴄᴄᴏᴜɴᴛꜱ"),
    BotCommand(command="members", description="👥 ᴍᴇᴍʙᴇʀs ʟɪsᴛ"),
    BotCommand(command="promote", description="👑 ᴘʀᴏᴍᴏᴛᴇ ᴀ ᴜꜱᴇʀ ᴛᴏ ᴀᴅᴍɪɴ"),
    BotCommand(command="demote", description="🔽 ᴅᴇᴍᴏᴛᴇ ᴀɴ ᴀᴅᴍɪɴ"),
    BotCommand(command="warn", description="⚠️ ᴡᴀʀɴ ᴀ ᴜꜱᴇʀ"),
    BotCommand(command="unwarn", description="🩹 ʀᴇᴍᴏᴠᴇ ᴀ ᴡᴀʀɴɪɴɢ"),
    BotCommand(command="adminlist", description="📋 ꜱʜᴏᴡ ᴀʟʟ ᴀᴅᴍɪɴꜱ"),
    BotCommand(command="kickme", description="👋 ʟᴇᴀᴠᴇ ᴛʜᴇ ɢʀᴏᴜᴘ"),
    BotCommand(command="dban", description="🔨 ʙᴀɴ + ᴅᴇʟᴇᴛᴇ ᴍᴇꜱꜱᴀɢᴇ"),
    BotCommand(command="sban", description="🔨 ꜱɪʟᴇɴᴛ ʙᴀɴ"),
    BotCommand(command="tban", description="⏳ ᴛᴇᴍᴘᴏʀᴀʀʏ ʙᴀɴ"),
    BotCommand(command="dmute", description="🔇 ᴍᴜᴛᴇ + ᴅᴇʟᴇᴛᴇ ᴍᴇꜱꜱᴀɢᴇ"),
    BotCommand(command="smute", description="🔇 ꜱɪʟᴇɴᴛ ᴍᴜᴛᴇ"),
    BotCommand(command="tmute", description="⏳ ᴛᴇᴍᴘᴏʀᴀʀʏ ᴍᴜᴛᴇ"),
    BotCommand(command="dkick", description="👢 ᴋɪᴄᴋ + ᴅᴇʟᴇᴛᴇ ᴍᴇꜱꜱᴀɢᴇ"),
    BotCommand(command="skick", description="👢 ꜱɪʟᴇɴᴛ ᴋɪᴄᴋ"),
    BotCommand(command="pin", description="📌 ᴘɪɴ ᴀ ᴍᴇꜱꜱᴀɢᴇ"),
    BotCommand(command="unpin", description="📍 ᴜɴᴘɪɴ ᴀ ᴍᴇꜱꜱᴀɢᴇ"),
    BotCommand(command="unpinall", description="📌 ᴜɴᴘɪɴ ᴀʟʟ"),
    BotCommand(command="report", description="📣 ʀᴇᴘᴏʀᴛ ᴀ ᴍᴇꜱꜱᴀɢᴇ"),
    # About
    BotCommand(command="about", description="ℹ️ ᴀʙᴏᴜᴛ ᴍɪᴋᴀꜱᴀ"),
]

BOT_COMMANDS_PRIVATE = [
    BotCommand(command="font", description="✨ ᴄᴏɴᴠᴇʀᴛ ᴛᴇxᴛ ɪɴᴛᴏ ᴄᴜᴛᴇ ꜰᴏɴᴛs"),
    # Fun Commands
    BotCommand(command="start", description="🌸 ᴍᴀɪɴ ᴍᴇɴᴜ"),
    BotCommand(command="help", description="📚 ʜᴇʟᴘ ᴀɴᴅ ᴄᴏᴍᴍᴀɴᴅ ɢᴜɪᴅᴇ"),
    BotCommand(command="ask", description="🔍 ᴀꜱᴋ ᴍɪᴋᴀꜱᴀ"),
    BotCommand(command="say", description="🎙️ ᴍɪᴋᴀꜱᴀ ꜱᴘᴇᴀᴋꜱ ʏᴏᴜʀ ᴛᴇxᴛ"),
    BotCommand(command="stop", description="⏹️ ꜱᴛᴏᴘ ɢᴀᴍᴇ"),
    BotCommand(command="games", description="🎮 ɢᴀᴍᴇ ɢᴜɪᴅᴇ ᴀɴᴅ ɢᴀᴍᴇꜱ"),
    BotCommand(command="xo", description="⭕ ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴍᴀᴛᴄʜ"),
    BotCommand(command="fourdots", description="🔴 4 ᴅᴏᴛs ᴍᴀᴛᴄʜ"),
    BotCommand(command="rapidtyping", description="⌨️ ᴘʟᴀʏ ʀᴀᴘɪᴅ ᴛʏᴘɪɴɢ"),
    BotCommand(command="describe", description="🎭 ᴘʟᴀʏ ᴡᴏʀᴅᴅᴇꜱᴄʀɪʙᴇʀ"),
    BotCommand(command="ludo", description="🎲 ᴏᴘᴇɴ ʟᴜᴅᴏ ᴍɪɴɪ ᴀᴘᴘ"),
    BotCommand(command="ping", description="🏓 ᴄʜᴇᴄᴋ ʙᴏᴛ ᴘɪɴɢ"),
    BotCommand(command="scramble", description="🔤 ꜱᴛᴀʀᴛ ᴡᴏʀᴅ ꜱᴄʀᴀᴍʙʟᴇ"),
    BotCommand(command="leaderboard", description="🏆 ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ"),
    BotCommand(command="entertainment", description="🎪 ᴇɴᴛᴇʀᴛᴀɪɴᴍᴇɴᴛ ᴍᴇɴᴜ"),
    BotCommand(command="settings", description="⚙️ ᴍɪᴋᴀꜱᴀ ꜱᴇᴛᴛɪɴɢꜱ"),
    BotCommand(command="emojiguess", description="🤔 ᴘʟᴀʏ ᴇᴍᴏᴊɪ ɢᴜᴇssᴇʀ"),
    BotCommand(command="skip", description="⏭ ꜱᴋɪᴘ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ʀᴏᴜɴᴅ"),
    BotCommand(command="end", description="🛑 ᴇɴᴅ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ɢᴀᴍᴇ"),
    BotCommand(command="dart", description="🏹 ɢᴀᴍʙʟᴇ: ᴛʜʀᴏᴡ ᴀ ᴅᴀʀᴛ"),
    BotCommand(command="dice", description="🎯 ɢᴀᴍʙʟᴇ: ʙᴇᴛ ᴏɴ ᴇᴠᴇɴ ᴏʀ ᴏᴅᴅ"),
    BotCommand(command="slot", description="🎰 ᴘʟᴀʏ sʟᴏᴛ ᴍᴀᴄʜɪɴᴇ"),
    BotCommand(command="basket", description="🏀 ᴘʟᴀʏ ʙᴀsᴋᴇᴛ"),
    BotCommand(command="bowling", description="🎳 ᴘʟᴀʏ ʙᴏᴡʟɪɴɢ"),
    BotCommand(command="football", description="⚽ ᴘʟᴀʏ ғᴏᴏᴛʙᴀʟʟ"),
    BotCommand(command="economy", description="💰 ᴇᴄᴏɴᴏᴍʏ ᴄᴏᴍᴍᴀɴᴅꜱ ᴀɴᴅ ʀᴜʟᴇꜱ"),
    BotCommand(command="bal", description="💳 ᴄʜᴇᴄᴋ ʏᴏᴜʀ ᴠɪʀᴛᴜᴀʟ ʙɪᴛꜱ"),
    BotCommand(command="detail", description="🧾 ᴘʟᴀʏᴇʀ ɪɴꜰᴏ"),
    BotCommand(command="id", description="🆔 ꜰɪɴᴅ ᴜꜱᴇʀ, ʙᴏᴛ, ɢʀᴏᴜᴘ, ᴏʀ ᴄʜᴀɴɴᴇʟ ɪᴅ"),
    BotCommand(command="stats", description="👤 ᴠɪᴇᴡ ᴀ ᴘʟᴀʏᴇʀ ᴘʀᴏꜰɪʟᴇ ᴀɴᴅ ʀᴀɴᴋꜱ"),
    BotCommand(command="daily", description="📅 ᴄʟᴀɪᴍ 1,000 ʙɪᴛꜱ ᴇᴠᴇʀʏ 24 ʜᴏᴜʀꜱ"),
    BotCommand(command="shop", description="🛍 ᴠɪᴇᴡ ᴛʜᴇ ʙɪᴛꜱ ꜱʜᴏᴘ"),
    BotCommand(command="buy", description="🧸 ʙᴜʏ ᴀɴ ɪᴛᴇᴍ ᴡɪᴛʜ ʙɪᴛꜱ"),
    BotCommand(command="inventory", description="🎒 ᴠɪᴇᴡ ʏᴏᴜʀ ᴄᴏʟʟᴇᴄᴛɪᴏɴ"),
    BotCommand(command="give", description="💸 ɢɪᴠᴇ ʙɪᴛꜱ"),
    BotCommand(command="gift", description="🎁 ɢɪꜰᴛ ʏᴏᴜʀ ɪᴛᴇᴍs ᴛᴏ ᴀ ᴘʟᴀʏᴇʀ"),
    BotCommand(command="kill", description="⚔️ ᴋɪʟʟ ᴀ ᴘʟᴀʏᴇʀ; ᴇᴀʀɴ $100–$500"),
    BotCommand(command="protect", description="🧿 ʙᴜʏ 1 ᴅᴀʏ ᴏꜰ ᴘʀᴏᴛᴇᴄᴛɪᴏɴ"),
    BotCommand(command="steal", description="🥷 sᴛᴇᴀʟ ᴀ ʀᴀɴᴅᴏᴍ ᴏʀ sᴇᴛ ᴀᴍᴏᴜɴᴛ"),
    BotCommand(command="rob", description="💸 ᴀʟɪᴀꜱ ꜰᴏʀ /ꜱᴛᴇᴀʟ"),
    BotCommand(command="revive", description="💖 ʀᴇᴠɪᴠᴇ ʏᴏᴜʀꜱᴇʟꜰ ᴏʀ ᴀ ᴘʟᴀʏᴇʀ"),
    BotCommand(command="puzzle", description="🧩 ꜱᴏʟᴠᴇ ᴀ ɢʀᴏǫ ʀɪᴅᴅʟᴇ ꜰᴏʀ ʙɪᴛꜱ"),
    # About
    BotCommand(command="about", description="ℹ️ ᴀʙᴏᴜᴛ ᴍɪᴋᴀꜱᴀ"),
]

# Commands intentionally kept out of the Telegram menu (still work when typed).
MENU_HIDDEN_COMMANDS = frozenset(
    {
        "dban",
        "sban",
        "tban",
        "dmute",
        "smute",
        "tmute",
        "dkick",
        "skick",
        "unpinall",
        "kickme",
        "banall",
        "kickall",
        "delall",
        "addid",
        "removeid",
        "mentionmode",
        # aliases: the handler still answers them, they just aren't listed in the menu
        "rob",
        "balance",
        "moderation",
        "four",
        "4dots",
        "lodu",
        "new",
        "fonts",
        "panel",
        "groups",
        "unbanall",
        "promoteall",
        "demoteall",
        "lockall",
        "unlockall",
        "zombies",
        "mods",
    }
)

_MENU_EXTRA_COMMANDS = {
    "uno": "🃏 ᴜɴᴏ ᴡɪᴛʜ ꜰʀɪᴇɴᴅꜱ",
    "4dots": "🔴 ꜱᴛᴀʀᴛ ᴀ ꜰᴏᴜʀ ᴅᴏᴛꜱ ɢᴀᴍᴇ",
    "four": "🔴 ꜱᴛᴀʀᴛ ᴀ ꜰᴏᴜʀ ᴅᴏᴛꜱ ɢᴀᴍᴇ",
    "balance": "💰 ᴄʜᴇᴄᴋ ʏᴏᴜʀ ʙᴀʟᴀɴᴄᴇ",
    "card": "🎴 ꜱᴛᴀʀᴛ ᴀ ᴄᴀʀᴅ ɢᴀᴍᴇ",
    "hint": "💡 ʙᴜʏ ᴀ ʜɪɴᴛ ɪɴ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ɢᴀᴍᴇ",
    "hush": "🤫 ꜱᴛᴀʀᴛ ᴡᴏʀᴅ ʜᴜꜱʜ",
    "lodu": "🎲 ᴏᴘᴇɴ ʟᴜᴅᴏ ᴍɪɴɪ ᴀᴘᴘ",
    "moderation": "🛡 ᴏᴘᴇɴ ᴛʜᴇ ᴍᴏᴅᴇʀᴀᴛɪᴏɴ ᴍᴇɴᴜ",
    "new": "🔤 ꜱᴛᴀʀᴛ ᴡᴏʀᴅꜱᴇᴇᴋ",
    "wordseek": "🔡 ꜱᴛᴀʀᴛ ᴡᴏʀᴅꜱᴇᴇᴋ",
}

# Menu layout: each category is one contiguous block, in this order.
_MENU_CATEGORIES = (
    ("help", "about", "font", "say", "id", "ping", "settings", "stop", "games"),
    (
        "xo",
        "fourdots",
        "rapidtyping",
        "describe",
        "ludo",
        "scramble",
        "emojiguess",
        "skip",
        "end",
        "hush",
        "wordseek",
        "hint",
        "card",
        "chess",
        "dart",
        "dice",
        "slot",
        "basket",
        "bowling",
        "football",
        "entertainment",
        "couple",
        "looks",
        "crush",
        "love",
        "iq",
        "stupid_meter",
        "tr",
        "claim",
    ),
    ("bomb", "pass"),
    ("chain", "chainhard", "forcestart", "join", "extend", "flee", "puzzle"),
    ("hack", "g"),
    (
        "economy",
        "bal",
        "daily",
        "shop",
        "buy",
        "inventory",
        "give",
        "gift",
        "kill",
        "protect",
        "steal",
        "revive",
        "detail",
        "stats",
        "leaderboard",
    ),
    (
        "mod",
        "ban",
        "dban",
        "sban",
        "tban",
        "unban",
        "kick",
        "dkick",
        "skick",
        "kickme",
        "mute",
        "dmute",
        "smute",
        "tmute",
        "unmute",
        "purge",
        "del",
        "pin",
        "unpin",
        "unpinall",
        "report",
        "adminlist",
        "unbanall",
        "promoteall",
        "demoteall",
        "lockall",
        "unlockall",
        "zombies",
        "members",
        "promote",
        "demote",
        "warn",
        "unwarn",
    ),
)

TELEGRAM_MENU_LIMIT = 100


def _finalize_command_menu(*menus):
    """Merge menus: every command appears once; hidden commands are excluded."""
    descriptions: dict[str, str] = {}
    for menu in menus:
        for item in menu:
            descriptions.setdefault(item.command, item.description)
    for name, text in _MENU_EXTRA_COMMANDS.items():
        descriptions.setdefault(name, text)
    # /start is always first, the remaining commands are alphabetical.
    visible_commands = [(name, text) for name, text in descriptions.items() if name not in MENU_HIDDEN_COMMANDS]

    def _menu_order(item):
        name = item[0]
        if name == "start":
            return (0, 0, "")
        for block, names in enumerate(_MENU_CATEGORIES, start=1):
            if name in names:
                return (1, block, names.index(name))
        return (1, len(_MENU_CATEGORIES) + 1, str(name).casefold())

    visible_commands.sort(key=_menu_order)
    if len(visible_commands) > TELEGRAM_MENU_LIMIT:
        # Telegram rejects a command list over 100 entries and keeps the old menu, so cap it here.
        logging.warning(
            "Command menu has %d entries; Telegram allows %d. Dropping: %s",
            len(visible_commands),
            TELEGRAM_MENU_LIMIT,
            ", ".join(name for name, _ in visible_commands[TELEGRAM_MENU_LIMIT:]),
        )
        visible_commands = visible_commands[:TELEGRAM_MENU_LIMIT]
    return [BotCommand(command=name, description=description) for name, description in visible_commands]


_ALL_MENU_COMMANDS = _finalize_command_menu(BOT_COMMANDS_GROUP, BOT_COMMANDS_PRIVATE)
BOT_COMMANDS_GROUP = list(_ALL_MENU_COMMANDS)
BOT_COMMANDS_PRIVATE = list(_ALL_MENU_COMMANDS)


async def _start_health_server():
    """Tiny HTTP endpoint so hosts like Render (web service) see an open $PORT."""
    port = os.getenv("PORT", "").strip()
    if not port.isdigit():
        return None
    if boot_config._EARLY_PORT_OPEN:
        return None  # already serving from the early thread
    from aiohttp import web

    async def ok(_request):
        return web.Response(text="Mikasa is alive 🌸")

    app = web.Application()
    app.router.add_get("/", ok)
    app.router.add_get("/health", ok)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    logging.info("Health server listening on port %s", port)
    return runner


# ── Storage: MongoDB, with the JSON files as fallback ────────────────────────
# The JSON data sets (owners, groups, members, game history, ...) are handled by mikasa_parts/store.py.
# Bits keep their own per-user collection (mikasa_bits), which is queried per user, so they are written
# here in batches. Without a reachable database, Bits use the JSON file exactly as before.
DB_ENABLED = False  # True while Bits are served from MongoDB
_db_flusher: asyncio.Task | None = None  # the Bits flusher (bits_storage schedules it)


async def _db_write_bits() -> None:
    """Write just the Bits documents that changed, in one bulk write."""
    keys = list(bits_storage.bits_io._bits_dirty)
    gone = list(bits_storage.bits_io._bits_gone)
    bits_storage.bits_io._bits_dirty.difference_update(keys)
    bits_storage.bits_io._bits_gone.difference_update(gone)
    rows = [(key, bits_storage.bits_io._BITS_ROWS[key]) for key in keys if key in bits_storage.bits_io._BITS_ROWS]
    ops = [
        ReplaceOne(
            {"_id": key},
            {"_id": key, "value": text, "updated_at": datetime.datetime.now(datetime.timezone.utc)},
            upsert=True,
        )
        for key, text in rows
    ]
    if gone:
        ops.append(DeleteMany({"_id": {"$in": gone}}))
    try:
        if ops:
            await store.db()[store.BITS_COLLECTION].bulk_write(ops, ordered=False)
    except Exception:
        bits_storage.bits_io._bits_dirty.update(keys)
        bits_storage.bits_io._bits_gone.update(gone)
        raise


async def _db_flush() -> None:
    await asyncio.sleep(0.5)  # coalesce bursts of Bits saves into one write
    while bits_storage.bits_io._bits_dirty or bits_storage.bits_io._bits_gone:
        try:
            await _db_write_bits()
        except Exception:
            logging.warning("Could not write Bits to MongoDB", exc_info=True)
            await asyncio.sleep(5)


async def _db_flush_now() -> None:
    """Upload every pending save before the bot exits, so a redeploy doesn't drop recent changes."""
    if DB_ENABLED:
        for _ in range(3):
            if not bits_storage.bits_io._bits_dirty and not bits_storage.bits_io._bits_gone:
                break
            try:
                await asyncio.wait_for(_db_write_bits(), timeout=10)
            except Exception:
                logging.warning("Shutdown: could not write Bits to MongoDB", exc_info=True)
    await member_store.flush_all()  # changed member lists
    await store.flush_now()


async def _start_storage() -> None:
    """Choose the backend, then load every data set. Runs before any feature loads its data."""
    global DB_ENABLED
    backend = await store.init(boot_config.MONGODB_URI, boot_config.DATA_DIR, boot_config.MONGODB_DB)
    if backend != store.BACKEND_DATABASE:
        return  # JSON files: Bits keep using their file, the store already loaded the rest
    try:
        bits_storage.bits_io._BITS_ROWS.clear()
        async for doc in store.db()[store.BITS_COLLECTION].find({}, {"value": 1}):
            bits_storage.bits_io._BITS_ROWS[doc["_id"]] = doc["value"]
        DB_ENABLED = True
        bits_storage.bits_io._BITS_DB = True
        logging.info("Bits: MongoDB (%s), %d row(s)", store.BITS_COLLECTION, len(bits_storage.bits_io._BITS_ROWS))
    except Exception:
        logging.exception("STORAGE FALLBACK: Bits could not be read from MongoDB; using the Bits JSON file")
        DB_ENABLED = False
        bits_storage.bits_io._BITS_DB = False
        bits_storage.bits_io._BITS_ROWS.clear()


bombgame.configure(
    bot=boot_config.bot,
    load_bits=bits_storage.bits_io._load_bits,
    save_bits=bits_storage.bits_io._save_bits,
    bits_lock=bits_storage.bits_config.bits_lock,
    bits_profile=bits_storage.bits_io._bits_profile,
    make_mention=members_settings_admin.mentions_members.make_mention,
    small_caps=bits_storage.bits_config._small_caps,
    game_gate=lambda chat_id, name: boot_config._game_gate(chat_id, name, False),
    is_admin=members_settings_admin.admin_rights.is_admin,
    owner_id=boot_config.OWNER_ID,
    state_key="bomb_state",
    state_get=store.get,
    state_set=store.set,
)
local_games.configure_store(store.get, store.set)  # game history lives in the store


async def main():
    logging.info("🌸 Mikasa chal padi~")
    log_channel.start()  # warnings and errors go to the log channel from here on
    health_runner = await _start_health_server()
    await _start_storage()  # choose MongoDB or the JSON files, then load every data set
    boot_config._spawn(log_channel.post_event("🌸", "Mikasa is online", [("storage", store.current_backend()), ("status", "ready")]))
    boot_config._load_bot_owner_ids()  # restore delegated bot-owner IDs from disk
    await member_store.start()  # member lists: MongoDB, loaded per chat when used
    boot_config._spawn(member_store.sweep_loop())  # drop idle chats from RAM
    boot_config._release_memory()  # give the startup load's temporary buffers back
    spaces_registry._load_bot_groups()  # groups Mikasa has seen (for /panel)
    boot_config._spawn(mass_actions_members.mass_kick_ban.silent_scan_known_groups())  # quiet member scan
    if mass_actions_members.zombies_members.MTPROTO_USER_SESSION:
        boot_config._spawn(
            spaces_registry._seed_groups_from_user_session()
        )  # backfill groups joined before the registry existed
    broadcast_massmod.shared_state._load_dm_users()  # people who started Mikasa in DM (for /dmcast, /allcast)
    panel_core._load_mod_perms()  # per-mod panel permissions
    bits_storage.chain_settle._load_puzzle_history()  # avoid repeating recent Groq riddles
    members_settings_admin.mentions_members._load_mention_settings()  # restore per-chat clickable-mention toggle
    boot_config._spawn(boot_config._housekeeping_loop())
    open_chains = bits_storage.chain_state._chain_games_open_at_stop()  # read before the refund clears the saved state
    refunded = await bits_storage.chain_state._refund_chain_escrows()
    if refunded:
        logging.warning("Refunded %s unsettled WordChain entry fees on startup", refunded)
    await bits_storage.chain_state._announce_chain_recovery(boot_config.bot, open_chains)
    await hack_game._refund_hack_escrows()  # Hack games are not kept across restarts: stakes go back
    boot_config._spawn(stickers_join_inline.load_stickers())  # fetch sticker pack in background (retries on 502)
    if boot_config.API_ID and boot_config.API_HASH:
        if await mass_actions_members.zombies_members._mtproto_start():
            from bot.games import q_feature  # imported only when MTProto is on; needs Pillow/Telethon

            async def _q_allowed(ev):
                # In private DMs, allow the user to quote a message in their own conversation.
                if getattr(ev, "is_private", False):
                    return True
                sender = await ev.get_sender()
                uid = getattr(sender, "id", None)
                if uid is None:
                    return False
                if boot_config.is_bot_owner_id(uid):
                    return True
                try:
                    return await members_settings_admin.admin_rights.is_admin(int(ev.chat_id), int(uid))
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
                    return False

            q_feature.register(mass_actions_members.zombies_members._mt_client, _q_allowed)
            logging.info("/q quote feature registered (not added to command menu)")
        else:
            logging.warning("/q is disabled because API_ID/API_HASH could not start MTProto")

    chat_party_games.conversation_replies._load_conversation_replies()  # remember which of Mikasa's messages people are replying to
    callbacks_fun_meters.claim._load_claims()  # groups that already claimed their /claim reward
    await bombgame.recover(boot_config.bot)  # refund any Bomb game that was open when the bot last stopped

    # Register command menus in Telegram
    await boot_config.bot.set_my_commands(BOT_COMMANDS_GROUP, scope=BotCommandScopeAllGroupChats())
    await boot_config.bot.set_my_commands(BOT_COMMANDS_PRIVATE, scope=BotCommandScopeAllPrivateChats())
    logging.info("Commands registered in Telegram menu~")

    try:
        me = await boot_config._bot_me()
        if getattr(me, "can_read_all_group_messages", None) is False:
            logging.warning(
                "Group privacy mode is ON: Telegram only delivers replies, "
                "commands and mentions to Mikasa in groups, so plain game "
                "answers are never received. In @BotFather use /setprivacy -> "
                "Disable, then remove and re-add the bot to each group."
            )
    except Exception:
        logging.exception("Could not check group privacy mode")

    # Render stops the service with SIGTERM: cancel polling so the shutdown steps below still run.
    try:
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
    except (NotImplementedError, RuntimeError):
        pass

    try:
        await boot_config.dp.start_polling(boot_config.bot)
    finally:
        await log_channel.post_event("🛑", "Mikasa is shutting down", [("reason", "restart or stop signal")])
        try:
            await _db_flush_now()
        except Exception:
            logging.exception("Could not finish database sync on shutdown")
        if health_runner is not None:
            await health_runner.cleanup()
        refunded = await bits_storage.chain_state._refund_chain_escrows()
        if refunded:
            logging.info("Refunded %s WordChain entry fees on shutdown", refunded)
        await hack_game._refund_hack_escrows()


