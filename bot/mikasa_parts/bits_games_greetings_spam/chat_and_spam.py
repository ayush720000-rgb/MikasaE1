"""Free-text chat replies and /spam.

Part of bot/mikasa_parts/bits_games_greetings_spam/ (one of several parts)."""

import asyncio
import html
import logging
import random
import re
import time

from aiogram import F
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramRetryAfter, TelegramServerError
from aiogram.types import Message

from .. import boot_config
from .. import style
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from .. import economy_chain_actions
from .. import couple_search_moderation
from .. import scramble_wordseek
from .. import games_menu_hush
from .. import chat_party_games
from ..lazy import LazyModule
from bot.games import emojiguess
from . import greetings_typing

stickers_join_inline = LazyModule("bot.mikasa_parts", "stickers_join_inline")


@boot_config.dp.message(F.text & ~F.text.startswith("/"))
async def chat_handler(message: Message):
    if message.from_user is None:
        return
    chat_id = message.chat.id

    custom_rounds = games_menu_hush.scramble_game.pending_custom_rounds.get(chat_id)
    if custom_rounds:
        if time.time() > custom_rounds.get("expires", 0):
            games_menu_hush.scramble_game.pending_custom_rounds.pop(chat_id, None)
        elif message.from_user.id == custom_rounds.get("starter"):
            raw_rounds = (message.text or "").strip()
            if not raw_rounds.isdecimal() or not 1 <= int(raw_rounds) <= 500:
                await message.reply("Reply with a whole number from 1 to 500.")
                return
            games_menu_hush.scramble_game.pending_custom_rounds.pop(chat_id, None)
            # Route through the existing round-start path; this is a round count, never a bet.
            await games_menu_hush.scramble_game._start_scramble_with_rounds(
                chat_id, custom_rounds["difficulty"], int(raw_rounds), message
            )
            return

    rapid_game = chat_party_games.rapid_typing.active_rapidtyping.get(chat_id)
    if (
        rapid_game
        and rapid_game.get("phase") != "custom"
        and (rapid_game.get("answered") or (message.text or "") != rapid_game.get("target", ""))
    ):
        rapid_game = None  # not a Rapid Typing answer: let any other active game look at it
    if rapid_game:
        if rapid_game.get("phase") == "custom":
            if message.from_user.id != rapid_game.get("starter"):
                return
            raw = (message.text or "").strip()
            if not raw.isdigit() or not 1 <= int(raw) <= 500:
                await message.reply("Reply with a whole number from 1 to 500.")
                return
            difficulty = rapid_game["difficulty"]
            chat_party_games.rapid_typing.active_rapidtyping.pop(chat_id, None)
            await chat_party_games.rapid_typing._rapid_begin(chat_id, difficulty, int(raw), message)
            return
        elapsed = max(0.001, time.monotonic() - rapid_game["started"])
        rapid_game["answered"].add(message.from_user.id)
        rapid_game.setdefault("wins", {})[message.from_user.id] = (
            rapid_game.setdefault("wins", {}).get(message.from_user.id, 0) + 1
        )
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, message.from_user)
            profile["balance"] += 100
            profile["rapidtyping_wins"] = bits_storage.bits_config._safe_int(profile.get("rapidtyping_wins", 0)) + 1
            profile["rapidtyping_points"] = bits_storage.bits_config._safe_int(profile.get("rapidtyping_points", 0)) + 2
            bits_storage.bits_io._award_points(profile)
            bits_storage.bits_io._award_xp(profile, 10)
            bits_storage.bits_io._save_bits(data)
        mention = members_settings_admin.mentions_members.make_mention(
            message.from_user.id, message.from_user.full_name or message.from_user.first_name or "Player"
        )
        await message.reply(
            f"⌨️ {mention} wins round {rapid_game['round']} in {elapsed:.2f}s! +100 Bits.", parse_mode="HTML"
        )
        if rapid_game["round"] >= rapid_game["total"]:
            chat_party_games.rapid_typing.active_rapidtyping.pop(chat_id, None)
            match_rows = sorted(rapid_game.get("wins", {}).items(), key=lambda item: (-item[1], item[0]))
            result_lines = ["🏁 <b>ʀᴀᴘɪᴅ ᴛʏᴘɪɴɢ ᴄᴏᴍᴘʟᴇᴛᴇ!</b>", "━━━━━━━━━━━━━━━━━━", "🏆 <b>ᴍᴀᴛᴄʜ ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ</b>"]
            if match_rows:
                for rank, (winner_id, wins) in enumerate(match_rows[:10], 1):
                    prof = bits_storage.bits_io._load_bits().get(str(winner_id), {})
                    winner_name = html.escape(str(prof.get("name") or "Player")) if isinstance(prof, dict) else "Player"
                    result_lines.append(
                        f'{bits_storage.leaderboard._leaderboard_medal(rank)} <a href="tg://user?id={winner_id}">{winner_name}</a> ┊ {wins} ᴡɪɴs'
                    )
            else:
                result_lines.append("ɴᴏ ᴡɪɴs ʀᴇᴄᴏʀᴅᴇᴅ.")
            await members_settings_admin.admin_rights._reply_to(
                message, "<blockquote>" + "\n".join(result_lines) + "</blockquote>", parse_mode="HTML"
            )
        else:
            rapid_game["round"] += 1
            await chat_party_games.rapid_typing._rapid_send_round(chat_id, message)
        return

    hush_game = games_menu_hush.hush_game.active_hush.get(chat_id)
    if hush_game is not None:
        guess = (message.text or "").strip().casefold()
        if guess == hush_game["word"].casefold():
            lock = games_menu_hush.hush_game.hush_lock_by_chat.setdefault(chat_id, asyncio.Lock())
            async with lock:
                if games_menu_hush.hush_game.active_hush.get(chat_id) is hush_game:
                    games_menu_hush.hush_game.active_hush.pop(chat_id, None)
                    _t = hush_game.get("timer")
                    if _t and _t is not asyncio.current_task():
                        _t.cancel()
                    boot_config._spawn(
                        games_menu_hush.hush_game._hush_close_card(message.bot, chat_id, hush_game, "✅ ꜱᴏʟᴠᴇᴅ")
                    )
                    async with bits_storage.bits_config.bits_lock:
                        data = bits_storage.bits_io._load_bits()
                        profile = bits_storage.bits_io._bits_profile(data, message.from_user)
                        profile["balance"] += games_menu_hush.games_menu.HUSH_REWARD
                        profile["word_hush_wins"] = (
                            bits_storage.bits_config._safe_int(profile.get("word_hush_wins", 0)) + 1
                        )
                        profile["word_hush_points"] = (
                            bits_storage.bits_config._safe_int(profile.get("word_hush_points", 0)) + 2
                        )
                        bits_storage.bits_io._award_points(profile)
                        bits_storage.bits_io._award_xp(profile, 10)
                        bits_storage.bits_io._save_bits(data)
                    boot_config._spawn(keyboards_assets_start.start_help._win_big_reaction(message))
                    display_name = html.escape(message.from_user.full_name or message.from_user.first_name or "Player")
                    await message.reply(
                        f'🎉 <a href="tg://user?id={message.from_user.id}">{display_name}</a> guessed it!\n'
                        f"📝 Word: <code>{html.escape(hush_game['word'].upper())}</code>\n"
                        f"✴️ +2 Points + 💰 +{games_menu_hush.games_menu.HUSH_REWARD} Bits",
                        parse_mode="HTML",
                    )
            return
        # Not the Hush answer: other active games may still want this message.

    if await emojiguess.emoji_menus.handle_custom_category(message):
        return

    # Games can overlap (one round-based + one independent). Offer the message to each
    # text game in turn; the first one that actually consumes it wins.
    if chat_id in boot_config.active_chains and await economy_chain_actions.chain_game._handle_chain_message(message):
        return
    if chat_id in boot_config.active_scramble:
        _expected = chat_party_games.conversation_replies._scramble_expected_answer(chat_id)
        if _expected and (message.text or "").strip().casefold() == _expected.casefold():
            await chat_party_games.conversation_replies._handle_scramble_answer(message)
            return

    _ws_raw = message.text or ""
    if (
        chat_id in boot_config.active_wordseek
        and re.fullmatch(r"[A-Za-z]{5}", _ws_raw)
        and _ws_raw.strip().casefold() in bits_storage.bits_config.ENGLISH_WORDS
    ):
        # Strictly ignore anything other than one 5-letter English word.
        raw = _ws_raw
        guess = raw.strip().casefold()
        lock = boot_config.wordseek_locks.setdefault(chat_id, asyncio.Lock())
        async with lock:
            game = boot_config.active_wordseek.get(chat_id)
            if not game or time.time() >= game["deadline"]:
                return
            answer = game["word"]
            if guess == answer:
                boot_config._spawn(keyboards_assets_start.start_help._win_big_reaction(message))
                boot_config.active_wordseek.pop(chat_id, None)
                task = game.get("timeout_task")
                if task and task is not asyncio.current_task():
                    task.cancel()
                async with bits_storage.bits_config.bits_lock:
                    data = bits_storage.bits_io._load_bits()
                    profile = bits_storage.bits_io._bits_profile(data, message.from_user)
                    profile["balance"] += 100
                    profile["wordseek_wins"] = bits_storage.bits_config._safe_int(profile.get("wordseek_wins", 0)) + 1
                    profile["wordseek_points"] = (
                        bits_storage.bits_config._safe_int(profile.get("wordseek_points", 0)) + 2
                    )
                    bits_storage.bits_io._award_points(profile)
                    bits_storage.bits_io._award_xp(profile, 10)
                    bits_storage.bits_io._save_bits(data)
                winner_text = (
                    "<blockquote>🎉 <b>WORDSEEK WINNER</b>\n"
                    "━━━━━━━━━━━━━━\n"
                    f"{members_settings_admin.mentions_members.make_mention(message.from_user.id, message.from_user.full_name or message.from_user.first_name or 'Player')} guessed it!\n\n"
                    f"📝 <b>WORD:</b> <code>{html.escape(answer.upper())}</code>\n"
                    "━━━━━━━━━━━━━━\n"
                    "<b>✴️ +2 POINTS  ·  💰 +100 BITS</b></blockquote>"
                )
            else:
                winner_text = None
                feedback = scramble_wordseek.wordseek_game._wordseek_feedback(answer, guess)
                game.setdefault("guesses", []).append(f"{feedback}  <b>{html.escape(guess.upper())}</b>")
                guess_count = len(game["guesses"])
                board = "\n\n".join(game["guesses"])
                exhausted = guess_count >= scramble_wordseek.wordseek_game.WORDSEEK_MAX_GUESSES
                if exhausted:
                    boot_config.active_wordseek.pop(chat_id, None)
                    task = game.get("timeout_task")
                    if task and task is not asyncio.current_task():
                        task.cancel()
        if winner_text:
            await message.reply(winner_text, parse_mode="HTML")
        elif exhausted:
            await message.reply(
                f"<blockquote>🔤 <b>{bits_storage.bits_config._small_caps('WordSeek')}</b>\n"
                f"━━━━━━━━━━━━━━\n{board}\n━━━━━━━━━━━━━━\n"
                f"No guesses left! The word was <code>{html.escape(answer.upper())}</code>.\n"
                "Start another round with /new.</blockquote>",
                parse_mode="HTML",
            )
        else:
            await message.reply(
                f"<blockquote><b>5-LETTER MODE · {guess_count}/{scramble_wordseek.wordseek_game.WORDSEEK_MAX_GUESSES}</b>\n\n{board}</blockquote>",
                parse_mode="HTML",
                reply_markup=scramble_wordseek.wordseek_game._wordseek_keyboard(),
            )
        return

    # Game answers are consumed by their game. Anything else continues to normal chat.
    if chat_id in boot_config.active_scramble and await chat_party_games.conversation_replies._handle_scramble_answer(
        message
    ):
        return

    # Only reply if Mikasa is actually being addressed
    if not await chat_party_games.conversation_replies._should_reply(message):
        await greetings_typing._maybe_greet(message)  # open greetings to the group, e.g. "hi everyone", "gm"
        return

    # Build conversation history for this chat (last 5 user+assistant turns)
    history = boot_config.chat_history.setdefault(chat_id, [])
    sender_name = message.from_user.first_name or "User"
    user_content = f"{sender_name}: {message.text}"
    quoted = message.reply_to_message
    if quoted is not None and quoted.from_user is not None and quoted.from_user.is_bot:
        quoted_text = (quoted.text or quoted.caption or "").strip()
        if quoted_text:
            user_content = f'{sender_name} (replying to your message: "{quoted_text[:200]}"): {message.text}'
    history.append({"role": "user", "content": user_content})
    if len(history) > 5:  # keep last 5 messages only
        history[:] = history[-5:]

    try:
        async with greetings_typing._typing_indicator(
            chat_id,
            greetings_typing.TYPING_CHAT_SHOW_AFTER,
            greetings_typing.TYPING_CHAT_MIN_SHOW,
            thread_id=message.message_thread_id if message.is_topic_message else None,
            business_connection_id=getattr(message, "business_connection_id", None),
        ):
            mode = members_settings_admin.persona_prompts.get_settings(chat_id)["mode"]
            reply_text = None
            searched = couple_search_moderation._needs_live_search(message.text or "")
            if searched:
                reply_text = await couple_search_moderation._gemini_live_search(
                    message.text or "",
                    members_settings_admin.persona_prompts.get_system_prompt(chat_id, message.text or ""),
                )
            if not reply_text:
                res = await boot_config.groq_client.chat.completions.create(
                    model=boot_config.GROQ_MODEL,
                    messages=[
                        {
                            "role": "system",
                            "content": members_settings_admin.persona_prompts.get_system_prompt(
                                chat_id, message.text or ""
                            ),
                        },
                        *members_settings_admin.persona_prompts._persona_messages(mode, history),
                    ],
                    max_tokens=90,
                    temperature=0.85,
                )
                reply_text = (res.choices[0].message.content or "").strip()
            reply_text = await members_settings_admin.persona_prompts._persona_finalize(
                reply_text, mode, chat_id, history, message.text or "", sender_name
            )
            if mode == "normal":
                reply_text = members_settings_admin.persona_prompts._normal_shorten(reply_text, message.text or "")
        if not (reply_text or "").strip():
            reply_text = "hmm, samajh nahi aaya 😅 ek baar aur bata do?"
        history.append({"role": "assistant", "content": reply_text})
        sent = await message.reply(reply_text)
        chat_party_games.conversation_replies._remember_conversation_reply(chat_id, sent.message_id)
        # 20% chance to also send a sticker after the text reply
        if random.random() < members_settings_admin.persona_prompts.STICKER_CHANCE:
            sticker = stickers_join_inline.random_sticker()
            if sticker:
                sticker_msg = await message.answer_sticker(sticker)
                chat_party_games.conversation_replies._remember_conversation_reply(chat_id, sticker_msg.message_id)
    except Exception as e:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        await message.reply(members_settings_admin.admin_rights._oops_note(e, "chat reply"), parse_mode="HTML")


