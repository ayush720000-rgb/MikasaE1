"""Games menu, guide texts and the scramble menu.

Part of bot/mikasa_parts/games_menu_hush/ (one of several parts)."""

from pathlib import Path
from typing import Any
import html
import json
import logging

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
import aiohttp

from .. import boot_config
from .. import premium_emoji
from .. import style
from .. import bits_storage
from .. import keyboards_assets_start
from .. import scramble_wordseek
from ..lazy import LazyModule

chat_party_games = LazyModule("bot.mikasa_parts", "chat_party_games")


# ── /games command ───────────────────────────────────────────


def games_guide_text() -> str:
    return "<blockquote>🎮 <b>Mikasa Games</b> · pick a game guide below</blockquote>"


def games_guide_keyboard(back_callback: str = "back_home") -> InlineKeyboardMarkup:
    """Fallback photo menu: the same games as the message menu, 3 per row."""
    rows = [
        [
            InlineKeyboardButton(text=label, callback_data=f"game_guide:{key}", style="success")
            for label, key in GAMES_MENU_ITEMS[i : i + GAMES_ROW_SIZE]
        ]
        for i in range(0, len(GAMES_MENU_ITEMS), GAMES_ROW_SIZE)
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data=back_callback, style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ── /games in-message buttons (Rich Message, Bot API 10.3) ──────────────────
GAMES_MENU_ITEMS = (
    ("🔤 Word Scramble", "scramble"),
    ("🧠 WordChain", "atlas"),
    ("💣 Bomb Game", "bomb"),
    ("🎭 Emoji Guesser", "emoji"),
    ("🎰 Gamble", "dart"),
    ("🧩 AI Puzzle", "puzzle"),
    ("🤫 WordHush", "hush"),
    ("🔤 WordSeek", "wordseek"),
    ("⌨️ Rapid Typing", "rapidtyping"),
    ("🗣️ WordDescriber", "describe"),
    ("🎲 Ludo", "ludo"),
    ("♟ Chess", "chess"),
    ("⭕ Tic-Tac-Toe", "xo"),
    ("🔴 4 Dots", "fourdots"),
    ("🛸 Hack", "hack"),
    ("🃏 UNO", "uno"),
)
GAMES_PER_PAGE = 4  # 2 rows of 2
GAMES_ROW_SIZE = 2


def _games_buttons_html(page: int, back_cb: str | None) -> str:
    """Green game buttons inside the message: 3 rows of 3 per page; PREV / NEXT / Back in blue."""
    pages = (len(GAMES_MENU_ITEMS) + GAMES_PER_PAGE - 1) // GAMES_PER_PAGE
    page = max(0, min(page, pages - 1))
    items = GAMES_MENU_ITEMS[page * GAMES_PER_PAGE : (page + 1) * GAMES_PER_PAGE]
    out = []
    for i in range(0, len(items), GAMES_ROW_SIZE):
        row = "".join(
            f'<tg-button type="callback_data" data="game_guide:{key}" style="success">{html.escape(label)}</tg-button>'
            for label, key in items[i : i + GAMES_ROW_SIZE]
        )
        out.append(f"<tg-button-row>{row}</tg-button-row>")
    flag = "1" if back_cb else "0"
    nav = []
    if page > 0:
        nav.append(f'<tg-button type="callback_data" data="gpage:{page - 1}:{flag}" style="primary">◀ PREV</tg-button>')
    if page < pages - 1:
        nav.append(f'<tg-button type="callback_data" data="gpage:{page + 1}:{flag}" style="primary">NEXT ▶</tg-button>')
    if back_cb:
        nav.append(f'<tg-button type="callback_data" data="{html.escape(back_cb)}" style="primary">⬅️ Back</tg-button>')
    if nav:
        out.append(f"<tg-button-row>{''.join(nav)}</tg-button-row>")
    return "\n" + "\n".join(out)


def _game_guide_kb(game: str, back_cb: str = "games_guide") -> InlineKeyboardMarkup:
    """Launch button (ludo/chess/uno) in its colour, then Back."""
    launch = {
        "ludo": ("🎲 ᴏᴘᴇɴ ʟᴜᴅᴏ", "https://t.me/Ig_MikasaBot/ludo", style.LUDO_BUTTON_STYLE),
        "chess": ("♟ ᴏᴘᴇɴ ᴄʜᴇss", "https://t.me/Ig_MikasaBot/Chess", style.CHESS_BUTTON_STYLE),
        "uno": (
            "➕ ᴀᴅᴅ ᴜɴᴏ ʙᴏᴛ",
            f"https://t.me/{chat_party_games.uno_and_ludo.UNO_BOT_USERNAME}?startgroup=new",
            "success",
        ),
    }.get(game)
    rows = []
    if launch:
        label, url, colour = launch
        rows.append([InlineKeyboardButton(text=label, url=url, style=colour)])
    rows.append([InlineKeyboardButton(text="⬅️ Back" if launch else "⬅️ Back to Games", callback_data=back_cb, style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def _find_file_id(obj) -> str | None:
    """Return the (largest) photo file_id found anywhere inside a Telegram API result."""
    if isinstance(obj, dict):
        if isinstance(obj.get("file_id"), str):
            return obj["file_id"]
        for value in obj.values():
            found = _find_file_id(value)
            if found:
                return found
    elif isinstance(obj, list):
        for value in reversed(obj):  # PhotoSize lists end with the largest size
            found = _find_file_id(value)
            if found:
                return found
    return None


async def _telegram_api_multipart(method: str, payload: dict[str, Any], files: dict[str, Path]) -> dict[str, Any]:
    """Like _telegram_api, but uploads local files referenced as attach://<name>. Premium emoji added where it applies."""

    async def post(name: str, body: dict[str, Any]) -> dict[str, Any]:
        return await _post_multipart(name, body, files)

    return await premium_emoji.send_raw(post, method, payload)


async def _post_multipart(method: str, payload: dict[str, Any], files: dict[str, Path]) -> dict[str, Any]:
    form = aiohttp.FormData()
    for key, value in payload.items():
        form.add_field(key, json.dumps(value) if isinstance(value, (dict, list)) else str(value))
    for name, path in files.items():
        form.add_field(name, path.read_bytes(), filename=path.name, content_type="image/png")
    url = f"https://api.telegram.org/bot{boot_config.BOT_TOKEN}/{method}"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        async with session.post(url, data=form) as response:
            data = await response.json(content_type=None)
    if not data.get("ok"):
        raise RuntimeError(
            f"Telegram {method} failed ({data.get('error_code')}): {data.get('description', 'unknown error')}"
        )
    result = data.get("result")
    return result if isinstance(result, dict) else {"result": result}


_GAMES_IMAGE_FILE_ID: str | None = None  # Telegram file_id of the games image, cached after the first upload


async def _games_rich_call(method: str, base: dict[str, Any], body_html: str) -> dict[str, Any]:
    """Send/edit a rich message that carries the /games banner image above the text and buttons."""
    global _GAMES_IMAGE_FILE_ID
    html_text = '<img src="tg://photo?id=gamesimg"/>' + body_html

    async def attempt(use_file_id: bool) -> dict[str, Any]:
        media_ref = _GAMES_IMAGE_FILE_ID if use_file_id else "attach://gamesimg"
        payload = dict(base)
        payload["rich_message"] = {
            "html": html_text,
            "media": [{"id": "gamesimg", "media": {"type": "photo", "media": media_ref}}],
        }
        if use_file_id:
            return await boot_config._telegram_api(method, payload)
        return await _telegram_api_multipart(
            method, payload, {"gamesimg": keyboards_assets_start.assets_welcome.GAME_IMAGE}
        )

    if _GAMES_IMAGE_FILE_ID:
        try:
            result = await attempt(True)
        except Exception:
            logging.warning("games image file_id rejected; re-uploading", exc_info=True)
            _GAMES_IMAGE_FILE_ID = None
            result = await attempt(False)
    else:
        result = await attempt(False)
    file_id = _find_file_id(result)
    if file_id:
        _GAMES_IMAGE_FILE_ID = file_id
    return result


def _guide_head(inner: str) -> str:
    """Title block of a guide: plain lines, followed by a blank line."""
    return inner + "\n\n"


def _guide_cmd(bullet: str, usage: str, *lines: str) -> str:
    """One command: the usage line, then each detail line indented with ┊."""
    return "\n".join([f"{bullet} {usage}", *(f"┊ {line}" for line in lines)])


def game_guide_text(game: str) -> str:
    sc = bits_storage.bits_config._small_caps
    foot = _guide_head("━━━━━━━━━━━━━━━━━━\n\n✦ Choose your game and have fun!").rstrip()
    guides = {
        "describe": (
            _guide_head(f"🗣️ <b>WordDescriber</b>\n<b>{sc('describe it, don’t say it')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/describe</code>",
                "Start WordDescriber in a group with a randomly selected secret word.",
                "Describe the secret word without saying it; no automated hints are given.",
                "Anyone else can guess the hidden word. The winner gets first claim on the next describing turn for 5 seconds.",
                "✍️ Custom Word opens Mikasa’s DM so you can submit your own word.",
                "👀 See Word reveals the word; 🔄 Change generates another; 🚪 Quit ends the game.",
            )
            + "\n\n"
            + foot
        ),
        "scramble": (
            _guide_head(f"🔤 <b>Word Scramble</b>\n<b>{sc('unscramble the letters')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/scramble</code>",
                "Start a game and pick difficulty and rounds.",
                "Goal: unscramble letters to discover a hidden word.",
            )
            + "\n\n"
            + _guide_cmd("◆", "Type the word", "Send the correct spelling as plain text to win the round.")
            + "\n\n"
            + _guide_cmd(
                "◆",
                "<code>/hint</code> • 💡 Hint button",
                f"Costs {scramble_wordseek.scramble_game.SCRAMBLE_HINT_COST} $Bits, only after you confirm.",
                "One letter is revealed privately to you.",
            )
            + "\n\n"
            + _guide_cmd("◆", "<code>/stop</code>", "An admin can stop the game any time.")
            + "\n\n"
            + foot
        ),
        "bomb": (
            _guide_head(f"💣 <b>Bomb Game</b>\n<b>{sc('pass it or get blown up')}</b>")
            + _guide_cmd(
                "➤", "<code>/bomb &lt;bits&gt;</code>", "Open a lobby with an entry fee. Any group member can join."
            )
            + "\n\n"
            + _guide_cmd(
                "➤",
                "<code>/join</code> • <code>/join &lt;bits&gt;</code>",
                "Join the lobby. The fee must match the lobby's entry fee.",
            )
            + "\n\n"
            + _guide_cmd("➤", "<code>/pass</code>", "Holding the bomb? Pass it to a random player still alive.")
            + "\n\n"
            + _guide_cmd(
                "➤",
                "Rules",
                "A hidden fuse blows up the bomb holder every round.",
                "The last player alive wins the whole pot.",
                f"Pressing <code>/pass</code> {boot_config.BOMB_SPAM_LIMIT} times in a row without the bomb gets you kicked out (fee forfeited).",
            )
            + "\n\n"
            + _guide_cmd("➤", "<code>/stop</code>", "Admins cancel the game and every entry fee is refunded.")
            + "\n\n"
            + foot
        ),
        "atlas": (
            _guide_head(f"🧠 <b>WordChain</b>\n<b>{sc('link words together')}</b>")
            + _guide_cmd(
                "➤",
                "<code>/chain &lt;bits&gt;</code> • <code>/chainhard &lt;bits&gt;</code>",
                "Open a lobby with an entry fee (classic or Hard).",
                "Lobby lasts 60s with 30s and 15s countdowns.",
            )
            + "\n\n"
            + _guide_cmd(
                "➤",
                "<code>/join</code> • <code>/forcestart</code> • <code>/flee</code>",
                "Join and pay the fee • start early with 2+ players • leave or forfeit.",
            )
            + "\n\n"
            + _guide_cmd(
                "➤",
                "Your turn",
                "Send one word as plain text; it must start with the last letter of the previous word.",
                "You get 40s (shrinks every 5 rounds, min 15s).",
                "Invalid or repeated words don't end your turn.",
            )
            + "\n\n"
            + _guide_cmd(
                "➤", "Word length", "Easy starts at 3 letters, Hard at 10.", "Length rises every 3 valid answers."
            )
            + "\n\n"
            + _guide_cmd("➤", "<code>/stop</code>", "Stop the game (fees refunded).")
            + "\n\n"
            + foot
        ),
        "emoji": (
            _guide_head(f"🎭 <b>Emoji Guesser</b>\n<b>{sc('decode the emojis')}</b>")
            + _guide_cmd(
                "▪",
                "<code>/emojiguess</code>",
                "Choose a difficulty, category and number of rounds.",
                "Goal: guess the word from emoji clues.",
            )
            + "\n\n"
            + _guide_cmd("▪", "Guess", "Send your answer as plain text before time runs out.")
            + "\n\n"
            + _guide_cmd("▪", "💡 Hint button", "Costs $Bits after confirmation; the letter is shown privately.")
            + "\n\n"
            + _guide_cmd(
                "▪",
                "<code>/skip</code> • <code>/end</code> • <code>/stop</code>",
                "Skip the round • end the game • stop everything.",
                "Starter or admins only.",
            )
            + "\n\n"
            + foot
        ),
        "dart": (
            _guide_head(f"🎰 <b>Gamble</b>\n<b>{sc('test your luck')}</b>")
            + _guide_cmd(
                "✦",
                "<code>/dart &lt;amount&gt;</code> (e.g. <code>/dart 10</code>)",
                "Hit 4–6 for 2×; 1–3 (outer rings/miss) lose your bet.",
            )
            + "\n\n"
            + _guide_cmd(
                "✦",
                "<code>/dice &lt;bits&gt; &lt;e|o&gt;</code> (e.g. <code>/dice 10 e</code>)",
                "Rolls immediately. Use e for even or o for odd.",
                "A right call doubles your bet; a wrong one loses it.",
            )
            + "\n\n"
            + _guide_cmd(
                "✦", "<code>/card &lt;bet&gt;</code>", "Play Hilu: guess whether the next card is higher or lower."
            )
            + "\n\n"
            + _guide_cmd(
                "✦", "<code>/slot &lt;bet&gt;</code>", "Hit the jackpot to win 2× your bet; otherwise lose your bet."
            )
            + "\n\n"
            + _guide_cmd("✦", "<code>/basket &lt;bet&gt;</code>", "Make the shot to win 2× your bet; a miss loses it.")
            + "\n\n"
            + _guide_cmd(
                "✦",
                "<code>/bowling &lt;bet&gt;</code>",
                "Roll a strike (6) to win 3× your bet; anything else loses it.",
            )
            + "\n\n"
            + _guide_cmd("✦", "<code>/football &lt;bet&gt;</code>", "Score a goal to win 2× your bet; a miss loses it.")
            + "\n\n"
            + _guide_cmd("✦", "Tip", "Only bet what you can afford; your balance updates instantly.")
            + "\n\n"
            + foot
        ),
        "hush": (
            _guide_head(f"🤫 <b>{sc('WordHush')}</b>\n<b>{sc('guess from clues')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/hush</code>",
                "Start a secret-word round with clues and masked letters.",
                f"Correct answer awards {HUSH_REWARD} Bits and records a win.",
            )
            + "\n\n"
            + _guide_cmd(
                "◆",
                "💡 Hint button or <code>/hint</code>",
                f"Request a private letter reveal for {HUSH_HINT_COST} Bits; confirm before paying.",
            )
            + "\n\n"
            + _guide_cmd(
                "◆",
                "🔎 Clue • <code>/stop</code>",
                "Clue adds another hint line (up to 15). The starter or an admin can stop the round with /stop.",
            )
            + "\n\n"
            + foot
        ),
        "rapidtyping": (
            _guide_head(f"⌨️ <b>{sc('Rapid Typing')}</b>\n<b>{sc('type fast and accurately')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/rapidtyping</code>",
                "Choose Easy, Medium, or Hard, then choose rounds or Custom.",
                "Type each sentence exactly; the fastest correct player wins the round.",
                "Each round winner earns 100 Bits.",
            )
            + "\n\n"
            + foot
        ),
        "wordseek": (
            _guide_head(f"🔤 <b>{sc('WordSeek')}</b>\n<b>{sc('guess the hidden word')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/new</code> • <code>/wordseek</code>",
                f"Guess the hidden five-letter English word in 10 minutes, with up to {scramble_wordseek.wordseek_game.WORDSEEK_MAX_GUESSES} guesses.",
                "Only valid five-letter English words count; the board keeps every previous guess.",
                "🟩 right spot • 🟨 wrong spot • 🟥 absent letter.",
                f"Correct guess awards 100 Bits; hints cost {scramble_wordseek.wordseek_game.WORDSEEK_HINT_COST} Bits after confirmation.",
            )
            + "\n\n"
            + foot
        ),
        "puzzle": (
            _guide_head(f"🧩 <b>AI Puzzle</b>\n<b>{sc('ai-made riddles')}</b>")
            + _guide_cmd(
                "❖",
                "<code>/puzzle</code>",
                "Get an AI-generated riddle with a spoiler-hidden answer.",
                "Goal: solve it before revealing the answer.",
            )
            + "\n\n"
            + _guide_cmd("❖", "Reveal", "Tap the spoiler to check the answer and any reward.")
            + "\n\n"
            + foot
        ),
        "ludo": (
            _guide_head(f"🎲 <b>{sc('ludo')}</b>\n<b>{sc('classic board game')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/ludo</code>",
                "Open Mikasa's Ludo mini-app inside Telegram.",
                "Race all four tokens from start to finish.",
                "Roll dice, block rivals, and reach home first.",
                "🎲 Supports 2–4 players.",
            )
            + "\n\n"
            + foot
        ),
        "chess": (
            _guide_head(f"♟ <b>{sc('chess')}</b>\n<b>{sc('classic strategy game')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/chess</code>",
                "Opens the Mikasa Chess web app.",
                "Create or join a lobby and challenge a friend.",
                "Can also play against the chess bot.",
                "♟ Full standard chess rules apply.",
            )
            + "\n\n"
            + foot
        ),
        "uno": (
            _guide_head(f"🃏 <b>{sc('uno')}</b>\n<b>{sc('play with friends')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/uno</code>",
                "Mikasa sends the UNO card with a start button.",
                "Add my sister @UNO_MikasaBot to your group first.",
                "Tap start, then send <code>/new</code> to begin.",
            )
            + "\n\n"
            + foot
        ),
        "xo": (
            _guide_head(f"⭕ <b>{sc('tic-tac-toe')}</b>\n<b>{sc('x vs o — three in a row')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/xo</code>",
                "Challenge another player to Tic-Tac-Toe.",
                "Two players: X and O — take turns on a 3×3 grid.",
                "First to line up three in a row wins.",
                "Tap the board to place your mark.",
            )
            + "\n\n"
            + foot
        ),
        "hack": (
            _guide_head(f"🛸 <b>Hack</b>\n<b>{sc('guess the secret number')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/hack &lt;digits&gt;</code>",
                "Start a game with a 3 to 6 digit secret, e.g. /hack 5. More digits, bigger reward.",
                "Mikasa pays the reward. No join needed.",
            )
            + "\n\n"
            + _guide_cmd(
                "▪",
                "<code>/g &lt;number&gt;</code>",
                "Anyone can guess. Too low or too high narrows the range.",
                "The first correct guess wins the reward.",
            )
            + "\n\n"
            + _guide_cmd("❖", "<code>/end</code>", "Host only. Cancels the game and refunds the reward.")
            + "\n\n"
            + foot
        ),
        "fourdots": (
            _guide_head(f"🔴 <b>{sc('4 dots')}</b>\n<b>{sc('connect four in a row')}</b>")
            + _guide_cmd(
                "◆",
                "<code>/fourdots</code>",
                "Drop coloured dots into a 7×6 grid.",
                "Two players: 🔴 vs 🟡 — alternate turns.",
                "First to connect four dots in a row wins.",
                "Horizontal, vertical, or diagonal counts.",
            )
            + "\n\n"
            + foot
        ),
    }
    try:
        body = guides[game].rstrip()
    except KeyError as error:
        raise ValueError(f"Unknown game guide: {game}") from error
    return f"<blockquote>{body}</blockquote>"


def game_guide_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ Back to Games",
                    callback_data="games_guide",
                    style="primary",
                )
            ]
        ]
    )


