"""Text-to-speech, /say, word describer custom word, /addid and /removeid.

Part of bot/mikasa_parts/keyboards_assets_start/ (one of several parts)."""

import asyncio
import base64
import logging
import os
import subprocess
import tempfile

from aiogram import F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message, FSInputFile
import aiohttp

from .. import boot_config
from .. import style
from .. import members_settings_admin
from ..lazy import LazyModule


def _write_bytes(path: str, data: bytes) -> None:
    with open(path, "wb") as fh:
        fh.write(data)


def _is_nonempty_file(path: str) -> bool:
    return os.path.exists(path) and os.path.getsize(path) > 0

couple_search_moderation = LazyModule("bot.mikasa_parts", "couple_search_moderation")
scramble_wordseek = LazyModule("bot.mikasa_parts", "scramble_wordseek")


# Static home caption used when navigating back via button
HOME_CAPTION = (
    "<blockquote>🌸 <b>ᴍɪᴋᴀꜱᴀ · ᴍᴀɪɴ ᴍᴇɴᴜ</b>\n━━━━━━━━━━━━━━━━━━\nChoose a section below to continue. 👇</blockquote>"
)

# ════════════════════════════════════════════════════════════
#  /start  — sends a different local video every time
# ════════════════════════════════════════════════════════════


def _extract_tts_audio(body) -> bytes | None:
    """Return decoded PCM bytes from a generateContent response, or None if there are none."""
    if not isinstance(body, dict):
        return None
    for candidate in body.get("candidates", []) or []:
        content = candidate.get("content", {}) or {}
        for part in content.get("parts", []) or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            encoded = inline.get("data")
            if encoded:
                try:
                    audio = base64.b64decode(encoded)
                except (ValueError, TypeError):
                    continue
                if audio:
                    return audio
    return None


def _tts_finish_reason(body) -> str:
    """Short diagnostic for why a response had no audio (safety block, text reply, etc.)."""
    if not isinstance(body, dict):
        return "non-JSON body"
    candidates = body.get("candidates", []) or []
    if not candidates:
        feedback = body.get("promptFeedback", {}) or {}
        return f"no candidates, blockReason={feedback.get('blockReason', 'unknown')}"
    reason = str(candidates[0].get("finishReason", "unknown"))
    texts = [
        str(part.get("text", ""))[:60]
        for part in (candidates[0].get("content", {}) or {}).get("parts", []) or []
        if part.get("text")
    ]
    return f"{reason}, text={texts[0]!r}" if texts else reason


async def _gemini_tts_pcm(text: str, language: str) -> bytes:
    """Generate PCM speech with Gemini TTS, rotating through all configured API keys."""
    if not boot_config.GEMINI_TTS_API_KEYS:
        raise RuntimeError(
            "Gemini TTS keys are not configured. Set GEMINI_TTS_API_KEY (and optional numbered keys) in Render."
        )

    # Bounded per-key attempts; timeout/network failures do not abort rotation.
    failures: list[str] = []
    timeout = aiohttp.ClientTimeout(total=24, connect=5, sock_read=18)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for index, api_key in enumerate(boot_config.GEMINI_TTS_API_KEYS, start=1):
            url = (
                "https://generativelanguage.googleapis.com/v1beta/"
                f"models/{boot_config.GEMINI_TTS_MODEL}:generateContent"
            )
            # Gemini TTS models do not take system instructions. The documented way to set
            # delivery is a short "Say <style>:" lead-in inside the text; the model treats it
            # as direction and speaks only what follows the colon.
            style_lead_in = (
                "Say in a calm, warm, mature Indian woman's voice, around 30 years old, with a natural "
                "Indian English accent, grounded, confident and unhurried, never childish or sing-song: "
            )
            generation_config = {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": boot_config.GEMINI_TTS_VOICE}}},
            }
            payload = {
                "contents": [{"parts": [{"text": style_lead_in + text}]}],
                "generationConfig": generation_config,
            }
            # Attempt 1 uses the style lead-in. If the model answers with text instead of
            # audio (or rejects the lead-in), attempt 2 sends ONLY the user's text.
            # Instruction text is never sent on attempt 2, so it can't be spoken aloud.
            attempts = [payload, {"contents": [{"parts": [{"text": text}]}], "generationConfig": generation_config}]
            try:
                for attempt_no, attempt_payload in enumerate(attempts, start=1):
                    async with session.post(url, params={"key": api_key}, json=attempt_payload) as response:
                        body = await response.json(content_type=None)
                    error = body.get("error", {}) if isinstance(body, dict) else {}
                    message = str(error.get("message", f"HTTP {response.status}"))

                    if response.status != 200:
                        # Keep logs concise; do not expose API keys or raw provider payloads.
                        failures.append(f"key slot {index}: HTTP {response.status}: {message[:100]}")
                        if response.status == 400 and attempt_no == 1:
                            continue
                        break

                    audio = _extract_tts_audio(body)
                    if audio:
                        return audio

                    finish = _tts_finish_reason(body)
                    failures.append(f"key slot {index} attempt {attempt_no}: no audio data (finishReason={finish})")
                    if attempt_no == 1:
                        continue
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                failures.append(f"key slot {index}: {type(exc).__name__}: {str(exc)[:120]}")
            except Exception as exc:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                failures.append(f"key slot {index}: {type(exc).__name__}: {str(exc)[:120]}")

    logging.warning(
        "Gemini TTS failed for all %s configured key(s): %s", len(boot_config.GEMINI_TTS_API_KEYS), " | ".join(failures)
    )
    raise RuntimeError(
        "All configured Gemini TTS keys failed. Check quota, model access, or network timeout and try again later."
    )


