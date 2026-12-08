import asyncio
import html
from collections import OrderedDict
import logging
import random
import re
import secrets
import tempfile
from pathlib import Path
import time

from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter, TelegramServerError
from aiogram import F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message, FSInputFile
import aiohttp

from . import boot_config
from . import style
from . import bits_storage
from . import members_settings_admin
from . import keyboards_assets_start
from .lazy import LazyModule

mass_actions_members = LazyModule(__package__, "mass_actions_members")


# ════════════════════════════════════════════════════════════
#  /couple  — REAL member fetching + local images, no repeat
# ════════════════════════════════════════════════════════════


@boot_config.dp.message(Command("couple", ignore_mention=False))
async def cmd_couple(message: Message):
    loading = await message.reply("💘 <i>Finding today’s couple...</i>", parse_mode="HTML")

    result = await members_settings_admin.member_sync.pick_couple(message.chat.id)

    try:
        await loading.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)

    if result is None:
        await message.reply(
            "😣 There are not enough eligible members yet.\n\n"
            "<i>💡 Tip: Ask a few members to send messages first — "
            "the more people chat, the larger the pool for choosing a couple! 🌸</i>",
            parse_mode="HTML",
        )
        return

    m1, m2 = result
    mention1 = members_settings_admin.mentions_members.make_mention(m1["id"], m1["name"])
    mention2 = members_settings_admin.mentions_members.make_mention(m2["id"], m2["name"])
    line = random.choice(members_settings_admin.persona_prompts.COUPLE_LINES)

    caption = f"💞 <b>Today's Couple:</b>\n\n  {mention1}  🤝  {mention2}\n\n<blockquote expandable>{line}</blockquote>"

    if keyboards_assets_start.assets_welcome.COUPLE_IMAGES:
        idx = keyboards_assets_start.assets_welcome._pick_no_repeat(
            keyboards_assets_start.assets_welcome.COUPLE_IMAGES,
            keyboards_assets_start.assets_welcome._last_couple,
            message.chat.id,
        )
        image = keyboards_assets_start.assets_welcome.COUPLE_IMAGES[idx]
        await message.reply_photo(
            photo=FSInputFile(str(image)),
            caption=caption,
            parse_mode="HTML",
        )
    else:
        await message.reply(caption, parse_mode="HTML")


_LATEX_SYMBOLS = {
    r"\triangle": "△", r"\angle": "∠", r"\parallel": "∥", r"\perp": "⊥", r"\times": "×",
    r"\cdot": "·", r"\div": "÷", r"\pm": "±", r"\leq": "≤", r"\le": "≤", r"\geq": "≥",
    r"\ge": "≥", r"\neq": "≠", r"\approx": "≈", r"\equiv": "≡", r"\cong": "≅", r"\sim": "~",
    r"\rightarrow": "→", r"\to": "→", r"\Rightarrow": "⇒", r"\implies": "⇒",
    r"\Leftrightarrow": "⇔", r"\therefore": "∴", r"\because": "∵", r"\infty": "∞",
    r"\circ": "°", r"\degree": "°", r"\pi": "π", r"\theta": "θ", r"\alpha": "α", r"\beta": "β",
    r"\gamma": "γ", r"\delta": "δ", r"\lambda": "λ", r"\mu": "μ", r"\sigma": "σ",
    r"\Delta": "Δ", r"\sum": "∑", r"\cdots": "⋯", r"\ldots": "…", r"\dots": "…", r"\in": "∈",
    r"\subset": "⊂", r"\cup": "∪", r"\cap": "∩", r"\quad": " ",
}
_SUP_CHARS = "0123456789+-=()ni"
_SUP_MAP = str.maketrans(_SUP_CHARS, "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
_SUB_CHARS = "0123456789+-=()aehklmnoprstx"
_SUB_MAP = str.maketrans(_SUB_CHARS, "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕₖₗₘₙₒₚᵣₛₜₓ")
_MATH_RE = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|\$([^$\n]+?)\$", re.S)


def _script(part: str, table, chars: str, fallback: str) -> str:
    if part and all(c in chars for c in part):
        return part.translate(table)
    if len(part) == 1:  # h_Q stays h_Q: a letter with no Unicode subscript
        return f"{fallback}{part}"
    return f"{fallback}({part})"


def _latex_body(body: str) -> str:
    """Turn the inside of one LaTeX formula into readable Unicode text."""
    text = body
    for _ in range(3):
        text = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", text)
        text = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"√(\1)", text)
        text = re.sub(r"\\(?:textbf|textit|text|mathrm|mathbf|mathit|operatorname)\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\^\s*\\circ", "°", text)  # 90^\circ reads as 90°
    text = re.sub(r"\\[a-zA-Z]+", lambda m: _LATEX_SYMBOLS.get(m.group(0), m.group(0)[1:]), text)
    text = re.sub(r"\\[,;!:\s]", " ", text)
    text = re.sub(r"\^\{([^{}]*)\}", lambda m: _script(m.group(1), _SUP_MAP, _SUP_CHARS, "^"), text)
    text = re.sub(r"\^(\S)", lambda m: _script(m.group(1), _SUP_MAP, _SUP_CHARS, "^"), text)
    text = re.sub(r"_\{([^{}]*)\}", lambda m: _script(m.group(1), _SUB_MAP, _SUB_CHARS, "_"), text)
    text = re.sub(r"_(\S)", lambda m: _script(m.group(1), _SUB_MAP, _SUB_CHARS, "_"), text)
    text = text.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", text).strip()


