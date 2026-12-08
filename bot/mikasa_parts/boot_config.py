from http.server import BaseHTTPRequestHandler as _H, HTTPServer as _S
from typing import Any
import asyncio
import gc
import html
import logging
import os
import os as _os
import threading as _th
import tempfile
import time
from . import premium_emoji
from . import replies

from aiogram import Bot, Dispatcher, BaseMiddleware
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from groq import AsyncGroq
import aiohttp

from .lazy import LazyModule
from . import store
from bot.games import emojiguess
from bot.games import bombgame

bits_storage = LazyModule(__package__, "bits_storage")
members_settings_admin = LazyModule(__package__, "members_settings_admin")
scramble_wordseek = LazyModule(__package__, "scramble_wordseek")
games_menu_hush = LazyModule(__package__, "games_menu_hush")
chat_party_games = LazyModule(__package__, "chat_party_games")
bits_games_greetings_spam = LazyModule(__package__, "bits_games_greetings_spam")


# ============================================================
#  🌸 Mikasa Bot — Full Version v4
#  NEW: Real member couple system — fetches actual group members,
#       filters bots/deleted, clickable HTML mentions
#  Install : pip install -r requirements.txt
#  Run     : python -u bot/mikasa_bot.py
# ============================================================

# ── Early boot: open $PORT + stage logging BEFORE any heavy import ──

_EARLY_PORT_OPEN = False
print("BOOT: python started", flush=True)
_p = _os.getenv("PORT", "").strip()
if _p.isdigit():

    class _Ping(_H):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Mikasa is alive")

        do_HEAD = do_GET

        def log_message(self, *a):
            pass

    try:
        _srv = _S(("0.0.0.0", int(_p)), _Ping)
        _th.Thread(target=_srv.serve_forever, daemon=True).start()
        _EARLY_PORT_OPEN = True
        print(f"BOOT: early health server on port {_p}", flush=True)
    except Exception as _e:
        print("BOOT: early health server failed:", _e, flush=True)

BOMB_SPAM_LIMIT = bombgame.BOMB_SPAM_LIMIT

# ── Config ─────────────────────────────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise SystemExit("BOT_TOKEN is not set. Add it in the Render environment variables (or .env locally).")
GROQ_KEYS = list(
    dict.fromkeys(
        key
        for key in (
            os.getenv("GROQ_API_KEY", "").strip(),
            os.getenv("GROQ_API_KEY_2", "").strip(),
            os.getenv("GROQ_API_KEY_3", "").strip(),
            os.getenv("GROQ_API_KEY_4", "").strip(),
        )
        if key
    )
)
# Dedicated key pools: search quota never consumes the TTS keys.
GEMINI_TTS_API_KEYS = list(
    dict.fromkeys(
        key
        for key in (
            os.getenv("GEMINI_TTS_API_KEY", "").strip(),
            os.getenv("GEMINI_TTS_API_KEY_2", "").strip(),
            os.getenv("GEMINI_TTS_API_KEY_3", "").strip(),
            os.getenv("GEMINI_TTS_API_KEY_4", "").strip(),
        )
        if key
    )
)
GEMINI_TTS_MODEL = (
    os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip() or "gemini-2.5-flash-preview-tts"
)
_TTS_VOICE_ENV = os.getenv("GEMINI_TTS_VOICE", "").strip()
# Old youthful voices (Kore, Leda) and an unset variable map to Gacrux, a mature female voice,
# so the Render environment never needs to change. Any other voice name is respected.
GEMINI_TTS_VOICE = "Gacrux" if _TTS_VOICE_ENV in {"", "Kore", "Leda"} else _TTS_VOICE_ENV

