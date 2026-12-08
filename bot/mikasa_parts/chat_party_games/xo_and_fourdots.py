"""Tic-tac-toe and Four Dots: commands, joins, moves and help.

Part of bot/mikasa_parts/chat_party_games/ (one of several parts)."""

from pathlib import Path
import html
import secrets

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from .. import boot_config
from .. import style


# ── Quick multiplayer games: Tic-Tac-Toe and 4 Dots ───────────
# One active match of each type per chat. State is intentionally in-memory,
# matching the lightweight nature of these casual group games.
active_xo: dict[int, dict] = {}
active_four: dict[int, dict] = {}


def _game_user_mention(user) -> str:
    label = html.escape(user.full_name or user.username or str(user.id))
    return f'<a href="tg://user?id={user.id}">{label}</a>'


def _xo_board_keyboard(game: dict) -> InlineKeyboardMarkup:
    rows = []
    for r in range(3):
        row = []
        for c in range(3):
            value = game["board"][r * 3 + c]
            extra = {}
            if value == "X":
                extra["style"] = "danger"  # X: red
            elif value == "O":
                extra["style"] = "primary"  # O: blue
            # Empty cells: no style, so they stay the default (transparent) colour
            row.append(
                InlineKeyboardButton(
                    text=value or "·",
                    callback_data=f"xo_move:{game['id']}:{r * 3 + c}",
                    **extra,
                )
            )
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _xo_winner(board: list[str]) -> str | None:
    lines = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))
    for a, b, c in lines:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    return None