def _latex_to_unicode(text: str) -> str:
    """Replace LaTeX maths ($...$, $$...$$, \\[...\\], \\(...\\)) with Unicode text.

    Telegram cannot render LaTeX, so the raw symbols showed up as clutter. A plain
    dollar amount such as '$5 and $10' is left alone because it has no LaTeX markers.
    """
    if not text or ("$" not in text and "\\" not in text):
        return text

    def repl(m: re.Match) -> str:
        display = m.group(1) is not None or m.group(2) is not None
        body = next(g for g in m.groups() if g is not None)
        if not display and not re.search(r"[\\^_{}]", body):
            # Plain $PQRS$ -> PQRS. Dollar amounts ("$5 and $10") start with a digit or space and stay.
            if not body or body[0].isspace() or body[-1].isspace() or body[0].isdigit():
                return m.group(0)
            return body
        return _latex_body(body)

    return _MATH_RE.sub(repl, text)


def _clean_ai_text(text: str) -> str:
    """Strip Markdown symbols the model leaves behind so the answer reads as clean text.

    Headings (#) become bold lines, * and - bullets become ┊ bullets, and a run-on
    "Given: * item * item" is split into one bullet per line.
    """
    text = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]*(.+?)[ \t]*$", lambda m: "**" + m.group(1).strip("* ") + "**", text)
    text = re.sub(r"(?m)^[ \t]*[*+\-][ \t]+", "┊ ", text)
    text = re.sub(r"(?<=[.:;!?)])[ \t]+\*[ \t]+(?=\S)", "\n┊ ", text)
    text = re.sub(r"\$\$", "", text)
    return text


def _rich_blocks(html_text: str) -> str:
    """Make a rich message read well: every line gets its own blockquote.

    Telegram rich messages collapse line breaks inside one blockquote, which is why
    answers came out as one run-on block. Tables and code blocks stay whole.
    """
    out = []
    for part in re.split(r"(<table>.*?</table>|<pre>.*?</pre>)", html_text or "", flags=re.S):
        if not part.strip():
            continue
        if part.startswith(("<table>", "<pre>")):
            out.append(f"<blockquote>{part}</blockquote>")
            continue
        out.extend(f"<blockquote>{line.strip()}</blockquote>" for line in part.split("\n") if line.strip())
    return "\n".join(out)


def _telegram_rich_html(text: str) -> str:
    """Convert common Markdown from AI answers to safe Telegram HTML.

    Supports bold, italic, inline code, fenced code, Markdown links, and
    clickable bare URLs. Input is treated as untrusted text and escaped first.
    """
    raw = (text or "").strip()[:6000]
    if not raw:
        return ""
    # Protect fenced code and Markdown tables before escaping model output.
    code_blocks: list[str] = []
    table_blocks: list[str] = []

    def save_block(match):
        code_blocks.append(match.group(1).strip("\n"))
        return f"ZZCODEBLOCK{len(code_blocks) - 1}ZZ"

    raw = re.sub(r"```(?:[a-zA-Z0-9_+-]+)?\s*\n?(.*?)```", save_block, raw, flags=re.S)
    raw = _latex_to_unicode(raw)

    def save_table(match):
        lines = [line.strip() for line in match.group(0).strip().splitlines() if line.strip()]
        rows = []
        for line in lines:
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells):
                continue  # Markdown header separator
            rows.append(cells)
        if not rows:
            return match.group(0)
        width = max(len(row) for row in rows)
        rendered = ["<table>"]
        for ri, row in enumerate(rows):
            row = row + [""] * (width - len(row))
            tag = "th" if ri == 0 else "td"
            rendered.append(
                "<tr>" + "".join(f"<{tag}>{html.escape(cell, quote=False)}</{tag}>" for cell in row) + "</tr>"
            )
        rendered.append("</table>")
        table_blocks.append("\n".join(rendered))
        return f"ZZRICHTABLE{len(table_blocks) - 1}ZZ"

    # Convert contiguous pipe-delimited Markdown table blocks to native rich tables.
    raw = re.sub(r"(?m)(?:^\s*\|[^\n]*\|\s*\n?){2,}", save_table, raw)
    escaped = html.escape(raw, quote=False)
    # Markdown links: [label](https://...) -> Telegram HTML link.
    escaped = re.sub(
        r"\[([^\]]{1,200})\]\((https?://[^\s)]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
        escaped,
    )
    # Inline code, then bold and italic.
    escaped = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<b>{m.group(1) or m.group(2)}</b>", escaped)
    escaped = re.sub(
        r"(?<!\*)\*([^*\n]+)\*(?!\*)|(?<!_)_([^_\n]+)_(?!_)", lambda m: f"<i>{m.group(1) or m.group(2)}</i>", escaped
    )
    # Make bare URLs clickable unless already inside an anchor.
    escaped = re.sub(
        r'(?<![="\w])(https?://[^\s<]+)',
        lambda m: (
            f'<a href="{html.escape(html.unescape(m.group(1).rstrip(".,!?)]")), quote=True)}">{m.group(1).rstrip(".,!?)]")}</a>'
            + m.group(1)[len(m.group(1).rstrip(".,!?)]")) :]
        ),
        escaped,
    )
    for i, block in enumerate(code_blocks):
        escaped = escaped.replace(f"ZZCODEBLOCK{i}ZZ", f"<pre>{html.escape(block, quote=False)}</pre>")
    for i, block in enumerate(table_blocks):
        escaped = escaped.replace(f"ZZRICHTABLE{i}ZZ", block)
    return escaped


# ════════════════════════════════════════════════════════════
#  Optional real-time web search (Gemini Google Search grounding)
#  Disabled safely unless GEMINI_SEARCH_API_KEY is configured.
# ════════════════════════════════════════════════════════════

LIVE_SEARCH_INTENT = re.compile(
    r"\b(now|right now|today|tonight|current|currently|latest|recent|breaking|news|"
    r"this week|this month|202[5-9]|weather|price today|stock price|exchange rate|"
    r"current affairs|today.s news|latest news|headlines?|top stories|world news|india news|"
    r"who won|score today|what happened|search the web|look up|online|what time|time right now|"
    r"time in [a-z]|date today|as of|live update)\b|https?://",
    re.IGNORECASE,
)


def _needs_live_search(question: str) -> bool:
    """Use live search for explicit time-sensitive or web lookup questions."""
    return bool(boot_config.GEMINI_SEARCH_API_KEYS and LIVE_SEARCH_INTENT.search(question or ""))


async def _gemini_live_search(question: str, system_prompt: str = "") -> str | None:
    """Return a grounded answer with source links, or None for graceful fallback."""
    if not boot_config.GEMINI_SEARCH_API_KEYS:
        logging.error("Live search is unavailable: configure GEMINI_SEARCH_API_KEY in Render environment")
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{boot_config.GEMINI_SEARCH_MODEL}:generateContent"
    prompt = ((system_prompt.strip() + "\n\n") if system_prompt else "") + (
        "Answer the user's question using Google Search when useful. Prioritize current, "
        "verifiable information; be clear about dates and uncertainty. Respond naturally "
        "in the language the user used. Do not invent facts or sources.\n\nQuestion: " + question[:6000]
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 900},
    }
    timeout = aiohttp.ClientTimeout(total=28)
    try:
        data = None
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for slot, api_key in enumerate(boot_config.GEMINI_SEARCH_API_KEYS, start=1):
                try:
                    async with session.post(url, params={"key": api_key}, json=payload) as response:
                        if response.status == 200:
                            data = await response.json()
                            break
                        logging.warning("Gemini live search key slot %s returned HTTP %s", slot, response.status)
                        continue
                except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                    logging.warning(
                        "Gemini live search key slot %s failed (%s); trying next key", slot, type(exc).__name__
                    )
                    continue
        if data is None:
            logging.error("All %s configured Gemini Search key(s) failed", len(boot_config.GEMINI_SEARCH_API_KEYS))
            return None

        candidates = data.get("candidates") or []
        if not candidates:
            logging.warning("Gemini live search returned no candidates")
            return None
        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        answer = "\n".join(
            part.get("text", "").strip() for part in parts if isinstance(part, dict) and part.get("text", "").strip()
        ).strip()
        if not answer:
            return None

        metadata = candidate.get("groundingMetadata") or {}
        chunks = metadata.get("groundingChunks") or []
        sources = []
        seen_urls = set()
        for chunk in chunks:
            web_source = chunk.get("web") or {}
            source_url = (web_source.get("uri") or "").strip()
            title = (web_source.get("title") or source_url or "Source").strip()
            if source_url.startswith(("https://", "http://")) and source_url not in seen_urls:
                seen_urls.add(source_url)
                sources.append(f"• {title[:120]} — {source_url}")
            if len(sources) >= 5:
                break
        if sources:
            answer += "\n\nSources:\n" + "\n".join(sources)
        return answer[:3000]
    except asyncio.CancelledError:
        raise
    except Exception:
        logging.exception("Gemini live search failed; falling back to Groq")
        return None


# ════════════════════════════════════════════════════════════
#  /search  — with search mode + reply context analysis
# ════════════════════════════════════════════════════════════



# ── Guest Mode game cards (chess / ludo keywords) ─────────────────────────
# Keyword → card. Only fires when the word appears in the mention; everything else
# goes to the normal AI answer.
GUEST_GAME_CARDS = {
    "chess": {
        "title": "♟ ᴍɪᴋᴀꜱᴀ ᴄʜᴇꜱꜱ",
        "lines": list(style.CHESS_LINES),
        "tagline": "ᴛᴀᴘ ᴛʜᴇ ʙᴜᴛᴛᴏɴ ᴛᴏ ᴏᴘᴇɴ ᴛʜᴇ ᴡᴇʙꜱɪᴛᴇ. ♟",
        "button": "♟ ᴘʟᴀʏ ᴍɪᴋᴀꜱᴀ ᴄʜᴇꜱꜱ",
        "url": "https://t.me/Ig_MikasaBot/Chess",
        "style": style.CHESS_BUTTON_STYLE,  # blue
    },
    "ludo": {
        "title": "🎲 ʟᴜᴅᴏ × ᴍɪᴋᴀꜱᴀ",
        "lines": ["♟ ᴘʟᴀʏ ᴡɪᴛʜ ғʀɪᴇɴᴅs", "☁️ ᴄʜɪʟʟ ᴡɪᴛʜ ʏᴏᴜʀ ᴄʀᴇᴡ", "🎲 ᴏɴᴇ ʀᴏʟʟ ᴄᴀɴ ᴄʜᴀɴɢᴇ ᴛʜᴇ ɢᴀᴍᴇ"],
        "tagline": "ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴏᴘᴇɴ ʟᴜᴅᴏ\nɪɴ ᴛᴇʟᴇɢʀᴀᴍ ᴀɴᴅ ᴊᴏɪɴ ᴛʜᴇ ғᴜɴ. ♡",
        "button": "🎲 ᴏᴘᴇɴ ʟᴜᴅᴏ",
        "url": "https://t.me/Ig_MikasaBot/ludo",
        "style": style.LUDO_BUTTON_STYLE,  # red
    },
}


def _guest_game_keyword(text: str) -> str | None:
    """Return 'chess' or 'ludo' if the keyword appears as a whole word, else None."""
    match = re.search(r"(?i)\b(chess|ludo)\b", text or "")
    return match.group(1).lower() if match else None


async def _send_guest_game_card(guest_query_id: str, kind: str) -> None:
    """Answer the guest query with a game card and a colored link button (same URL as /chess and /ludo).

    Attempts, in order: rich card with a styled button, the same card with an unstyled button,
    then plain text with the link, so the guest always gets a reply.
    """
    card = GUEST_GAME_CARDS[kind]
    card_html = style.blockquote(style.game_card(card["title"], card["lines"], card["tagline"]))
    button = {"text": card["button"], "url": card["url"]}
    attempts = [
        {
            "type": "article",
            "id": secrets.token_hex(8),
            "title": card["title"],
            "input_message_content": {"message_text": card_html, "parse_mode": "HTML"},
            "reply_markup": {"inline_keyboard": [[{**button, "style": card["style"]}]]},
        },
        {
            "type": "article",
            "id": secrets.token_hex(8),
            "title": card["title"],
            "input_message_content": {"message_text": card_html, "parse_mode": "HTML"},
            "reply_markup": {"inline_keyboard": [[button]]},
        },
        {
            "type": "article",
            "id": secrets.token_hex(8),
            "title": card["title"],
            "input_message_content": {
                "message_text": card["title"] + "\n" + "\n".join(card["lines"]) + "\n\n" + card["url"],
            },
        },
    ]
    for index, result in enumerate(attempts, start=1):
        try:
            await boot_config._telegram_api(
                "answerGuestQuery",
                {"guest_query_id": guest_query_id, "result": result},
            )
            logging.info("Guest game card '%s' sent (attempt %s)", kind, index)
            return
        except Exception:
            logging.exception("Guest game card '%s' rejected (attempt %s)", kind, index)


@boot_config.dp.guest_message()
async def handle_guest_message(message: Message):
    """Answer Telegram Guest Mode mentions using answerGuestQuery (Bot API 10+)."""
    guest_query_id = getattr(message, "guest_query_id", None)
    if not guest_query_id:
        logging.warning("Guest update arrived without guest_query_id; ignoring")
        return
    raw_text = (message.text or message.caption or "").strip()
    if not raw_text:
        answer = "I can help with text questions for now. Please mention me with a question."
        quoted = "(no text supplied)"
    else:
        # Remove the invoked @username without changing the user's actual question.
        username = (await boot_config._bot_me()).username or ""
        question = (
            re.sub(r"(?i)(?<!\w)@" + re.escape(username) + r"\b", "", raw_text).strip(" \t\n:,-")
            if username
            else raw_text
        )
        if not question:
            question = "Please introduce yourself and ask what I can help with."
        quoted = question[:700]
        game_kind = _guest_game_keyword(question)
        if game_kind:
            await _send_guest_game_card(guest_query_id, game_kind)
            return
        caller = getattr(message, "guest_bot_caller_user", None)
        caller_name = getattr(caller, "full_name", None) or "Telegram user"
        try:
            guest_system = (
                members_settings_admin.persona_prompts.get_system_prompt(message.chat.id)
                + members_settings_admin.persona_prompts._format_note(question)
                + "\nAnswer only the current guest request. You are responding in a chat where you are not a member; do not imply you can see other messages or the member list. Never use LaTeX, dollar signs, # headings or asterisks; write math with plain Unicode symbols. Format as short paragraphs and bullets that start with •. For proofs, give a valid argument where every step is justified. Give a complete answer and never cut it short."
            )
            # Groq is the default for ordinary Guest Mode chat. Only attempt
            # live web grounding for explicitly time-sensitive/look-up questions;
            # the Gemini Search key is optional, not a runtime requirement.
            answer = None
            if _needs_live_search(question):
                answer = await _gemini_live_search(f"{caller_name} asks: {question}", guest_system)
            if not answer:
                response = await boot_config.groq_client.chat.completions.create(
                    model=boot_config.GROQ_MODEL,
                    messages=[
                        {"role": "system", "content": guest_system},
                        {"role": "user", "content": f"{caller_name} mentioned Mikasa and asked: {question}"},
                    ],
                    max_tokens=1200,
                    temperature=0.7,
                )
                answer = (response.choices[0].message.content or "").strip()
            if not answer:
                answer = style.reply_line("busy")
        except Exception:
            logging.exception("Guest Mode response generation failed")
            answer = style.reply_line("busy")
    # answerGuestQuery posts a single guest reply in the originating chat.
    # The quote is included in the content because guest replies cannot use ordinary sendMessage.
    # Guest Mode has no ordinary sendMessage path, so render the quote and
    # the answer together as one native Rich Message. Keep the user's prompt
    # visibly quoted and format the answer consistently (rather than relying
    # on the model to happen to return Markdown).
    rich_answer = _telegram_rich_html(_clean_ai_text(members_settings_admin.persona_prompts._tables_to_code(answer)[:3500]))
    rendered = (
        "<h2>🌸 ᴍɪᴋᴀꜱᴀ</h2>\n"
        "<blockquote expandable>❝ " + html.escape(quoted) + " ❞</blockquote>\n"
        + _rich_blocks(rich_answer or style.reply_line("busy"))
    )
    try:
        # aiogram's current model lacks InputRichMessageContent; use raw Bot API schema.
        await boot_config._telegram_api(
            "answerGuestQuery",
            {
                "guest_query_id": guest_query_id,
                "result": {
                    "type": "article",
                    "id": secrets.token_hex(8),
                    "title": "Mikasa",
                    "input_message_content": {"rich_message": {"html": rendered}},
                },
            },
        )
    except Exception:
        logging.exception("Telegram rejected the native Rich Message Guest Mode reply")