# ════════════════════════════════════════════════════════════
#  /spam — Fun spam command
#
#  Usage variants:
#    /spam 20               → spam 20 random stickers
#    /spam 20 hello!        → spam "hello!" 20 times
#    /spam 10 hi @username  → spam "hi <mention>" 10 times
#
#  Rules:
#    - Max 1000 spams
#    - Telegram-safe pacing, with retries for flood waits and network errors
#    - If user sent with a clickable mention → mention is included
#    - If no mention given → plain text, no forced mention

# ════════════════════════════════════════════════════════════
#  /spam — Fun spam command
#  /spam 20          → 20 random stickers
#  /spam 20 text     → text 20 times
#  /spam 10 hi @usr  → text + tag 10 times
#  Max 1000, paced safely to avoid Telegram flood limits
# ════════════════════════════════════════════════════════════


async def _do_spam(message: Message, count: int, final_text: str | None):
    """Execute spam operation — cancellable and resilient to Telegram hiccups."""
    user_id = message.from_user.id
    start_time = time.time()
    sent_count = 0
    failed_count = 0
    progress_marks = {max(1, round(count * fraction)) for fraction in (0.25, 0.5, 0.75)}
    is_group = message.chat.type in {"group", "supergroup"}
    # Telegram is especially strict about repeated sends inside a group.
    # A slower group pace is intentional: it prevents one flood wait from
    # interrupting a long run and still allows the task to continue to 1000.
    message_interval = 3.2 if is_group else 1.1

    async def send_one() -> bool:
        """Send one spam item, retrying flood waits and transient failures."""
        for attempt in range(5):
            try:
                if final_text is None:
                    sticker = stickers_join_inline.random_sticker()
                    if sticker:
                        await boot_config.bot.send_sticker(message.chat.id, sticker)
                    else:
                        await boot_config.bot.send_message(message.chat.id, "\U0001f338")
                else:
                    await boot_config.bot.send_message(
                        message.chat.id,
                        final_text,
                        parse_mode="HTML",
                    )
                return True
            except TelegramRetryAfter as e:
                # Telegram tells us exactly how long to wait. Respecting this
                # keeps the whole job alive instead of losing it at the first
                # flood limit.
                wait_for = max(1, int(e.retry_after) + 1)
                logging.warning(
                    "Spam flood wait after attempt %s; sleeping %ss",
                    attempt + 1,
                    wait_for,
                )
                await asyncio.sleep(wait_for)
            except (TelegramNetworkError, TelegramServerError) as e:
                if attempt == 4:
                    logging.warning("Spam transient failure after 5 attempts: %s", e)
                    return False
                backoff = min(8, 1.5**attempt)
                logging.warning(
                    "Spam transient failure on attempt %s; retrying in %.1fs: %s",
                    attempt + 1,
                    backoff,
                    e,
                )
                await asyncio.sleep(backoff)
            except TelegramBadRequest as e:
                # A malformed/invalid request will not become valid by retrying.
                logging.warning("Spam item rejected by Telegram: %s", e)
                return False
            except Exception as e:
                # Keep one unexpected item failure from choking the remaining
                # 999 messages, but still retry it once for transient SDK errors.
                if attempt == 0:
                    logging.warning("Unexpected spam error; retrying once: %s", e)
                    await asyncio.sleep(1)
                else:
                    logging.warning("Spam item skipped after retry: %s", e)
                    return False
        return False

    try:
        for i in range(count):
            if user_id not in boot_config.spam_tasks:  # check if task was cancelled
                break

            if await send_one():
                sent_count += 1
            else:
                failed_count += 1

            # Keep a Telegram-safe pace instead of sending an unbounded burst.
            await asyncio.sleep(message_interval)

            # A few checkpoints make a long 1000-message run observable
            # without sending a progress message for every item.
            if i + 1 in progress_marks:
                try:
                    await message.reply(
                        f"⏳ <b>Spam progress:</b> {i + 1}/{count} ({sent_count} sent)~",
                        parse_mode="HTML",
                    )
                except Exception as e:
                    logging.warning("Could not send spam progress: %s", e)

        # Send ending announcement
        ending_msg = "⏹️ <b>Spam Ended~</b>\n<i>Spam ho gaya ab result dekho~ 🌸</i>"
        try:
            await message.reply(ending_msg, parse_mode="HTML")
        except Exception as e:
            logging.warning(f"Could not send ending msg: {e}")

        # Send completion message with stats
        end_time = time.time()
        time_taken = end_time - start_time

        spam_content = (
            "Stickers 🎬"
            if final_text is None
            else (
                f"Text: <code>{final_text[:50]}</code>"
                if len(final_text) <= 50
                else f"Text: <code>{final_text[:47]}...</code>"
            )
        )

        completion_msg = (
            "🎉 <b>Spam Mission Accomplished~</b>\n\n"
            "<blockquote expandable>"
            f"📝 <b>Content:</b> {spam_content}\n"
            f"💌 <b>Messages Sent:</b> {sent_count} / {count}\n"
            f"⚠️ <b>Skipped:</b> {failed_count}\n"
            f"⏱️ <b>Time Taken:</b> {time_taken:.2f}s\n\n"
            "<i>Aah~ itna spam kar diya~ 💕</i>"
            "</blockquote>"
        )

        try:
            await message.reply(completion_msg, parse_mode="HTML")
        except Exception as e:
            logging.warning(f"Could not send completion msg: {e}")

    except asyncio.CancelledError:
        # Spam was stopped
        end_time = time.time()
        time_taken = end_time - start_time

        stop_msg = (
            "⏹️ <b>Spam Stopped~</b>\n\n"
            "<blockquote expandable>"
            f"💌 <b>Messages Sent:</b> {sent_count}\n"
            f"⏱️ <b>Time Taken:</b> {time_taken:.2f}s\n\n"
            "<i>Theek hai, ruk gaye~ 💅</i>"
            "</blockquote>"
        )
        try:
            await message.reply(stop_msg, parse_mode="HTML")
        except Exception as e:
            logging.warning(f"Could not send stop msg: {e}")

    except Exception as e:
        logging.error(f"Spam task error: {e}")
        try:
            await message.reply(style.note("🥀", style.reply_line("spam_error")), parse_mode="HTML")
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)

    finally:
        # Remove from active tasks
        boot_config.spam_tasks.pop(user_id, None)
        boot_config.spam_task_chats.pop(user_id, None)