@boot_config.dp.message(Command("games", ignore_mention=False))
async def cmd_games(message: Message):
    try:
        raw = await _games_rich_call(
            "sendRichMessage",
            {"chat_id": message.chat.id, "reply_parameters": {"message_id": message.message_id}},
            games_guide_text() + _games_buttons_html(0, None),
        )
        sent = Message.model_validate(raw)
    except Exception:
        logging.exception("/games rich message with image failed; using photo menu fallback")
        sent = await message.reply_photo(
            photo=FSInputFile(str(keyboards_assets_start.assets_welcome.GAME_IMAGE)),
            caption=games_guide_text(),
            parse_mode="HTML",
            reply_markup=keyboards_assets_start.keyboards._strip_home_back(games_guide_keyboard()),
        )
    boot_config.register_command_menu(
        message,
        sent,
        "games",
        parent="home",
        root_parent="home",
        cmd_origin="games",
    )


@boot_config.dp.callback_query(F.data == "games_guide")
async def cb_games_guide(call: CallbackQuery):
    back = None if boot_config.command_menu_is_root(call) else boot_config.navigation_back_callback(call, "back_home")
    try:
        await _games_rich_call(
            "editMessageText",
            {"chat_id": call.message.chat.id, "message_id": call.message.message_id},
            games_guide_text() + _games_buttons_html(0, back),
        )
    except Exception:
        logging.warning("games menu rich edit failed; using photo fallback", exc_info=True)
        kb = (
            games_guide_keyboard(back)
            if back
            else keyboards_assets_start.keyboards._strip_home_back(games_guide_keyboard("back_home"))
        )
        await keyboards_assets_start.keyboards.edit_msg(
            call, games_guide_text(), kb, photo=keyboards_assets_start.assets_welcome.GAME_IMAGE
        )
    await call.answer()