@boot_config.dp.message(Command("ask", "search", ignore_mention=False))
async def cmd_search(message: Message):
    if message.from_user is None:
        return
    parts = (message.text or "").split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    chat_id = message.chat.id

    if not query:
        return await message.reply(
            style.usage_card("/ask <question>", "/ask why is the sky blue?"),
            parse_mode="HTML",
        )

    await _do_search(message, query, chat_id)


_PROOF_HINT = re.compile(r"(?i)\b(prove|proof|show that|verify)\b")


async def _check_proof(question: str, answer: str) -> str:
    """For proof questions, a second model pass checks each step and fixes any error.

    Other answers are returned unchanged. If the check fails, the original answer is kept.
    """
    if not answer or not _PROOF_HINT.search(question or ""):
        return answer
    try:
        response = await boot_config.groq_client.chat.completions.create(
            model=boot_config.GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a strict maths checker. Read the proof. If every step is valid and justified, "
                        "return it unchanged. If any step is wrong or unjustified, return a corrected, complete "
                        "proof using a standard valid argument. Plain Unicode only: no LaTeX, dollar signs, "
                        "# headings or asterisks. Output only the final answer."
                    ),
                },
                {"role": "user", "content": f"Question: {question}\n\nProof to check:\n{answer}"},
            ],
            max_tokens=1800,
            temperature=0.2,
        )
        return (response.choices[0].message.content or "").strip() or answer
    except Exception:
        logging.warning("Proof check failed; keeping the original answer", exc_info=True)
        return answer


_VISUAL_INTENT = re.compile(
    r"(?i)\b(show me|pictures?|photos?|images?|pics?|looks? like|diagrams?|illustrat\w*|sketch|"
    r"how .{0,40}? looks?|give .{0,40}? (images?|photos?|pictures?|pics?))\b"
)
_VISUAL_FILLER = re.compile(
    r"(?i)\b(can you|could you|please|send|show|give|how|me|us|some|several|a few|sample|samples|"
    r"pictures? of|photos? of|images? of|pics? of|pictures?|photos?|images?|pics?|of|looks?|look|like|"
    r"diagrams? of|illustration of|what does|what do|a|an|the)\b|[?!.,]"
)


def _visual_topic(question: str) -> str | None:
    """The thing to picture, when the question asks to see something ('show me a pangolin' -> 'pangolin')."""
    if not _VISUAL_INTENT.search(question or ""):
        return None
    topic = " ".join(_VISUAL_FILLER.sub(" ", question).split())
    return topic[:80] or None