@boot_config.dp.message(Command("say", ignore_mention=False))
async def cmd_say(message: Message):
    """Generate a Telegram voice note with Gemini TTS and automatic three-key fallback."""
    raw_text = (message.text or "").partition(" ")[2].strip()
    if not raw_text:
        return await message.reply(
            "🎙️ <b>Mikasa Voice</b>\n\n"
            "Usage: <code>/say Hello, how are you?</code>\n"
            "Hindi voice: <code>/say hi नमस्ते, कैसे हो?</code>",
            parse_mode="HTML",
        )

    language = "default"
    lowered = raw_text.lower()
    if lowered.startswith("hi "):
        language, raw_text = "hi", raw_text[3:].strip()
    elif lowered.startswith("en "):
        language, raw_text = "en", raw_text[3:].strip()

    if not raw_text:
        return await message.reply(style.reply_line("speak_text"))
    if len(raw_text) > 1000:
        return await message.reply(
            style.note("🥀", style.reply_line("too_long")),
            parse_mode="HTML",
        )
    if not boot_config.GEMINI_TTS_API_KEYS:
        return await message.reply(
            style.note("🥀", style.reply_line("voice_unavailable")),
            parse_mode="HTML",
        )

    status = await message.reply("🎙️ <i>Mikasa is preparing her voice...</i>", parse_mode="HTML")
    pcm_path = None
    voice_path = None
    try:
        import imageio_ffmpeg

        pcm = await _gemini_tts_pcm(raw_text, language)
        # Gemini 3.8 TTS returns WAV; legacy preview models return raw PCM.
        is_wav = pcm.startswith(b"RIFF") and pcm[8:12] == b"WAVE"
        fd, pcm_path = tempfile.mkstemp(prefix="mikasa_gemini_tts_", suffix=".wav" if is_wav else ".pcm")
        os.close(fd)
        await asyncio.to_thread(_write_bytes, pcm_path, pcm)

        fd, voice_path = tempfile.mkstemp(prefix="mikasa_voice_", suffix=".ogg")
        os.close(fd)
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        # WAV carries its own format; legacy PCM requires explicit 24 kHz mono metadata.
        input_args = ["-i", pcm_path] if is_wav else ["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", pcm_path]
        result = await asyncio.to_thread(
            subprocess.run,
            [ffmpeg, "-y", *input_args, "-vn", "-c:a", "libopus", "-b:a", "32k", "-application", "voip", voice_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=60,
        )
        if result.returncode != 0 or not await asyncio.to_thread(_is_nonempty_file, voice_path):
            raise RuntimeError("PCM-to-Opus conversion failed: " + result.stderr.decode(errors="ignore")[-1000:])

        await message.answer_voice(
            voice=FSInputFile(voice_path, filename="mikasa_voice.ogg"),
            caption="🎀 Spoken by Mikasa",
        )
        await status.delete()
    except Exception:
        logging.exception("/say Gemini TTS generation failed")
        try:
            await status.edit_text(
                style.note("🥀", style.reply_line("voice_failed")),
                parse_mode="HTML",
            )
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    finally:
        for temporary_path in (pcm_path, voice_path):
            if temporary_path:
                try:
                    os.remove(temporary_path)
                except OSError:
                    pass


@boot_config.dp.message(F.chat.type == "private")
async def worddescriber_custom_word(message: Message):
    if message.from_user is None:
        return
    chat_id = scramble_wordseek.describe_game.describe_custom_sessions.get(message.from_user.id)
    if chat_id is None:
        raise SkipHandler
    state = scramble_wordseek.describe_game.active_describer.get(chat_id)
    word = (message.text or "").strip()
    if word.startswith("/"):
        raise SkipHandler  # commands must still work while a custom word is pending
    if not state:
        scramble_wordseek.describe_game.describe_custom_sessions.pop(message.from_user.id, None)
        await members_settings_admin.admin_rights._reply_to(message, "🥀 That WordDescriber game has ended.")
        return
    if not word or len(word) > 60 or len(word.split()) > 6 or word.startswith("/"):
        await members_settings_admin.admin_rights._reply_to(
            message, style.reply_line("bad_text")
        )
        return
    state["word"] = word
    state["count"] = 0
    scramble_wordseek.describe_game.describe_custom_sessions.pop(message.from_user.id, None)
    await members_settings_admin.admin_rights._reply_to(
        message, "✨ Custom word saved! The group’s WordDescriber word has been updated."
    )
    try:
        await boot_config.bot.send_message(
            chat_id,
            "✍️ <b>ᴄᴜꜱᴛᴏᴍ ᴡᴏʀᴅ ꜱᴇᴛ!</b>\nThe secret word has been updated.",
            parse_mode="HTML",
        )
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


@boot_config.dp.message(Command("addid", ignore_mention=False))
async def cmd_addid(message: Message):
    """Delegate bot-owner command access; only the primary owner may add IDs."""
    if message.from_user is None or message.from_user.id != boot_config.OWNER_ID:
        return await message.reply(
            couple_search_moderation._mod_card(
                "🔒", "owner only", [("⛔", "access", "only the primary owner can manage trusted IDs")]
            ),
            parse_mode="HTML",
        )
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdecimal() or int(parts[1]) <= 0:
        return await message.reply(
            couple_search_moderation._mod_card("🪪", "add trusted ID", [("✦", "usage", "<code>/addid [id]</code>")]),
            parse_mode="HTML",
        )
    user_id = int(parts[1])
    if user_id in boot_config.BOT_OWNER_IDS:
        return await message.reply(
            couple_search_moderation._mod_card("ℹ️", "already trusted", [("🪪", "user ID", f"<code>{user_id}</code>")]),
            parse_mode="HTML",
        )
    boot_config.BOT_OWNER_IDS.add(user_id)
    try:
        boot_config._save_bot_owner_ids()
    except Exception:
        boot_config.BOT_OWNER_IDS.discard(user_id)
        logging.exception("Could not persist delegated owner ID")
        return await message.reply(
            couple_search_moderation._mod_card(
                "❌", "save failed", [("⚠️", "storage", "try again in a moment")]
            ),
            parse_mode="HTML",
        )
    await message.reply(
        couple_search_moderation._mod_card(
            "✅",
            "trusted ID added",
            [("🪪", "user ID", f"<code>{user_id}</code>"), ("🔐", "access", "exclusive owner features enabled")],
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("removeid", ignore_mention=False))
async def cmd_removeid(message: Message):
    """Revoke delegated owner-feature access; primary owner is immutable."""
    if message.from_user is None or message.from_user.id != boot_config.OWNER_ID:
        return await message.reply(
            couple_search_moderation._mod_card(
                "🔒", "owner only", [("⛔", "access", "only the primary owner can manage trusted IDs")]
            ),
            parse_mode="HTML",
        )
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdecimal() or int(parts[1]) <= 0:
        return await message.reply(
            couple_search_moderation._mod_card(
                "🪪", "remove trusted ID", [("✦", "usage", "<code>/removeid [id]</code>")]
            ),
            parse_mode="HTML",
        )
    user_id = int(parts[1])
    if user_id == boot_config.OWNER_ID:
        return await message.reply(
            couple_search_moderation._mod_card(
                "🛡", "primary owner protected", [("⛔", "action", "the primary owner stays")]
            ),
            parse_mode="HTML",
        )
    if user_id not in boot_config.BOT_OWNER_IDS:
        return await message.reply(
            couple_search_moderation._mod_card("ℹ️", "ID not found", [("🪪", "user ID", f"<code>{user_id}</code>")]),
            parse_mode="HTML",
        )
    boot_config.BOT_OWNER_IDS.discard(user_id)
    try:
        boot_config._save_bot_owner_ids()
    except Exception:
        boot_config.BOT_OWNER_IDS.add(user_id)
        logging.exception("Could not persist removed delegated owner ID")
        return await message.reply(
            couple_search_moderation._mod_card(
                "❌", "save failed", [("⚠️", "storage", "try again in a moment")]
            ),
            parse_mode="HTML",
        )
    await message.reply(
        couple_search_moderation._mod_card(
            "✅",
            "trusted ID removed",
            [("🪪", "user ID", f"<code>{user_id}</code>"), ("🔐", "access", "exclusive owner features revoked")],
        ),
        parse_mode="HTML",
    )