# Optional separate Gemini key for live Google Search grounding; TTS/Groq stay unchanged.
GEMINI_SEARCH_API_KEY = os.getenv("GEMINI_SEARCH_API_KEY", "").strip()
# Optional dedicated search-key rotation. These must belong to projects with search access.
GEMINI_SEARCH_API_KEYS = list(
    dict.fromkeys(
        key
        for key in (
            GEMINI_SEARCH_API_KEY,
            os.getenv("GEMINI_SEARCH_API_KEY_2", "").strip(),
            os.getenv("GEMINI_SEARCH_API_KEY_3", "").strip(),
        )
        if key
    )
)
GEMINI_SEARCH_MODEL = os.getenv("GEMINI_SEARCH_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
API_ID = os.getenv("API_ID", "").strip()  # optional: my.telegram.org
API_HASH = os.getenv("API_HASH", "").strip()  # optional: enables full /members lists
# Where JSON data and the MTProto session live. On Render, point this at a
# persistent disk (e.g. /data) so Bits, bans and members survive redeploys.
# MongoDB connection string (mongodb+srv://...). Empty = local JSON files only. Surrounding quotes, which
# some hosts keep literally, are removed so a pasted value still works.
MONGODB_URI = os.getenv("MONGODB_URI", "").strip().strip("\"'").strip()
MONGODB_DB = os.getenv("MONGODB_DB", "").strip().strip("\"'") or "mikasa"
BOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the bot/ folder
DATA_DIR = os.getenv("DATA_DIR", "").strip() or (
    os.path.join(tempfile.gettempdir(), "mikasa-data") if MONGODB_URI else BOT_DIR
)
os.makedirs(DATA_DIR, exist_ok=True)
OWNER_ID = 8761202621  # Primary Telegram account allowed to manage bot owners
BOT_OWNER_IDS: set[int] = {OWNER_ID}


def is_bot_owner_id(user_id: int | None) -> bool:
    return user_id is not None and int(user_id) in BOT_OWNER_IDS


def _load_bot_owner_ids() -> None:
    """Load delegated bot-owner IDs; the primary owner can never be removed."""
    BOT_OWNER_IDS.clear()
    BOT_OWNER_IDS.add(OWNER_ID)
    try:
        raw = store.get("bot_owner_ids")
        if isinstance(raw, list):
            for value in raw:
                try:
                    uid = int(value)
                    if uid > 0:
                        BOT_OWNER_IDS.add(uid)
                except (TypeError, ValueError):
                    continue
    except Exception as exc:
        logging.warning("Could not load bot owner IDs: %s", exc)


def _save_bot_owner_ids() -> None:
    """Persist delegated bot-owner IDs so they survive restarts."""
    BOT_OWNER_IDS.add(OWNER_ID)
    store.set("bot_owner_ids", sorted(BOT_OWNER_IDS))


class _RotatingGroqCompletions:
    """Compatibility proxy: preserve groq_client.chat.completions.create call sites while rotating keys on failure."""

    def __init__(self, keys):
        self.clients = [AsyncGroq(api_key=key) for key in keys]
        self.index = 0
        self._lock = asyncio.Lock()

    async def create(self, **kwargs):
        if not self.clients:
            raise RuntimeError("No GROQ_API_KEY values are configured")
        async with self._lock:
            start = self.index
            self.index = (self.index + 1) % len(self.clients)
        errors = []
        for offset in range(len(self.clients)):
            client_index = (start + offset) % len(self.clients)
            try:
                result = await self.clients[client_index].chat.completions.create(**kwargs)
                self.index = (client_index + 1) % len(self.clients)
                return result
            except Exception as exc:
                errors.append(f"key slot {client_index + 1}: {type(exc).__name__}")
                logging.warning(
                    "Groq key slot %s failed (%s); trying next configured key", client_index + 1, type(exc).__name__
                )
        raise RuntimeError("All configured Groq keys failed: " + ", ".join(errors))


class _GroqChatProxy:
    def __init__(self, completions):
        self.completions = completions


class _GroqProxy:
    def __init__(self, keys):
        self.chat = _GroqChatProxy(_RotatingGroqCompletions(keys))


groq_client = _GroqProxy(GROQ_KEYS)
GROQ_MODEL = "qwen/qwen3.8-27b"
emojiguess.emoji_config.groq_client = groq_client
emojiguess.emoji_config.GROQ_MODEL = GROQ_MODEL

bot = Bot(token=BOT_TOKEN)
premium_emoji.install(bot)  # custom emoji on messages sent through the bot session


async def _telegram_api(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Call a recent Bot API method not yet exposed by our aiogram version (premium emoji added where it applies)."""
    return await premium_emoji.send_raw(_post_json, method, payload)


async def _post_json(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    timeout = aiohttp.ClientTimeout(total=25)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, json=payload) as response:
            data = await response.json(content_type=None)
    if not data.get("ok"):
        raise RuntimeError(
            f"Telegram {method} failed ({data.get('error_code')}): {data.get('description', 'unknown error')}"
        )
    result = data.get("result")
    return result if isinstance(result, dict) else {"result": result}


async def _send_native_rich(
    chat_id: int,
    *,
    html_text: str | None = None,
    markdown: str | None = None,
    reply_markup=None,
    reply_to_message_id: int | None = None,
) -> Message:
    """Send Telegram's native Rich Message; never silently downgrade to legacy HTML."""
    if bool(html_text) == bool(markdown):
        raise ValueError("Provide exactly one of html_text or markdown")
    rich = {"html": html_text} if html_text else {"markdown": markdown}
    payload: dict[str, Any] = {"chat_id": chat_id, "rich_message": rich}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup.model_dump(mode="json", exclude_none=True)
    if reply_to_message_id is not None:
        payload["reply_parameters"] = {"message_id": reply_to_message_id, "allow_sending_without_reply": True}
    raw = await _telegram_api("sendRichMessage", payload)
    return Message.model_validate(raw)


dp = Dispatcher()

_BOT_ME = None


async def _bot_me():
    """Mikasa's own Telegram identity, fetched once. It never changes while the bot runs."""
    global _BOT_ME
    if _BOT_ME is None:
        _BOT_ME = await bot.get_me()
    return _BOT_ME


emojiguess.emoji_rounds.register_handlers(dp)
bombgame.register_handlers(dp)

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(message)s", level=logging.INFO)
BOT_STARTED_AT = time.monotonic()
_BACKGROUND_TASKS: set = set()


def _spawn(coro):
    """asyncio.create_task that keeps a strong reference until the task finishes."""
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return task


def _release_memory() -> None:
    """Free unreachable objects and ask glibc to return unused heap pages to the OS.

    Python keeps freed memory reserved for reuse, so after a big load (Bits, members,
    leaderboards) the process RSS would otherwise stay high. Harmless no-op off Linux.
    """
    gc.collect()
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        pass


async def _housekeeping_loop() -> None:
    """Every 10 minutes drop idle per-user locks so those dicts don't grow forever."""
    while True:
        await asyncio.sleep(600)
        try:
            for locks in (
                bits_storage.bits_config.dart_user_locks,
                bits_games_greetings_spam.gamble_dice.gamble_user_locks,
            ):
                idle = [k for k, lk in list(locks.items()) if not lk.locked() and not getattr(lk, "_waiters", None)]
                for key in idle:
                    locks.pop(key, None)
        except Exception:
            logging.warning("Housekeeping pass failed", exc_info=True)
        _release_memory()


# ── In-memory stores ────────────────────────────────────────
chat_settings: dict[int, dict] = {}  # { chat_id: {lang, mode} }
seen_members: dict[int, dict[int, dict]] = {}  # { chat_id: { user_id: {id, name} } }
spam_tasks: dict[int, asyncio.Task] = {}  # { user_id: asyncio.Task } — track active spam per user
spam_task_chats: dict[int, int] = {}  # { user_id: chat_id } — scope stop requests to chat
warnings: dict[int, dict[int, int]] = {}  # { chat_id: { user_id: warn_count } }
active_scramble: dict[int, dict] = {}  # { chat_id: game_state }
active_wordseek: dict[int, dict] = {}  # { chat_id: WordSeek game_state }
wordseek_locks: dict[int, asyncio.Lock] = {}
scramble_answer_locks: dict[int, asyncio.Lock] = {}
puzzle_generating: set[int] = set()
puzzle_history: list[str] = []
active_chains: dict[int, dict] = {}  # { chat_id: WordChain state }

# ── Game slots: a chat can run at most 2 games, and only 1 of them round-based ──
_ROUND_GAME_NAMES = ("Rapid Typing", "Emoji Guess", "Word Scramble", "Word Chain")


def _running_games(chat_id: int) -> list[str]:
    running: list[str] = []
    if chat_id in chat_party_games.rapid_typing.active_rapidtyping:
        running.append("Rapid Typing")
    if emojiguess.emoji_config.is_busy(chat_id):
        running.append("Emoji Guess")
    if chat_id in active_scramble:
        running.append("Word Scramble")
    if chat_id in active_chains:
        running.append("Word Chain")
    if chat_id in chat_party_games.xo_and_fourdots.active_xo:
        running.append("XO")
    if chat_id in chat_party_games.xo_and_fourdots.active_four:
        running.append("4 Dots")
    if chat_id in games_menu_hush.hush_game.active_hush:
        running.append("Word Hush")
    if chat_id in active_wordseek:
        running.append("Word Seek")
    if chat_id in scramble_wordseek.describe_game.active_describer:
        running.append("WordDescriber")
    if bombgame.is_active(chat_id):
        running.append("Bomb")
    return running


def _game_gate(chat_id: int, name: str, is_round: bool, ignore: str | None = None) -> tuple[str, str] | None:
    """Return (html, plain) explaining why `name` cannot start now, or None if it can."""
    running = [g for g in _running_games(chat_id) if g != ignore]
    if is_round:
        other_round = next((g for g in running if g in _ROUND_GAME_NAMES), None)
        if other_round:
            return (
                f"<blockquote>⚠️ <b>{bits_storage.bits_config._small_caps('round game running')}</b>\n━━━━━━━━━━━━━━\n"
                f"• Finish <b>{html.escape(other_round)}</b> with /stop before starting another game~</blockquote>",
                f"Finish {other_round} with /stop before starting another game~ ⚠️",
            )
    if name in running:
        return (
            f"<blockquote>⚠️ <b>{bits_storage.bits_config._small_caps('already running')}</b>\n━━━━━━━━━━━━━━\n"
            f"• <b>{html.escape(name)}</b> is already running in this chat\n"
            "• Finish it with /stop first~</blockquote>",
            f"{name} is already running here. Finish it with /stop first~ ⚠️",
        )
    if len(running) >= 2:
        names = " · ".join(f"<b>{html.escape(g)}</b>" for g in running)
        return (
            f"<blockquote>⚠️ <b>{bits_storage.bits_config._small_caps('game limit reached')}</b>\n━━━━━━━━━━━━━━\n"
            "• Only <b>2 games</b> can run in a chat at once\n"
            f"• Running now: {names}\n"
            f"• Finish one with /stop before starting <b>{html.escape(name)}</b>~</blockquote>",
            f"Only 2 games can run here at once ({', '.join(running)}). Finish one with /stop first~ ⚠️",
        )
    return None


async def _gate_reply(message, name: str, is_round: bool) -> bool:
    """Reply with the themed block message and return True when the game may not start."""
    blocked = _game_gate(message.chat.id, name, is_round)
    if blocked is None:
        return False
    await message.reply(blocked[0], parse_mode="HTML")
    return True


async def _gate_alert(call, name: str, is_round: bool) -> bool:
    blocked = _game_gate(call.message.chat.id, name, is_round)
    if blocked is None:
        return False
    await call.answer(blocked[1], show_alert=True)
    return True


chat_history: dict[int, list] = {}  # { chat_id: [ {role, content}, ... ] } last 5 turns
navigation_context: dict[tuple[int, int], dict] = {}
navigation_message_context: dict[tuple[int, int], dict] = {}
navigation_message_owners: dict[tuple[int, int], int] = {}


def _is_navigation_callback(data: str | None) -> bool:
    if not data:
        return False
    return data in {
        "noop",
        "back_home",
        "bits_shop",
        "bits_balance",
        "bits_leaderboard",
        "games_guide",
        "ws_menu",
        "open_help",
    } or data.startswith(
        (
            "cat_",
            "fun_",
            "mod_",
            "lb:",
            "game_guide:",
            "econ:",
            "set_lang_",
            "set_mode_",
            "ws_diff_",
            "ws_rounds_",
        )
    )


def _navigation_state_for_callback(data: str, previous: dict) -> dict:
    previous = previous or {}
    previous_section = previous.get("section")
    previous_root = previous.get("root_parent")
    home_sections = {
        "cat_economy": "economy",
        "cat_entertainment": "entertainment",
        "cat_fun": "entertainment",
        "cat_ent_fun": "entertainment",
        "cat_ent_games": "entertainment",
        "cat_mod": "moderation",
        "cat_settings": "settings",
    }
    if data == "back_home":
        return {"section": "home", "parent": None, "root_parent": None}
    if data == "econ:menu":
        return {"section": "economy", "parent": "home", "root_parent": "home"}
    if data.startswith("econ:"):
        return {"section": "economy_page", "parent": "economy", "root_parent": "home"}
    if data in home_sections:
        return {
            "section": home_sections[data],
            "parent": "home",
            "root_parent": "home",
        }
    if data == "cat_about":
        return {"section": "about", "parent": "settings", "root_parent": "home"}
    if data.startswith("mod_"):
        return {
            "section": "moderation_detail",
            "parent": "moderation",
            "root_parent": "home",
        }
    if data.startswith("fun_"):
        fallback_parent = (
            "entertainment"
            if data
            in {
                "fun_puzzle_info",
                "fun_couple_info",
                "fun_search_info",
                "fun_spam_info",
            }
            else "economy"
        )
        parent = previous_section if previous_section in {"economy", "entertainment"} else fallback_parent
        return {
            "section": "feature_detail",
            "parent": parent,
            "root_parent": parent,
        }
    if data.startswith(("set_lang_", "set_mode_")):
        return {
            "section": "settings",
            "parent": previous.get("parent") or "home",
            "root_parent": previous.get("root_parent") or "home",
        }
    if data == "bits_leaderboard":
        return {
            "section": "leaderboard_categories",
            "parent": "economy",
            "root_parent": "economy",
        }
    if data == "lb:categories":
        parent = previous_root if previous_root in {"home", "economy"} else "economy"
        return {
            "section": "leaderboard_categories",
            "parent": parent,
            "root_parent": parent,
        }
    if data.startswith("lb:"):
        metric = data.split(":")[1] if len(data.split(":")) > 1 else ""
        if metric == "scramble" and (previous_section == "scramble_menu" or previous.get("parent") == "scramble_menu"):
            origin = previous.get("parent") if previous_section == "scramble_menu" else previous_root
            return {
                "section": "leaderboard_detail",
                "parent": "scramble_menu",
                "root_parent": origin or "economy",
            }
        root = previous_root or "economy"
        return {
            "section": "leaderboard_detail",
            "parent": "leaderboard_categories",
            "root_parent": root,
        }
    if data.startswith("game_guide:"):
        return {
            "section": "game_detail",
            "parent": "games",
            "root_parent": previous_root or "home",
        }
    if data == "games_guide":
        parent = (
            previous_root or "home"
            if previous_section == "game_detail"
            else previous_section
            if previous_section in {"economy", "home"}
            else "home"
        )
        return {"section": "games", "parent": parent, "root_parent": parent}
    if data == "ws_menu":
        if previous_section in {"economy", "entertainment", "games"}:
            parent = previous_section
        elif previous_section == "scramble_menu":
            parent = previous.get("parent") or "economy"
        elif previous_section == "leaderboard_detail" and previous.get("parent") == "scramble_menu":
            parent = previous_root or "economy"
        else:
            parent = "economy"
        return {"section": "scramble_menu", "parent": parent, "root_parent": parent}
    if data.startswith(("ws_diff_", "ws_rounds_")):
        parent = previous.get("parent") or "economy"
        return {
            "section": "scramble_menu",
            "parent": parent,
            "root_parent": previous.get("root_parent") or parent,
        }
    if data == "open_help":
        return {"section": "help", "parent": "home", "root_parent": "home"}
    return previous


def register_navigation_message(
    message: Message,
    user_id: int,
    section: str,
    parent: str | None = "home",
    root_parent: str | None = None,
    cmd_origin: str | None = None,
) -> None:
    key = (message.chat.id, message.message_id)
    state = {
        "section": section,
        "parent": parent,
        "root_parent": root_parent if root_parent is not None else parent,
    }
    if cmd_origin:
        state["cmd_origin"] = cmd_origin
    navigation_message_owners[key] = user_id
    navigation_message_context[key] = state
    navigation_context[(message.chat.id, user_id)] = {
        **state,
        "message_id": message.message_id,
    }
    for _store in (navigation_message_owners, navigation_message_context, navigation_context):
        while len(_store) > 5000:  # oldest menus first; they stop being clickable long before this
            _store.pop(next(iter(_store)))


def register_command_menu(
    command_message: Message,
    sent_message: Message,
    section: str,
    parent: str | None = "home",
    root_parent: str | None = None,
    cmd_origin: str | None = None,
) -> None:
    user = getattr(command_message, "from_user", None)
    if user is None or not isinstance(sent_message, Message):
        return
    register_navigation_message(
        sent_message,
        user.id,
        section,
        parent=parent,
        root_parent=root_parent,
        cmd_origin=cmd_origin,
    )


# Menus opened by a /command: (root section, root callback). Back inside these menus goes to
# the command's own root, never to the start/help menu, and the root itself has no Back button.
COMMAND_MENU_ROOTS = {
    "games": ("games", "games_guide"),
    "moderation": ("moderation", "cat_mod"),
    "entertainment": ("entertainment", "cat_entertainment"),
    "settings": ("settings", "cat_settings"),
    "economy": ("economy", "cat_economy"),
    "leaderboard": ("leaderboard_categories", "lb:categories"),
    "scramble": ("scramble_menu", "ws_menu"),
}


def command_menu_is_root(call: CallbackQuery) -> bool:
    msg = call.message
    state = navigation_message_context.get((msg.chat.id, msg.message_id), {}) if msg else {}
    origin = state.get("cmd_origin")
    return origin in COMMAND_MENU_ROOTS and state.get("section") == COMMAND_MENU_ROOTS[origin][0]


def _command_back_fix(keyboard: InlineKeyboardMarkup, state: dict) -> InlineKeyboardMarkup:
    """Retarget 'back to start' buttons inside a /command menu to that command's root."""
    origin = state.get("cmd_origin")
    if origin not in COMMAND_MENU_ROOTS:
        return keyboard
    root_section, root_callback = COMMAND_MENU_ROOTS[origin]
    at_root = state.get("section") == root_section
    rows = []
    for row in keyboard.inline_keyboard:
        kept = []
        for button in row:
            if button.callback_data == "back_home":
                if at_root:
                    continue
                button = button.model_copy(update={"callback_data": root_callback})
            kept.append(button)
        if kept:
            rows.append(kept)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def navigation_back_callback(call: CallbackQuery, fallback: str) -> str:
    message = call.message
    chat = getattr(message, "chat", None)
    message_id = getattr(message, "message_id", None)
    if chat is None or message_id is None:
        return fallback
    state = navigation_message_context.get((chat.id, message_id), {})
    origin = state.get("cmd_origin")
    if origin in COMMAND_MENU_ROOTS:
        return COMMAND_MENU_ROOTS[origin][1]
    return {
        "home": "back_home",
        "economy": "cat_economy",
        "entertainment": "cat_entertainment",
        "moderation": "cat_mod",
        "settings": "cat_settings",
        "games": "games_guide",
        "leaderboard_categories": "lb:categories",
    }.get(state.get("parent"), fallback)


def navigation_back_keyboard(
    call: CallbackQuery,
    fallback: str,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ Back",
                    callback_data=navigation_back_callback(call, fallback),
                    style="primary",
                )
            ]
        ]
    )