async def _wikipedia_image(topic: str) -> tuple[list[str], str] | None:
    """Return (candidate_urls, article_intro) from Wikipedia's free API, or None. No API key needed.

    Candidates are the original file first, then a 1000px copy in case Telegram refuses the original (size limits).
    """
    params = {
        "action": "query", "format": "json", "formatversion": "2",
        "generator": "search", "gsrsearch": topic, "gsrlimit": "3",
        "prop": "pageimages|extracts", "piprop": "original|thumbnail", "pithumbsize": "1000",
        "exintro": "1", "explaintext": "1", "exsentences": "6",
    }
    headers = {"User-Agent": "MikasaBot/1.0 (Telegram bot)"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10), headers=headers) as session:
            async with session.get("https://en.wikipedia.org/w/api.php", params=params) as response:
                if response.status != 200:
                    return None
                data = await response.json()
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        logging.warning("Wikipedia image lookup failed", exc_info=True)
        return None
    fallback = None
    for page in sorted((data.get("query") or {}).get("pages") or [], key=lambda item: item.get("index", 0)):
        urls = [(page.get(key) or {}).get("source") or "" for key in ("original", "thumbnail")]
        candidates = [u for u in dict.fromkeys(urls) if u.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png"))]
        intro = (page.get("extract") or "").strip()
        if candidates:
            logging.info("Search image for %r: %s", topic, page.get("title"))
            return candidates, intro
        fallback = fallback or ([], intro)
    logging.info("Search image for %r: no picture found on Wikipedia", topic)
    return fallback


_REFUSAL = re.compile(
    r"(?i)\b(cannot|can't|can not|unable to|not able to|don't have the ability to)\b[^.!?\n]*"
    r"\b(images?|photos?|pictures?|pics?|visuals?)\b|text-based assistant"
)


def _strip_refusals(text: str) -> str:
    """Drop sentences where the model says it cannot send or create images.

    The bot attaches pictures itself, so such sentences are wrong. Lines and bullets are kept.
    """
    out = []
    for line in text.split("\n"):
        kept = [sentence for sentence in re.split(r"(?<=[.!?])\s+", line) if sentence and not _REFUSAL.search(sentence)]
        if kept:
            out.append(" ".join(kept))
        elif not line.strip():
            out.append("")
    return "\n".join(out).strip() or text


# Mikasa's search answers, keyed by (chat_id, message_id) -> (question, answer). Replies to these continue the search.
_SEARCH_REPLY_LIMIT = 500
_search_replies: "OrderedDict[tuple[int, int], tuple[str, str]]" = OrderedDict()


def _remember_search(chat_id: int, message_id: int, question: str, answer: str, history=()) -> None:
    """Keep the last 5 question/answer pairs of a search thread, so follow-ups see the recent conversation."""
    _search_replies[(chat_id, message_id)] = [*history, (question, answer[:1200])][-5:]
    while len(_search_replies) > _SEARCH_REPLY_LIMIT:
        _search_replies.popitem(last=False)


def _is_search_followup(message) -> bool:
    """A plain (non-command) reply to one of Mikasa's search answers."""
    if not isinstance(message, Message):
        return False
    replied = message.reply_to_message
    return bool(replied) and not (message.text or "").startswith("/") and (message.chat.id, replied.message_id) in _search_replies


@boot_config.dp.message(F.reply_to_message)
async def cmd_search_followup(message: Message):
    # Not a reply to a search answer: pass it on, so the normal chat handler still gets it.
    if message.from_user is None or not _is_search_followup(message):
        raise SkipHandler
    previous = list(_search_replies[(message.chat.id, message.reply_to_message.message_id)])
    await _do_search(message, message.text.strip(), message.chat.id, previous=previous)


def _to_jpeg_bytes(data: bytes) -> bytes:
    """Re-encode as JPEG on a white background: transparent PNGs otherwise show up grey in Telegram."""
    from io import BytesIO

    from PIL import Image

    with Image.open(BytesIO(data)) as source:
        rgba = source.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        out = BytesIO()
        background.save(out, "JPEG", quality=92)
        return out.getvalue()


async def _download_image(url: str) -> bytes | None:
    """Fetch an image, refusing anything over 5 MB."""
    limit = 5_000_000
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15), headers={"User-Agent": "MikasaBot/1.0 (Telegram bot)"}
        ) as session:
            async with session.get(url) as response:
                if response.status != 200:
                    return None
                if int(response.headers.get("Content-Length") or 0) > limit:
                    return None
                data = await response.read()  # the whole file; a partial read gives a truncated image
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        return None
    if len(data) > limit:
        return None
    try:
        return await asyncio.to_thread(_to_jpeg_bytes, data)
    except Exception:
        logging.warning("Could not convert search image to JPEG; trying the next size", exc_info=True)
        return None


async def _send_search_rich(message: Message, rich_html: str, photo_urls: list[str] | None) -> Message:
    """Send the answer as one message, with the photo above it when one is available.

    The photo is uploaded the same way as the /games banner. If it can't be sent, the answer goes out alone.
    """
    from .games_menu_hush import games_menu  # imported here to avoid an import cycle at startup

    for url in photo_urls or []:
        data = await _download_image(url)
        if not data:
            continue
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "search.jpg"
                path.write_bytes(data)
                payload = {
                    "chat_id": message.chat.id,
                    "rich_message": {
                        "html": '<img src="tg://photo?id=searchimg"/>' + rich_html,
                        "media": [{"id": "searchimg", "media": {"type": "photo", "media": "attach://searchimg"}}],
                    },
                    "reply_parameters": {"message_id": message.message_id, "allow_sending_without_reply": True},
                }
                raw = await games_menu._telegram_api_multipart("sendRichMessage", payload, {"searchimg": path})
            return Message.model_validate(raw)
        except Exception:
            logging.warning("Search photo could not be sent with the answer; trying the next size", exc_info=True)
    return await boot_config._send_native_rich(
        message.chat.id, html_text=rich_html, reply_to_message_id=message.message_id
    )


