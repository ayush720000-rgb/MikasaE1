"""Conversation reply tracking and the scramble answer check.

Part of bot/mikasa_parts/chat_party_games/ (one of several parts)."""

import asyncio
import html
import logging
import re

from aiogram.types import Message

from .. import boot_config
from .. import store
from .. import bits_storage
from .. import members_settings_admin
from .. import scramble_wordseek


# ════════════════════════════════════════════════════════════
#  NORMAL CHAT — only responds when actually addressed
# ════════════════════════════════════════════════════════════

# Message IDs of Mikasa's own conversational replies, per chat. Only these count as
# "talking to Mikasa" when someone replies to one of her messages. Command outputs,
# menus, guides and game messages are not tracked here, so replies to them are ignored.
_conversation_reply_ids: dict[int, list[int]] = {}
_CONVERSATION_REPLY_LIMIT = 300


def _load_conversation_replies() -> None:
    try:
        raw = store.get("conversation_replies")
        if raw is not None:
            _conversation_reply_ids.update({int(k): [int(v) for v in vals] for k, vals in raw.items()})
    except (OSError, ValueError, TypeError, AttributeError):
        logging.warning("Could not load conversation reply ids", exc_info=True)


def _save_conversation_replies() -> None:
    try:
        store.set("conversation_replies", {str(k): v for k, v in _conversation_reply_ids.items()})
    except Exception:
        logging.warning("Could not save conversation reply ids", exc_info=True)


def _remember_conversation_reply(chat_id: int, message_id: int) -> None:
    ids = _conversation_reply_ids.setdefault(chat_id, [])
    ids.append(int(message_id))
    if len(ids) > _CONVERSATION_REPLY_LIMIT:
        del ids[:-_CONVERSATION_REPLY_LIMIT]
    _save_conversation_replies()


def _is_conversation_reply(chat_id: int, message_id: int) -> bool:
    return int(message_id) in _conversation_reply_ids.get(chat_id, [])


async def _should_reply(message: Message) -> bool:
    """
    Returns True only when someone clearly addresses Mikasa:
      1. It is a private chat (DM)
      2. It is a reply to one of Mikasa's conversational replies (not command output or game messages)
      3. It mentions her @username, or her name as a standalone word, in a normal message

    Game state is NOT checked here: game answers are handled by the game code, and a message
    that doesn't address Mikasa never triggers a reply, so chat keeps working during games.
    """
    if message.chat.type == "private":
        return True

    me = await boot_config._bot_me()

    replied = message.reply_to_message
    if replied and replied.from_user:
        if replied.from_user.id == me.id:
            # Replies to Mikasa's command outputs, menus, guides and game messages are
            # group discussion about that content, not a conversation with her.
            return _is_conversation_reply(message.chat.id, replied.message_id)
        if replied.from_user.is_bot:
            # Replies to other bots' messages (games, guides, menus) are not addressed to her.
            return False

    text_lower = (message.text or "").lower()

    # @username mention
    username = (me.username or "").strip().lstrip("@")
    if username and re.search(
        rf"(?<![\w@])@?{re.escape(username)}(?!\w)",
        text_lower,
        flags=re.IGNORECASE,
    ):
        return True

    # Name as a standalone word (e.g. "Mikasa, how are you?"). Avoid matches inside other words.
    for trigger in (me.first_name, me.full_name, "Mikasa"):
        trigger = (trigger or "").strip().lstrip("@")
        if trigger and re.search(rf"(?<![\w@]){re.escape(trigger)}(?!\w)", text_lower, re.IGNORECASE):
            return True

    return False


def _scramble_expected_answer(chat_id: int) -> str | None:
    game = boot_config.active_scramble.get(chat_id)
    try:
        return str(game["words"][int(game["current"])][0]) if game else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