@boot_config.dp.message(Command("xo", ignore_mention=False))
async def cmd_xo(message: Message):
    if message.chat.type == "private":
        await message.reply(
            "<blockquote>⭕ ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ɪs ᴍᴀᴅᴇ ꜰᴏʀ ɢʀᴏᴜᴘ ᴍᴀᴛᴄʜᴇs. ᴜsᴇ /xo ɪɴ ᴀ ɢʀᴏᴜᴘ.</blockquote>", parse_mode="HTML"
        )
        return
    if await boot_config._gate_reply(message, "XO", False):
        return
    host = message.from_user
    if not host:
        return
    game = {
        "id": secrets.token_hex(4),
        "host": host.id,
        "host_name": _game_user_mention(host),
        "board": [""] * 9,
        "players": {},
        "turn": "X",
        "chat": message.chat.id,
    }
    active_xo[message.chat.id] = game
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🟢 ᴊᴏɪɴ ᴍᴀᴛᴄʜ", callback_data=f"xo_join:{game['id']}", style="success")]
        ]
    )
    await message.reply(
        f"<blockquote>⭕ <b>{game['host_name']}</b> sᴛᴀʀᴛᴇᴅ ᴀ ᴄʟᴀssɪᴄ ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴍᴀᴛᴄʜ!\n\n┊ ᴛᴀᴘ ᴊᴏɪɴ ᴛᴏ ᴄʜᴀʟʟᴇɴɢᴇ ᴛʜᴇᴍ.\n┊ ᴛᴡᴏ ᴘʟᴀʏᴇʀs · X ᴠs O</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data.startswith("xo_join:"))
async def cb_xo_join(call: CallbackQuery):
    chat_id = call.message.chat.id if call.message else 0
    game = active_xo.get(chat_id)
    uid = call.from_user.id
    if not game or game["id"] != call.data.split(":", 1)[1]:
        await call.answer("This match has ended or expired.", show_alert=True)
        return
    if uid == game["host"]:
        await call.answer("You started this match—wait for an opponent!", show_alert=True)
        return
    if game.get("players", {}).get("O") is not None:
        await call.answer("This match already has two players.", show_alert=True)
        return
    game["players"] = {"X": game["host"], "O": uid}
    game["names"] = {"X": game["host_name"], "O": _game_user_mention(call.from_user)}
    game["turn"] = "X"
    await call.message.edit_text(
        f"<blockquote>⭕ <b>ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ</b>\n\n┊ X: {game['names']['X']}\n┊ O: {game['names']['O']}\n┊ ᴛᴜʀɴ: {game['names']['X']} (X)</blockquote>",
        parse_mode="HTML",
        reply_markup=_xo_board_keyboard(game),
    )
    await call.answer("Match started! X goes first.")


@boot_config.dp.callback_query(F.data.startswith("xo_move:"))
async def cb_xo_move(call: CallbackQuery):
    try:
        _, gid, raw_idx = call.data.split(":")
        idx = int(raw_idx)
    except ValueError:
        await call.answer("Invalid move.", show_alert=True)
        return
    chat_id = call.message.chat.id if call.message else 0
    game = active_xo.get(chat_id)
    if not game or game["id"] != gid:
        await call.answer("This match has ended or expired.", show_alert=True)
        return
    symbol = (
        "X"
        if call.from_user.id == game["players"].get("X")
        else "O"
        if call.from_user.id == game["players"].get("O")
        else None
    )
    if symbol is None:
        await call.answer("You aren't playing in this match.", show_alert=True)
        return
    if symbol != game["turn"]:
        await call.answer("Wait for your turn.", show_alert=True)
        return
    if idx not in range(9) or game["board"][idx]:
        await call.answer("That square is already taken.", show_alert=True)
        return
    game["board"][idx] = symbol
    winner = _xo_winner(game["board"])
    if winner:
        del active_xo[chat_id]
        text = f"<blockquote>🏆 <b>ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴡɪɴɴᴇʀ!</b>\n\n┊ {game['names'][winner]} wins as {winner}!\n┊ ᴡᴇʟʟ ᴘʟᴀʏᴇᴅ!</blockquote>"
        await call.message.edit_text(text, parse_mode="HTML", reply_markup=_xo_board_keyboard(game))
    elif all(game["board"]):
        del active_xo[chat_id]
        await call.message.edit_text(
            "<blockquote>🤝 <b>ᴅʀᴀᴡ!</b>\n┊ ɴᴏ ᴏɴᴇ ᴡɪɴs ᴛʜɪs ʀᴏᴜɴᴅ.</blockquote>",
            parse_mode="HTML",
            reply_markup=_xo_board_keyboard(game),
        )
    else:
        game["turn"] = "O" if symbol == "X" else "X"
        await call.message.edit_text(
            f"<blockquote>⭕ <b>ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ</b>\n\n┊ X: {game['names']['X']}\n┊ O: {game['names']['O']}\n┊ ᴛᴜʀɴ: {game['names'][game['turn']]} ({game['turn']})</blockquote>",
            parse_mode="HTML",
            reply_markup=_xo_board_keyboard(game),
        )
    await call.answer()


def _four_keyboard(game: dict) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text=f"⬇️ {c + 1}", callback_data=f"four_drop:{game['id']}:{c}", style="success")
            for c in range(7)
        ]
    ]
    for r in range(6):
        rows.append(
            [
                InlineKeyboardButton(
                    text=game["board"][r][c] or "·",
                    callback_data=f"four_drop:{game['id']}:{c}",
                    style="primary" if game["board"][r][c] else "success",
                )
                for c in range(7)
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _four_winner(board: list[list[str]], r: int, c: int, token: str) -> bool:
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        count = 1
        for sign in (-1, 1):
            rr, cc = r + dr * sign, c + dc * sign
            while 0 <= rr < 6 and 0 <= cc < 7 and board[rr][cc] == token:
                count += 1
                rr += dr * sign
                cc += dc * sign
        if count >= 4:
            return True
    return False


@boot_config.dp.message(Command("fourdots", "four", "4dots", ignore_mention=False))
async def cmd_fourdots(message: Message):
    if message.chat.type == "private":
        await message.reply(
            "<blockquote>🔴 4 ᴅᴏᴛs ɪs ᴍᴀᴅᴇ ꜰᴏʀ ɢʀᴏᴜᴘ ᴍᴀᴛᴄʜᴇs. ᴜsᴇ /fourdots ɪɴ ᴀ ɢʀᴏᴜᴘ.</blockquote>", parse_mode="HTML"
        )
        return
    if await boot_config._gate_reply(message, "4 Dots", False):
        return
    host = message.from_user
    if not host:
        return
    game = {
        "id": secrets.token_hex(4),
        "host": host.id,
        "host_name": _game_user_mention(host),
        "board": [[""] * 7 for _ in range(6)],
        "chat": message.chat.id,
    }
    active_four[message.chat.id] = game
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🟢 ᴊᴏɪɴ 4 ᴅᴏᴛs", callback_data=f"four_join:{game['id']}", style="success")]
        ]
    )
    await message.reply(
        f"<blockquote>🔴 <b>{game['host_name']}</b> sᴛᴀʀᴛᴇᴅ ᴀ 4 ᴅᴏᴛs ᴍᴀᴛᴄʜ!\n\n┊ ᴄᴏɴɴᴇᴄᴛ ғᴏᴜʀ ᴅᴏᴛs ɪɴ ᴀ ʀᴏᴡ ᴛᴏ ᴡɪɴ.\n┊ ᴛᴀᴘ ᴊᴏɪɴ ᴛᴏ ᴄᴏᴍᴘᴇᴛᴇ.</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data.startswith("four_join:"))
async def cb_four_join(call: CallbackQuery):
    chat_id = call.message.chat.id if call.message else 0
    game = active_four.get(chat_id)
    uid = call.from_user.id
    if not game or game["id"] != call.data.split(":", 1)[1]:
        await call.answer("This match has ended or expired.", show_alert=True)
        return
    if uid == game["host"]:
        await call.answer("You started this match—wait for an opponent!", show_alert=True)
        return
    if game.get("players", {}).get("🟡") is not None:
        await call.answer("This match already has two players.", show_alert=True)
        return
    game["players"] = {"🔴": game["host"], "🟡": uid}
    game["names"] = {"🔴": game["host_name"], "🟡": _game_user_mention(call.from_user)}
    game["turn"] = "🔴"
    await call.message.edit_text(
        f"<blockquote>🔴 <b>4 ᴅᴏᴛs</b>\n\n┊ 🔴 {game['names']['🔴']}\n┊ 🟡 {game['names']['🟡']}\n┊ ᴛᴜʀɴ: {game['names']['🔴']}\n┊ ᴄᴏɴɴᴇᴄᴛ ғᴏᴜʀ ɪɴ ᴀ ʀᴏᴡ!</blockquote>",
        parse_mode="HTML",
        reply_markup=_four_keyboard(game),
    )
    await call.answer("Match started! Red goes first.")


@boot_config.dp.callback_query(F.data.startswith("four_drop:"))
async def cb_four_drop(call: CallbackQuery):
    try:
        _, gid, raw_col = call.data.split(":")
        col = int(raw_col)
    except ValueError:
        await call.answer("Invalid move.", show_alert=True)
        return
    chat_id = call.message.chat.id if call.message else 0
    game = active_four.get(chat_id)
    if not game or game["id"] != gid:
        await call.answer("This match has ended or expired.", show_alert=True)
        return
    token = next((t for t, uid in game.get("players", {}).items() if uid == call.from_user.id), None)
    if token is None:
        await call.answer("You aren't playing in this match.", show_alert=True)
        return
    if token != game["turn"]:
        await call.answer("Wait for your turn.", show_alert=True)
        return
    if col not in range(7):
        await call.answer("Choose a valid column.", show_alert=True)
        return
    row = next((r for r in range(5, -1, -1) if not game["board"][r][col]), None)
    if row is None:
        await call.answer("That column is full.", show_alert=True)
        return
    game["board"][row][col] = token
    if _four_winner(game["board"], row, col, token):
        del active_four[chat_id]
        await call.message.edit_text(
            f"<blockquote>🏆 <b>4 ᴅᴏᴛs ᴡɪɴɴᴇʀ!</b>\n\n┊ {game['names'][token]} connects four {token} dots!\n┊ ᴡᴇʟʟ ᴘʟᴀʏᴇᴅ!</blockquote>",
            parse_mode="HTML",
            reply_markup=_four_keyboard(game),
        )
    elif all(game["board"][0][c] for c in range(7)):
        del active_four[chat_id]
        await call.message.edit_text(
            "<blockquote>🤝 <b>4 ᴅᴏᴛs ᴅʀᴀᴡ!</b>\n┊ ᴛʜᴇ ʙᴏᴀʀᴅ ɪs ғᴜʟʟ.</blockquote>",
            parse_mode="HTML",
            reply_markup=_four_keyboard(game),
        )
    else:
        game["turn"] = "🟡" if token == "🔴" else "🔴"
        await call.message.edit_text(
            f"<blockquote>🔴 <b>4 ᴅᴏᴛs</b>\n\n┊ 🔴 {game['names']['🔴']}\n┊ 🟡 {game['names']['🟡']}\n┊ ᴛᴜʀɴ: {game['names'][game['turn']]} ({game['turn']})</blockquote>",
            parse_mode="HTML",
            reply_markup=_four_keyboard(game),
        )
    await call.answer()


@boot_config.dp.callback_query(F.data == "xo_help")
async def cb_xo_help(call: CallbackQuery):
    # The Entertainment button should start a real lobby, not only show a help popup.
    if not call.message or call.message.chat.type == "private":
        await call.answer("Open Mikasa in a group and tap this button there, or use /xo.", show_alert=True)
        return
    chat_id = call.message.chat.id
    if await boot_config._gate_alert(call, "XO", False):
        return
    host = call.from_user
    game = {
        "id": secrets.token_hex(4),
        "host": host.id,
        "host_name": _game_user_mention(host),
        "board": [""] * 9,
        "players": {},
        "turn": "X",
        "chat": chat_id,
    }
    active_xo[chat_id] = game
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🟢 ᴊᴏɪɴ ᴍᴀᴛᴄʜ", callback_data=f"xo_join:{game['id']}", style="success")]
        ]
    )
    await call.message.answer(
        f"<blockquote>⭕ <b>{game['host_name']}</b> sᴛᴀʀᴛᴇᴅ ᴀ ᴄʟᴀssɪᴄ ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴍᴀᴛᴄʜ!\n\n┊ ᴛᴀᴘ ᴊᴏɪɴ ᴛᴏ ᴄʜᴀʟʟᴇɴɢᴇ ᴛʜᴇᴍ.\n┊ ᴛᴡᴏ ᴘʟᴀʏᴇʀs · X ᴠs O</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer("Tic-Tac-Toe lobby created!")


@boot_config.dp.callback_query(F.data == "four_help")
async def cb_four_help(call: CallbackQuery):
    # The Entertainment button should start a real lobby, not only show a help popup.
    if not call.message or call.message.chat.type == "private":
        await call.answer("Open Mikasa in a group and tap this button there, or use /fourdots.", show_alert=True)
        return
    chat_id = call.message.chat.id
    if await boot_config._gate_alert(call, "4 Dots", False):
        return
    host = call.from_user
    game = {
        "id": secrets.token_hex(4),
        "host": host.id,
        "host_name": _game_user_mention(host),
        "board": [[""] * 7 for _ in range(6)],
        "chat": chat_id,
    }
    active_four[chat_id] = game
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🟢 ᴊᴏɪɴ 4 ᴅᴏᴛs", callback_data=f"four_join:{game['id']}", style="success")]
        ]
    )
    await call.message.answer(
        f"<blockquote>🔴 <b>{game['host_name']}</b> sᴛᴀʀᴛᴇᴅ ᴀ 4 ᴅᴏᴛs ᴍᴀᴛᴄʜ!\n\n┊ ᴄᴏɴɴᴇᴄᴛ ғᴏᴜʀ ᴅᴏᴛs ɪɴ ᴀ ʀᴏᴡ ᴛᴏ ᴡɪɴ.\n┊ ᴛᴀᴘ ᴊᴏɪɴ ᴛᴏ ᴄᴏᴍᴘᴇᴛᴇ.</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer("4 Dots lobby created!")


# ── Quick utility commands ────────────────────────────────────


@boot_config.dp.message(Command("chess", ignore_mention=False))
async def cmd_chess_guide(message: Message):
    """Send the concise chess launch card and website button."""
    url = "https://t.me/Ig_MikasaBot/Chess"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="♟ ᴘʟᴀʏ ᴍɪᴋᴀꜱᴀ ᴄʜᴇꜱꜱ", url=url, style=style.CHESS_BUTTON_STYLE)]]
    )
    # Use the dedicated chess artwork supplied for this command.
    photo = FSInputFile(Path(boot_config.BOT_DIR) / "assets" / "chess_mikasa.jpg")
    await message.reply_photo(
        photo=photo,
        caption=style.blockquote(
            style.game_card(
                "♟ ᴍɪᴋᴀꜱᴀ ᴄʜᴇꜱꜱ",
                list(style.CHESS_LINES),
                "ᴛᴀᴘ ᴛʜᴇ ʙᴜᴛᴛᴏɴ ᴛᴏ ᴏᴘᴇɴ ᴛʜᴇ ᴡᴇʙꜱɪᴛᴇ. ♟",
            )
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )
