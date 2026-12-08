"""Emoji Guess: configuration, integration hooks and setup keyboards.

Part of bot/games/emojiguess/ (one of several parts)."""

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable
import asyncio
import os
import time

from aiogram.enums import ParseMode
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup
from groq import AsyncGroq


BOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the bot/ folder

# ───────────── CONFIG ─────────────
GROQ_MODEL = "qwen/qwen3.8-27b"
HINT_COST = 50  # bits per confirmed one-letter hint
ROUND_TIME = 60  # seconds before a round times out
NEXT_ROUND_DELAY = 3  # seconds between rounds
POINTS = {"easy": 2, "medium": 3, "hard": 4}
DIFFICULTY_STYLES = {"easy": "success", "medium": "primary", "hard": "danger"}
CATEGORY_LABELS = {
    "companies": "Companies",
    "movies": "Movies",
    "items": "Items",
}
RANDOM_CATEGORIES = tuple(CATEGORY_LABELS)
CUSTOM_CATEGORY_TTL = 5 * 60


# Placeholder only: boot_config swaps in the key-rotating client right after import. A missing key must not stop the bot starting.
groq_client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY") or "unset")
HTML = ParseMode.HTML

# ───────────── MIKASA ECONOMY INTEGRATION ─────────────
DeductBits = Callable[[Any, int], Awaitable[bool]]
RecordScore = Callable[[Any, int], Awaitable[None]]
ChatIsBusy = Callable[[int], bool]

deduct_bits_callback: DeductBits | None = None
record_score_callback: RecordScore | None = None
chat_is_busy_callback: ChatIsBusy | None = None
block_reason_callback: Any = None  # (chat_id) -> (html, plain) | None


def configure_integrations(
    *,
    deduct_bits: DeductBits,
    record_score: RecordScore,
    chat_is_busy: ChatIsBusy,
    block_reason: Any = None,
) -> None:
    """Connect this game to Mikasa's shared Bits wallet and game guard."""
    global deduct_bits_callback, record_score_callback, chat_is_busy_callback, block_reason_callback
    block_reason_callback = block_reason
    deduct_bits_callback = deduct_bits
    record_score_callback = record_score
    chat_is_busy_callback = chat_is_busy


def _chat_has_other_game(chat_id: int) -> bool:
    return bool(chat_is_busy_callback and chat_is_busy_callback(chat_id))


def _difficulty_keyboard(user_id: int, include_back: bool = False) -> Markup:
    rows = [
        [
            Btn(
                text=d.title(),
                callback_data=f"eg_d:{user_id}:{d}",
                style=DIFFICULTY_STYLES[d],
            )
            for d in POINTS
        ]
    ]
    if include_back:
        rows.append([Btn(text="⬅️ Back to Games", callback_data="games_guide")])
    return Markup(inline_keyboard=rows)


def _category_keyboard(user_id: int, difficulty: str) -> Markup:
    return Markup(
        inline_keyboard=[
            [
                Btn(
                    text=f"🏢 {CATEGORY_LABELS['companies']}",
                    callback_data=f"eg_c:{user_id}:{difficulty}:companies",
                ),
                Btn(
                    text=f"🎬 {CATEGORY_LABELS['movies']}",
                    callback_data=f"eg_c:{user_id}:{difficulty}:movies",
                ),
            ],
            [
                Btn(
                    text=f"🧺 {CATEGORY_LABELS['items']}",
                    callback_data=f"eg_c:{user_id}:{difficulty}:items",
                ),
            ],
            [Btn(text="🎲 Random", callback_data=f"eg_c:{user_id}:{difficulty}:random")],
            [Btn(text="⬅️ Back to Games", callback_data="games_guide")],
        ]
    )


def _rounds_keyboard(user_id: int, difficulty: str, category: str) -> Markup:
    return Markup(
        inline_keyboard=[
            [
                Btn(text="10", callback_data=f"eg_r:{user_id}:{difficulty}:{category}:10", style="primary"),
                Btn(text="20", callback_data=f"eg_r:{user_id}:{difficulty}:{category}:20", style="primary"),
                Btn(text="30", callback_data=f"eg_r:{user_id}:{difficulty}:{category}:30", style="primary"),
            ],
            [
                Btn(text="50", callback_data=f"eg_r:{user_id}:{difficulty}:{category}:50", style="primary"),
                Btn(text="100", callback_data=f"eg_r:{user_id}:{difficulty}:{category}:100", style="primary"),
            ],
            [Btn(text="Custom", callback_data=f"eg_rc:{user_id}:{difficulty}:{category}", style="success")],
            [Btn(text="⬅️ Back", callback_data=f"eg_d:{user_id}:{difficulty}", style="primary")],
        ]
    )


def _block_reason(chat_id: int):
    return block_reason_callback(chat_id) if block_reason_callback else None


def _setup_message(chat_id: int) -> str:
    reason = _block_reason(chat_id)
    if reason:
        return reason[1]
    if is_busy(chat_id):
        return "An Emoji Guesser game is already starting or running here."
    if _chat_has_other_game(chat_id):
        return "Finish the other active game here before starting Emoji Guesser."
    return ""


# ───────────── GAME STATE ─────────────


@dataclass
class Game:
    chat_id: int
    starter_id: int
    difficulty: str
    total: int
    puzzles: list
    category: str = "Random"
    idx: int = -1
    msg_id: int = 0
    round_open: bool = False
    skipped: int = 0
    timed_out: int = 0
    scores: dict = field(default_factory=dict)
    wins: dict = field(default_factory=dict)
    names: dict = field(default_factory=dict)
    processed_message_ids: set[int] = field(default_factory=set)
    hints: dict = field(default_factory=dict)  # per round: user_id -> hints used
    pending_hint_confirmations: dict = field(default_factory=dict)
    timeout_task: asyncio.Task | None = None
    next_task: asyncio.Task | None = None
    started_at: float = field(default_factory=time.time)

    @property
    def current(self):
        return self.puzzles[self.idx]


games: dict[int, Game] = {}
generating: set[int] = set()


def is_busy(chat_id: int) -> bool:
    return chat_id in games or chat_id in generating