async def _handle_scramble_answer(message: Message) -> bool:
    user = message.from_user
    submitted = (message.text or "").strip()
    if user is None or getattr(user, "is_bot", False) or not re.fullmatch(r"[A-Za-z]+", submitted):
        return False

    chat_id = message.chat.id
    message_id = bits_storage.bits_config._safe_int(getattr(message, "message_id", 0))
    answer_lock = boot_config.scramble_answer_locks.setdefault(chat_id, asyncio.Lock())
    async with answer_lock:
        game = boot_config.active_scramble.get(chat_id)
        if not game:
            return False

        processed_ids = game.setdefault("processed_message_ids", [])
        if message_id and message_id in processed_ids:
            return True
        if not game.get("accepting_answers"):
            return False

        round_index = bits_storage.bits_config._safe_int(game.get("current", -1), -1)
        words = game.get("words", [])
        if not isinstance(words, list) or not 0 <= round_index < len(words):
            return False
        try:
            expected = words[round_index][0]
        except (IndexError, TypeError):
            return False
        if not isinstance(expected, str) or not expected.isascii() or not expected.isalpha():
            return False

        question_id = bits_storage.bits_config._safe_int(game.get("q_msg_id", 0))
        if message_id and question_id and message_id <= question_id:
            return False
        if submitted.casefold() != expected.casefold():
            if message_id:
                processed_ids.append(message_id)
                if len(processed_ids) > 512:
                    del processed_ids[:-512]
            return True

        session_id = game.get("session_id")
        if message_id:
            processed_ids.append(message_id)
            if len(processed_ids) > 512:
                del processed_ids[:-512]
        player = game["players"].setdefault(user.id, {"name": user.full_name, "correct": 0, "skipped": 0})
        player["correct"] += 1
        player["name"] = user.full_name
        # Word Scramble pays 100 Bits for every correct answer, not only the
        # final leaderboard winner. The answer lock above prevents double claims.
        async with bits_storage.bits_config.bits_lock:
            bits_data = bits_storage.bits_io._load_bits()
            bits_profile = bits_storage.bits_io._bits_profile(bits_data, user)
            bits_profile["balance"] = bits_storage.bits_config._safe_int(bits_profile.get("balance", 0)) + 100
            bits_profile["scramble_points"] = (
                bits_storage.bits_config._safe_int(bits_profile.get("scramble_points", 0)) + 2
            )
            bits_storage.bits_io._award_points(bits_profile)
            bits_storage.bits_io._award_xp(bits_profile, 10)
            bits_storage.bits_io._save_bits(bits_data)
        mention = members_settings_admin.mentions_members.make_mention(user.id, user.full_name)
        next_round = round_index + 1
        game["current"] = next_round
        game["accepting_answers"] = False
        try:
            if question_id:
                await boot_config.bot.delete_message(chat_id, question_id)
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)

        if boot_config.active_scramble.get(chat_id) is not game or game.get("session_id") != session_id:
            return True
        if next_round >= game["total"]:
            await message.reply(
                f"🎉 {mention} guessed it!\n"
                f"📝 Word: <code>{html.escape(expected.upper())}</code>\n"
                f"✴️ +2 Points + 💰 +100 Bits",
                parse_mode="HTML",
            )
            if boot_config.active_scramble.get(chat_id) is game:
                await scramble_wordseek.scramble_game._end_scramble(chat_id)
        else:
            remaining = game["total"] - next_round
            await message.reply(
                f"🎉 {mention} guessed it!\n"
                f"📝 Word: <code>{html.escape(expected.upper())}</code>\n"
                f"✴️ +2 Points + 💰 +100 Bits\n"
                f"🎯 {remaining} rounds left",
                parse_mode="HTML",
            )
            await asyncio.sleep(0.8)
            if (
                boot_config.active_scramble.get(chat_id) is game
                and game.get("session_id") == session_id
                and game.get("current") == next_round
            ):
                await scramble_wordseek.scramble_game._send_scramble_q(chat_id)
    return True