class ModerationCallbackGuard(BaseMiddleware):
    """Fail closed for moderation-panel callbacks; callbacks never confer rights."""

    async def __call__(self, handler, event, data):
        if (
            isinstance(event, CallbackQuery)
            and event.data
            and (event.data == "cat_mod" or event.data.startswith("mod_"))
        ):
            user = event.from_user
            message = event.message
            if user is None or message is None:
                await event.answer(replies.pick("technical"), show_alert=True)
                return None
            if message.chat.type in ("group", "supergroup"):
                allowed = is_bot_owner_id(user.id) or await members_settings_admin.admin_rights.is_admin(
                    message.chat.id, user.id
                )
            else:
                # Private menus have no target group context, so only bot owners may use them.
                allowed = is_bot_owner_id(user.id)
            if not allowed:
                await event.answer(replies.pick("not_admin"), show_alert=True)
                return None
        return await handler(event, data)


dp.callback_query.outer_middleware(ModerationCallbackGuard())


class MenuNavigationMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        if (
            not isinstance(event, CallbackQuery)
            or event.message is None
            or event.from_user is None
            or not _is_navigation_callback(event.data)
        ):
            return await handler(event, data)

        message = event.message
        chat_id = message.chat.id
        message_id = message.message_id
        message_key = (chat_id, message_id)
        owner_id = navigation_message_owners.get(message_key)
        if owner_id is None:
            await event.answer(
                replies.pick("expired"),
                show_alert=True,
            )
            return None
        if owner_id != event.from_user.id:
            await event.answer(
                "This menu belongs to another user. Open your own with /start or /help.",
                show_alert=True,
            )
            return None

        previous = navigation_message_context.get(message_key, {})
        state = _navigation_state_for_callback(event.data or "", previous)
        if previous.get("cmd_origin"):
            state = {**state, "cmd_origin": previous["cmd_origin"]}
        navigation_message_context[message_key] = state
        navigation_context[(chat_id, event.from_user.id)] = {
            **state,
            "message_id": message_id,
        }
        return await handler(event, data)


dp.callback_query.outer_middleware(MenuNavigationMiddleware())
