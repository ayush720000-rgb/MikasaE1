"""Economy menu, action helpers and paging.

Part of bot/mikasa_parts/economy_chain_actions/ (one of several parts)."""

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from .. import boot_config
from .. import bits_storage
from .. import keyboards_assets_start


def _format_remaining(seconds: float) -> str:
    total_minutes = max(1, int((seconds + 59) // 60))
    hours, minutes = divmod(total_minutes, 60)
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"


ECON_MENU_TEXT = (
    "💰 <b>ᴇᴄᴏɴᴏᴍʏ</b>\n"
    "━━━━━━━━━━━━━━━\n\n"
    "Click on buttons below to know about economy commands\n\n"
    "💣 <b>Bomb Game</b> — bet bits with <code>/bomb &lt;bits&gt;</code>, winner takes all (see 🎮 Games)"
)


def economy_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 Balance", callback_data="econ:balance", style="success"),
                InlineKeyboardButton(text="🛍 Shop", callback_data="econ:shop", style="success"),
            ],
            [
                InlineKeyboardButton(text="🏆 Leaderboard", callback_data="econ:leaderboard", style="success"),
                InlineKeyboardButton(text="🎮 Games", callback_data="games_guide", style="success"),
            ],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="back_home", style="primary")],
        ]
    )


def _econ_cmd(bullet: str, usage: str, *lines: str) -> str:
    body = "\n".join(f"┊ {line}" for line in lines)
    return f"<blockquote>{bullet} {usage}\n{body}</blockquote>"


def economy_page_text(page: str) -> str:
    sc = bits_storage.bits_config._small_caps
    if page == "balance":
        return (
            f"💰 <b>Balance</b>\n<b>{sc('your wallet and profile')}</b>\n\n"
            "$Bits is Mikasa's virtual currency. Earn it from daily rewards, games and player actions.\n\n"
            + _econ_cmd("◆", "<code>/bal</code>", "View your Bits, life and protection status.")
            + "\n\n"
            + _econ_cmd("◆", "<code>/stats</code>", "Your profile, wins and ranks.")
            + "\n\n"
            + _econ_cmd("◆", "<code>/daily</code>", "Claim 1,000 Bits every 24 hours.")
            + "\n\n"
            + _econ_cmd(
                "◆", "<code>/give 10</code>", "Reply to or mention a player to send $Bits.", "A 10% tax applies."
            )
            + "\n\n"
            + _econ_cmd(
                "◆", "<code>/detail</code> • <code>/id</code>", "Name and username history • get a user or chat ID."
            )
            + "\n\n"
            f"<b>⚔️ {sc('player actions')}</b>\n\n"
            + _econ_cmd("▪", "<code>/kill</code>", "Reply to or mention a player; earn $100–$500.", "No cooldown.")
            + "\n\n"
            + _econ_cmd(
                "▪",
                "<code>/steal</code> • <code>/steal 100</code> • <code>/rob</code>",
                "Reply to or mention a player. 50% success; 10% tax on the payout.",
                "Without an amount, the bot picks one within the target's balance.",
                "Mikasa must be a group admin to verify membership.",
            )
            + "\n\n"
            + _econ_cmd(
                "▪",
                "<code>/revive</code>",
                "Reply to revive another player, or use it alone to revive yourself.",
                "Costs $500.",
            )
        )
    if page == "shop":
        items = "\n".join(
            f"┊ {item['emoji']} <b>{key.capitalize()}</b> — <code>{item['price']} $Bits</code>"
            for key, item in bits_storage.bits_config.SHOP_ITEMS.items()
        )
        return (
            f"🛍 <b>Shop</b>\n<b>{sc('spend your bits')}</b>\n\n"
            + _econ_cmd("◆", "<code>/shop</code>", "Browse every item with its price and description.")
            + "\n\n"
            + _econ_cmd("◆", "<code>/buy rose</code>", "Buy an item by name using your $Bits.")
            + "\n\n"
            + _econ_cmd("◆", "<code>/inventory</code>", "See the items you own.")
            + "\n\n"
            + _econ_cmd(
                "◆",
                "<code>/gift rose</code> • <code>/gift rose 2</code>",
                "Reply to or mention a player to send an item you own (or several).",
            )
            + "\n\n"
            + _econ_cmd("◆", "<code>/protect</code>", "Buy a 2-hour shield for $200.", "Blocks kill and steal.")
            + "\n\n"
            f"<b>🏷 {sc('items for sale')}</b>\n<blockquote>{items}</blockquote>"
        )
    if page == "leaderboard":
        return (
            f"🏆 <b>Leaderboard</b>\n<b>{sc('see who leads')}</b>\n\n"
            + _econ_cmd(
                "◆",
                "<code>/leaderboard</code>",
                "Open the Money, Kills, XP and Points rankings.",
                "Switch board and Global / Group with the buttons.",
            )
            + "\n\n"
            + _econ_cmd(
                "◆",
                "Where ranks come from",
                "Money: your $Bits balance.",
                "Kills: players you have defeated.",
                "XP: level from economy actions and games.",
                "Points: +2 for every correct game answer.",
            )
        )
    raise ValueError(page)


def economy_page_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="econ:menu", style="primary")]]
    )


@boot_config.dp.message(Command("economy", ignore_mention=False))
async def cmd_economy(message: Message):
    sent = await message.reply_photo(
        photo=FSInputFile(str(keyboards_assets_start.assets_welcome.ECONOMY_IMAGE)),
        caption=ECON_MENU_TEXT,
        parse_mode="HTML",
        reply_markup=keyboards_assets_start.keyboards._strip_home_back(economy_menu_keyboard()),
    )
    boot_config.register_command_menu(
        message,
        sent,
        "economy",
        parent="home",
        root_parent="home",
        cmd_origin="economy",
    )


@boot_config.dp.callback_query(F.data.startswith("econ:"))
async def cb_economy_page(call: CallbackQuery):
    page = (call.data or "").split(":", 1)[-1]
    if call.message is None:
        return await call.answer()
    if page == "menu":
        await keyboards_assets_start.keyboards.edit_msg(
            call,
            ECON_MENU_TEXT,
            economy_menu_keyboard(),
            photo=keyboards_assets_start.assets_welcome.ECONOMY_IMAGE,
        )
    elif page in {"balance", "shop", "leaderboard"}:
        await keyboards_assets_start.keyboards.edit_msg(
            call,
            economy_page_text(page),
            economy_page_keyboard(),
            photo=(
                keyboards_assets_start.assets_welcome.LEADERBOARD_IMAGE
                if page == "leaderboard"
                else keyboards_assets_start.assets_welcome.SHOP_IMAGE
                if page == "shop"
                else keyboards_assets_start.assets_welcome.ECONOMY_IMAGE
            ),
        )
    return await call.answer()