@boot_config.dp.callback_query(F.data.startswith("gpage:"))
async def cb_games_page(call: CallbackQuery):
    try:
        _, raw_page, flag = call.data.split(":")
        page = int(raw_page)
    except ValueError:
        return await call.answer()
    back = boot_config.navigation_back_callback(call, "back_home") if flag == "1" else None
    try:
        await _games_rich_call(
            "editMessageText",
            {"chat_id": call.message.chat.id, "message_id": call.message.message_id},
            games_guide_text() + _games_buttons_html(page, back),
        )
    except Exception:
        logging.warning("games page rich edit failed", exc_info=True)
    await call.answer()


@boot_config.dp.callback_query(F.data.startswith("game_guide:"))
async def cb_game_guide(call: CallbackQuery):
    if not call.data:
        return await call.answer("Choose a game guide.", show_alert=True)
    game = call.data.partition(":")[2]
    try:
        text = game_guide_text(game)
    except ValueError:
        return await call.answer("That game guide is not available.", show_alert=True)
    await keyboards_assets_start.keyboards.edit_msg(
        call, text, _game_guide_kb(game), photo=keyboards_assets_start.assets_welcome.GAME_IMAGE
    )
    await call.answer()


# ── Word Scramble setup: /scramble or inline menu ─────────────


def _scramble_menu_text() -> str:
    return (
        "<blockquote>🔤 <b>ᴡᴏʀᴅ ꜱᴄʀᴀᴍʙʟᴇ</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Unscramble each word and type the correct spelling.\n\n"
        "🌟 <b>Easy</b> — 4–5 letters\n"
        "🔥 <b>Medium</b> — 6–7 letters\n"
        "💀 <b>Hard</b> — 8–10 letters\n\n"
        "Choose a difficulty:</blockquote>"
    )


def _scramble_menu_keyboard(back_callback: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🌟 Easy",
                    callback_data="ws_diff_easy",
                    style="success",
                ),
                InlineKeyboardButton(
                    text="🔥 Medium",
                    callback_data="ws_diff_medium",
                    style="primary",
                ),
                InlineKeyboardButton(
                    text="💀 Hard",
                    callback_data="ws_diff_hard",
                    style="danger",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Back",
                    callback_data=back_callback,
                    style="primary",
                )
            ],
        ]
    )


HUSH_REWARD = 100  # Bits for a correct guess (same as WordSeek)
HUSH_HINT_COST = 50  # Bits per confirmed one-letter hint (same as Emoji Guesser)
