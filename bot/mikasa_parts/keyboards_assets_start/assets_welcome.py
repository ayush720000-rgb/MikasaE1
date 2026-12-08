"""Image and video assets, and join and group welcome messages.

Part of bot/mikasa_parts/keyboards_assets_start/ (one of several parts)."""

from pathlib import Path
import html
import random

from aiogram.types import FSInputFile

from .. import boot_config
from . import keyboards


WELCOME_VIDEO = keyboards._BASE / "welcome" / "welcome.mp4"  # the only welcome GIF
WELCOME_VIDEOS: list[Path] = [WELCOME_VIDEO] if WELCOME_VIDEO.exists() else []
COUPLE_IMAGES: list[Path] = sorted(keyboards._BASE.glob("couple/couple_*.jpeg"))
HELP_IMAGE = keyboards._BASE / "help" / "commands.jpg"
LEADERBOARD_IMAGE = keyboards._BASE / "leaderboard.jpg"
GAME_IMAGE = keyboards.SECTION_IMAGES / "game.jpg"
ENTERTAINMENT_IMAGE = keyboards.SECTION_IMAGES / "entertainment.jpg"
SETTINGS_IMAGE = keyboards.SECTION_IMAGES / "settings.jpg"
ECONOMY_IMAGE = keyboards.SECTION_IMAGES / "economy.jpg"
SHOP_IMAGE = keyboards.SECTION_IMAGES / "shop.jpg"

# Join welcomes (restored from the second zip). {name} = the new member's clickable name,
# {chatname} = the group's name in bold.
NEW_MEMBER_WELCOMES = (
    "𓆩♡𓆪 𝑯𝒖𝒊𝒊 {name}, welcome to <b>{chatname}</b> ✨",
    "꧁🌷꧂ ʜᴜɪɪ {name} — ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ <b>{chatname}</b> 💗",
    "୨୧ 𝓗𝓾𝓲𝓲 {name}! Welcome to <b>{chatname}</b> 🦋",
    "♡‧₊˚ 𝑯𝒖𝒊𝒊 {name}, welcome to <b>{chatname}</b> 🌙",
    "𓆩♡𓆪 𝑯𝒖𝒊𝒊 {name}, welcome to <b>{chatname}</b> ✨",
)

BOT_ADDED_WELCOME = (
    "✨ <b>ᴍɪᴋᴀꜱᴀ ɪꜱ ʜᴇʀᴇ!</b> ✨\n\n"
    "Hello, everyone! 💗\n\n"
    "<blockquote>I'm Mikasa, your group's companion for games, useful tools and moderation. 🛡️</blockquote>\n\n"
    "<blockquote>╭━━━━━━━━━━━━━━━━━━╮\n"
    "┊ 💬 Chat with me anytime\n"
    "┊ 🎮 Explore games with <code>/games</code>\n"
    "┊ 🛡️ Use group moderation tools\n"
    "┊ 📚 See commands with <code>/help</code>\n"
    "╰━━━━━━━━━━━━━━━━━━╯</blockquote>"
)

# Last-used trackers — prevent immediate repeat per user/chat
_last_welcome: dict[int, int] = {}
_last_couple: dict[int, int] = {}
_last_start_card: dict[int, int] = {}


def _pick_no_repeat(
    pool: list,
    last_map: dict,
    key: int,
    weights: list[int] | None = None,
) -> int:
    """Pick a random index, avoiding the last used one."""
    last = last_map.get(key, -1)
    choices = [i for i in range(len(pool)) if i != last]
    if not choices:
        choices = list(range(len(pool)))
    idx = (
        random.choice(choices)
        if weights is None
        else random.choices(choices, weights=[weights[i] for i in choices], k=1)[0]
    )
    last_map[key] = idx
    return idx


async def send_group_welcome(chat_id: int, text: str) -> None:
    """Group intro: the welcome video with the text as its caption (text only if the video is missing)."""
    if WELCOME_VIDEO.exists():
        await boot_config.bot.send_animation(
            chat_id, animation=FSInputFile(str(WELCOME_VIDEO)), caption=text, parse_mode="HTML"
        )
        return
    await boot_config.bot.send_message(chat_id, text, parse_mode="HTML")


async def send_join_welcome(chat_id: int, name_mention: str, chat_title: str) -> None:
    """A cute text welcome for a new member, with the group's name in small caps."""
    idx = _pick_no_repeat(NEW_MEMBER_WELCOMES, _last_welcome, chat_id)
    chat_name = html.escape(chat_title or "this group")
    text = NEW_MEMBER_WELCOMES[idx].replace("{name}", name_mention).replace("{chatname}", chat_name)
    await boot_config.bot.send_message(chat_id, text, parse_mode="HTML")