async def _do_search(message: Message, query: str, chat_id: int, previous: list[tuple[str, str]] | None = None):
    searching_msg = await message.reply("🔍 <i>Searching the web...</i>", parse_mode="HTML")

    # Analyse replied message context if present
    context_text = ""
    replied_mention = ""
    if previous:
        history = "\n".join(f"Q: {q}\nA: {a}" for q, a in previous)
        context_text = (
            f"\n\n[CONTEXT] Recent search conversation, oldest first:\n{history}\n"
            "The user is now following up on it. Answer the new question in that context."
        )
    elif message.reply_to_message and message.reply_to_message.text:
        r_user = message.reply_to_message.from_user
        if r_user:
            replied_mention = members_settings_admin.mentions_members.make_mention(
                r_user.id, r_user.full_name or "User"
            )
            context_text = (
                f"\n\n[CONTEXT] The user is replying to a message from {r_user.full_name}: "
                f'"{message.reply_to_message.text}"\n'
                "Analyse both the question and this context message together."
            )

    sender_name = message.from_user.full_name if message.from_user else "User"
    # Search is an information tool, not a personality/roleplay chat. Keep it
    # serious and factual even if the normal Groq chat persona is playful.
    full_system = (
        "You are Mikasa Search, a precise and serious information assistant. "
        "Answer the user's actual question directly; do not joke, flirt, roleplay, "
        "or pretend not to know ordinary facts. For school questions, teach clearly. "
        "For multiplication-table requests, provide the requested tables accurately. "
        "Use a native HTML table when the answer is naturally tabular; otherwise use "
        "short bold headings and bullets that each start with •. Never use # headings, asterisks as bullets or dollar signs. "
        "You cannot attach files yourself, but a picture may be sent separately: never say you cannot send images. "
        "For proofs, give a valid, standard argument where every step is justified. Verify arithmetic and facts, and "
        "state uncertainty rather than inventing information. Match the user's language. "
        "If context from another user's message is provided, incorporate it. "
        "Never use LaTeX, dollar signs or backslash maths: write formulas with plain Unicode symbols such as "
        "△ ∠ ∥ × ² ₁ → ≠ ≤. Give a complete, step-by-step answer, finish every proof, and never stop mid-sentence."
    ) + members_settings_admin.persona_prompts._format_note(query)
    user_content = f"{sender_name} asks: {query}{context_text}"
    topic = _visual_topic(query)
    image = await _wikipedia_image(topic) if topic else None
    if image:
        candidates, intro = image
        if intro:
            user_content += f"\n[SOURCE] Wikipedia article intro, use it for facts: {intro[:1200]}"
        if candidates:
            user_content += "\n[NOTE] A photo of the subject is attached to your answer. Describe it in text; do not say you cannot send images."

    try:
        # Search Mode uses Groq by default. Optional Gemini Google Search is
        # attempted only when the user's query clearly asks for current/live data.
        answer = None
        if _needs_live_search(query):
            answer = await _gemini_live_search(user_content, full_system)
        if not answer:
            response = await boot_config.groq_client.chat.completions.create(
                model=boot_config.GROQ_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": full_system
                        + "\nAnswer from your existing knowledge unless the user explicitly asks for live/current information. Be transparent if a fact may have changed. Do not use the normal Mikasa chat persona in Search Mode.",
                    },
                    {"role": "user", "content": user_content},
                ],
                max_tokens=1800,
                temperature=0.7,
            )
            answer = (response.choices[0].message.content or "").strip()
        answer = await _check_proof(query, _strip_refusals(answer))
        if not answer:
            answer = style.reply_line("busy")

        context_note = ""
        if replied_mention:
            context_note = f"<blockquote><i>📎 Analysed alongside {replied_mention}’s message.</i></blockquote>\n"

        # Keep the question as a compact quote and the result in its own
        # rich block. The answer converter preserves bold/italic/code/links;
        # this gives Search Mode consistent formatting even for plain-text AI
        # responses and keeps quoted user text escaped.
        rich_answer = _telegram_rich_html(_clean_ai_text(members_settings_admin.persona_prompts._tables_to_code(answer)))
        rich_answer = rich_answer or (
            style.note("🔍", style.reply_line("no_result"))
        )
        rich_answer = re.sub(r"\n{3,}", "\n\n", rich_answer).strip()
        rich_answer = re.sub(r"(?m)^[ \t]*[-=]{4,}[ \t]*$", "━━━━━━━━━━━━━━", rich_answer)
        rich_result = (
            "<h2>🔍 ᴍɪᴋᴀꜱᴀ · ꜱᴇᴀʀᴄʜ</h2>\n"
            f"{context_note}"
            f"<blockquote expandable>❝ {html.escape(query)} ❞</blockquote>\n"
            f"{_rich_blocks(rich_answer)}"
        )

        await searching_msg.delete()
        try:
            sent = await _send_search_rich(message, rich_result, image[0] if image else None)
        except Exception:
            logging.warning("Search rich reply failed; sending plain text", exc_info=True)
            sent = await message.reply(
                f"🔍 <b>ᴍɪᴋᴀꜱᴀ · ꜱᴇᴀʀᴄʜ</b>\n{html.escape(answer[:3500])}",
                parse_mode="HTML",
            )
        _remember_search(message.chat.id, sent.message_id, query, answer, history=previous or ())

    except Exception:
        logging.exception("Groq search request failed")
        try:
            await searching_msg.delete()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
        await message.reply(
            style.note("🥀", style.reply_line("busy")),
            parse_mode="HTML",
        )


# ════════════════════════════════════════════════════════════
#  MODERATION COMMANDS
# ════════════════════════════════════════════════════════════

_MASS_T0: dict[int, float] = {}  # chat_id -> monotonic start time of the running mass action


def _mod_card_timed(chat_id: int, emoji: str, title: str, rows=(), footer: str | None = None) -> str:
    """Like _mod_card, plus a 'time taken' row for the mass action that just finished."""
    rows = list(rows)
    t0 = _MASS_T0.pop(chat_id, None)
    if t0 is not None:
        secs = int(time.monotonic() - t0)
        rows.append(("⏱", "time taken", f"<b>{secs // 60}m {secs % 60}s</b>"))
    return _mod_card(emoji, title, rows, footer)


