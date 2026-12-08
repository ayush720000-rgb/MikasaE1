"""Scramble: game flow and hints.

Part of bot/mikasa_parts/scramble_wordseek/ (one of several parts)."""

from types import SimpleNamespace
import logging
import random
import time

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin


SCRAMBLE_HINT_COST = 50


def _scramble(word: str) -> str:
    letters = list(word)
    for _ in range(20):
        random.shuffle(letters)
        s = "".join(letters)
        if s != word:
            return s.upper()
    return (word[1:] + word[0]).upper()


def _hint_text(word: str, revealed: int) -> str:
    """Show first `revealed` letters, rest as underscores."""
    result = []
    for i, ch in enumerate(word):
        result.append(ch.upper() if i < revealed else "＿")
    return " ".join(result)


def _hint_confirmation_valid(pending: object, round_index: int, now: float) -> bool:
    if not isinstance(pending, dict) or pending.get("round") != round_index:
        return False
    try:
        return float(pending.get("expires_at", 0)) >= now
    except (TypeError, ValueError, OverflowError):
        return False


async def _send_scramble_q(chat_id: int) -> None:
    game = boot_config.active_scramble.get(chat_id)
    if game is None:
        return
    idx = game["current"]
    game["accepting_answers"] = False
    total = game["total"]
    word, hint = game["words"][idx]
    diff = game["difficulty"]
    diff_emoji = {"easy": "🌟", "medium": "🔥", "hard": "💀"}[diff]
    scrambled = _scramble(word)

    text = (
        f"🔤 <b>Word Scramble</b> {diff_emoji}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Round <b>{idx + 1}</b> / {total}\n\n"
        f"Unscramble this:  <code>{scrambled}</code>\n\n"
        f"<i>Type your answer in the chat~ ✍️</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💡 ʜɪɴᴛ",
                    callback_data="ws_hint",
                    style="success",
                ),
                InlineKeyboardButton(text="⏭️ sᴋɪᴘ", callback_data="ws_skip", style="primary"),
            ],
        ]
    )
    msg = await boot_config.bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)
    if boot_config.active_scramble.get(chat_id) is not game or game["current"] != idx:
        try:
            await boot_config.bot.delete_message(chat_id, msg.message_id)
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return
    game["q_msg_id"] = msg.message_id
    game["hint_counts"] = {}
    game["pending_hint_confirmations"] = {}
    game["scrambled_shown"] = scrambled
    game["accepting_answers"] = True


async def _end_scramble(chat_id: int, stopped: bool = False, stopped_by: tuple[int, str] | None = None) -> None:
    game = boot_config.active_scramble.pop(chat_id, None)
    if not game:
        return

    elapsed = time.time() - game["start_time"]
    mins, secs = int(elapsed // 60), int(elapsed % 60)

    players = game["players"]
    sorted_p = sorted(players.items(), key=lambda x: x[1]["correct"], reverse=True)
    if not stopped and sorted_p and sorted_p[0][1]["correct"] > 0:
        winning_score = sorted_p[0][1]["correct"]
        winners = [(uid, player) for uid, player in sorted_p if player["correct"] == winning_score]
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            for uid, player in winners:
                name = player.get("name", "Player")
                user = SimpleNamespace(
                    id=uid,
                    full_name=name,
                    first_name=name,
                    username=player.get("username"),
                    is_bot=False,
                    is_deleted=False,
                )
                profile = bits_storage.bits_io._bits_profile(data, user)
                profile["scramble_wins"] = bits_storage.bits_config._safe_int(profile.get("scramble_wins", 0)) + 1
                bits_storage.bits_io._award_xp(profile, 25)
            bits_storage.bits_io._save_bits(data)

    medals = ["🥇", "🥈", "🥉"]
    ranking_lines = []
    for i, (uid, data) in enumerate(sorted_p):
        medal = medals[i] if i < 3 else f"#{i + 1}"
        mention = members_settings_admin.mentions_members.make_mention(uid, data["name"])
        ranking_lines.append(f"{medal} {mention}  —  ✅ {data['correct']}  ⏭️ {data['skipped']}")
    board = "\n".join(ranking_lines) if ranking_lines else "<i>Nobody participated~ 🥺</i>"

    total_correct = sum(bits_storage.bits_config._safe_int(p.get("correct", 0)) for _, p in sorted_p)
    total_skipped = sum(bits_storage.bits_config._safe_int(p.get("skipped", 0)) for _, p in sorted_p)
    stop_line = ""
    if stopped:
        if stopped_by is not None:
            stop_line = f"🛑 Game stopped early by {members_settings_admin.mentions_members.make_mention(stopped_by[0], stopped_by[1])}\n\n"
        else:
            stop_line = "🛑 Game stopped early.\n\n"
    text = (
        f"🏁 <b>ᴳᵃᵐᵉ ᴼᵛᵉʳ!</b>\n"
        f"Mode: {game['difficulty'].title()} | Rounds: {game['current']}/{game['total']}\n"
        f"✅ Correct: {total_correct} | ⏭ Skipped: {total_skipped}\n"
        f"⏱ Time: {mins}m {secs}s\n\n"
        f"{stop_line}"
        f"🏆 <b>Rankings</b>\n"
        f"<blockquote>{board}</blockquote>\n"
        f"<blockquote><i>Mikasa is back~ let's chat! 💕</i></blockquote>"
    )
    await boot_config.bot.send_message(chat_id, text, parse_mode="HTML")