def _mod_card(emoji: str, title: str, rows=(), footer: str | None = None) -> str:
    """Small-caps moderation card with all content in a blockquote."""
    parts = [f"<b>{emoji} {bits_storage.bits_config._small_caps(title)}</b>"]
    body = "\n".join(
        f"{icon} <b>{bits_storage.bits_config._small_caps(label)}</b> : {value}" for icon, label, value in rows
    )
    if body:
        parts.append(body)
    if footer:
        parts.append(f"<i>{members_settings_admin.admin_rights._sc_html(footer)}</i>")
    return "<blockquote>" + "\n".join(parts) + "</blockquote>"


def _actor_mention(message: Message) -> str:
    u = message.from_user
    return members_settings_admin.mentions_members.make_mention(u.id, u.full_name) if u else "-"


_RIGHT_NAMES = {
    "can_restrict_members": "Ban users",
    "can_delete_messages": "Delete messages",
    "can_pin_messages": "Pin messages",
    "can_promote_members": "Add admins",
    "can_invite_users": "Invite users",
}
_RIGHTS_NEEDLES = (
    "not enough rights",
    "have no rights",
    "rights to ",
    "not enough right",
    "need to be administrator",
    "chat_admin_required",
)
_rights_block: dict[int, str] = {}  # chat_id -> missing right, set while a mass action runs


def _is_rights_error(e: Exception) -> bool:
    return any(k in members_settings_admin.admin_rights._api_error_text(e).casefold() for k in _RIGHTS_NEEDLES)


def _right_from_error(e: Exception) -> str:
    low = members_settings_admin.admin_rights._api_error_text(e).casefold()
    if any(k in low for k in ("restrict", "ban", "kick")):
        return "Ban users"
    if "delete" in low:
        return "Delete messages"
    if "pin" in low:
        return "Pin messages"
    if "promote" in low or "administrator" in low:
        return "Add admins"
    if "invite" in low:
        return "Invite users"
    return "admin"


def _rights_note(right: str) -> str:
    return members_settings_admin.admin_rights._mod_note(
        "❌",
        f"I need the {right} right in this group. Open the Administrators list, "
        "turn it on for me, then try again.",
    )


def _rights_stop_card(emoji: str, title: str, right: str, done: int, failed: int) -> str:
    return _mod_card(
        emoji,
        title + " stopped",
        [
            ("❌", "missing", f"<b>{html.escape(right)}</b> rights"),
            ("✅", "done", f"<b>{done}</b>"),
            ("⚠️", "failed", f"<b>{failed}</b>"),
        ],
        footer="Grant me that permission and run it again.",
    )


async def _bot_missing_right(chat_id: int, attr: str) -> str | None:
    """Name the right Mikasa lacks in this group, or None when she has it (or it can't be checked)."""
    try:
        me = await boot_config._bot_me()
        member = await boot_config.bot.get_chat_member(chat_id, me.id)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return None
    if member.status == "creator" or getattr(member, attr, False):
        return None
    return _RIGHT_NAMES.get(attr, "admin")


async def _refuse_in_dm(message: Message) -> bool:
    """Moderation runs in groups only. In a DM, reply with that and return True."""
    if message.chat.type != "private":
        return False
    await message.reply(
        members_settings_admin.admin_rights._mod_note(
            "ℹ️", "Moderation works in groups only. Use this command in the group, not in my DM."
        ),
        parse_mode="HTML",
    )
    return True


async def _need_rights(message: Message, *attrs: str) -> bool:
    """Reply and return True when the command cannot run here: a DM, or a missing right."""
    if await _refuse_in_dm(message):
        return True
    for attr in attrs:
        missing = await _bot_missing_right(message.chat.id, attr)
        if missing:
            await message.reply(_rights_note(missing), parse_mode="HTML")
            return True
    return False


def _mass_halted(chat_id: int) -> bool:
    return chat_id in mass_actions_members.mass_kick_ban._mass_cancel or chat_id in _rights_block


async def _api_retry(call_factory, attempts: int = 5, chat_id: int | None = None) -> bool:
    """Run a Bot API call, surviving flood waits and transient network errors."""
    for attempt in range(attempts):
        try:
            await call_factory()
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(max(1, int(e.retry_after) + 1))
        except (TelegramNetworkError, TelegramServerError):
            await asyncio.sleep(min(8, 1.5**attempt))
        except TelegramAPIError as e:
            if chat_id is not None and _is_rights_error(e):
                _rights_block[chat_id] = _right_from_error(e)  # stops the running mass loop
            logging.warning("Moderation API call rejected: %s", e)
            return False
        except Exception as e:
            logging.warning("Moderation API call failed: %s", e)
            return False
    return False


async def _remove_member(chat_id: int, user_id: int, permanent: bool) -> bool:
    """permanent=True -> BAN (stays banned). permanent=False -> KICK (can rejoin)."""
    if not await _api_retry(lambda: boot_config.bot.ban_chat_member(chat_id, user_id), chat_id=chat_id):
        return False
    if permanent:
        return True
    # KICK = remove, then lift the ban so they can rejoin with a link.
    return await _api_retry(
        lambda: boot_config.bot.unban_chat_member(chat_id, user_id, only_if_banned=True), chat_id=chat_id
    )
