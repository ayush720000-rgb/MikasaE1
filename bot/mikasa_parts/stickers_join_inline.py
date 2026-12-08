import asyncio
import html
import logging
import random
import secrets

from aiogram import F
from aiogram.filters import Command, ChatMemberUpdatedFilter, JOIN_TRANSITION
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ChatMemberUpdated,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
)

from . import boot_config
from . import style
from . import members_settings_admin
from . import keyboards_assets_start
from . import spaces_registry
from . import broadcast_massmod
from . import mass_actions_members
from . import chat_party_games
from . import member_store


# ════════════════════════════════════════════════════════════
#  STICKER SYSTEM
# ════════════════════════════════════════════════════════════


_sticker_reload_running = False


async def load_stickers(attempts: int = 5):
    """Fetch all sticker file_ids from the pack. Retries on transient Telegram errors (e.g. 502 Bad Gateway)."""
    delay = 3
    for attempt in range(1, attempts + 1):
        try:
            pack = await boot_config.bot.get_sticker_set(members_settings_admin.persona_prompts.STICKER_PACK)
            members_settings_admin.persona_prompts.STICKER_IDS.clear()
            members_settings_admin.persona_prompts.STICKER_IDS.extend(s.file_id for s in pack.stickers)
            logging.info(
                f"🌸 Loaded {len(members_settings_admin.persona_prompts.STICKER_IDS)} stickers from {members_settings_admin.persona_prompts.STICKER_PACK}"
            )
            return True
        except Exception as e:
            if attempt == attempts:
                logging.warning(f"Could not load sticker pack after {attempts} attempts: {e}")
                return False
            logging.info(f"Sticker pack load failed (attempt {attempt}/{attempts}), retrying in {delay}s: {e}")
            await asyncio.sleep(delay)
            delay *= 2


async def _reload_stickers_once():
    """Background reload used when a sticker arrives and the pool is still empty."""
    global _sticker_reload_running
    try:
        await load_stickers()
    finally:
        _sticker_reload_running = False


def random_sticker() -> str | None:
    """Return a random sticker file_id or None if pool empty."""
    return (
        random.choice(members_settings_admin.persona_prompts.STICKER_IDS)
        if members_settings_admin.persona_prompts.STICKER_IDS
        else None
    )


# ── Handler: when Mikasa receives a sticker → always reply with one ──


@boot_config.dp.message(F.sticker)
async def on_sticker(message: Message):
    """Reply to any sticker sent to Mikasa with a random sticker from the pack."""
    # Only reply if addressed (group) or always in DM
    if message.chat.type != "private" and not await chat_party_games.conversation_replies._should_reply(message):
        return
    global _sticker_reload_running
    if not members_settings_admin.persona_prompts.STICKER_IDS and not _sticker_reload_running:
        _sticker_reload_running = True
        boot_config._spawn(_reload_stickers_once())
    sticker = random_sticker()
    if sticker:
        sent = await message.reply_sticker(sticker)
        # Register it so a group member replying to this sticker gets an answer too.
        chat_party_games.conversation_replies._remember_conversation_reply(message.chat.id, sent.message_id)


# ════════════════════════════════════════════════════════════
#  BOT ADDED TO GROUP — self-introduction
# ════════════════════════════════════════════════════════════


def _chat_member_is_present(member) -> bool:
    return member.status in {"member", "administrator", "creator"} or (
        member.status == "restricted" and getattr(member, "is_member", False)
    )


@boot_config.dp.chat_member()
async def on_member_joined(event: ChatMemberUpdated):
    """Track Bot API membership updates, including joins and departures."""
    if event.chat.type == "private":
        return
    old_member = event.old_chat_member
    member = event.new_chat_member
    user = member.user
    was_present = _chat_member_is_present(old_member)
    is_present = _chat_member_is_present(member)
    if is_present:
        members_settings_admin.mentions_members.record_member(event.chat.id, user)
        if (
            not was_present
            and not user.is_bot
            and members_settings_admin.mentions_members._welcome_enabled(event.chat.id)
        ):
            try:
                name_mention = members_settings_admin.mentions_members._user_mention(
                    user.id,
                    user.first_name or "Friend",
                    getattr(user, "last_name", None),
                    event.chat.id,
                )
                await keyboards_assets_start.assets_welcome.send_join_welcome(
                    event.chat.id, name_mention, event.chat.title or ""
                )
            except Exception as error:
                logging.warning(
                    "Could not send member welcome to %s: %s",
                    event.chat.id,
                    error,
                )
    elif member.status in {"left", "kicked"} or (
        member.status == "restricted" and not getattr(member, "is_member", True)
    ):
        pool = boot_config.seen_members.get(event.chat.id, {})
        if pool.pop(user.id, None) is not None:
            members_settings_admin.persona_prompts._save_members()


@boot_config.dp.my_chat_member(ChatMemberUpdatedFilter(JOIN_TRANSITION))
async def on_bot_added(event: ChatMemberUpdated):
    """Send a self-introduction when Mikasa is added to a group."""
    chat = event.chat
    spaces_registry._note_group(chat)
    if chat.type == "private":
        broadcast_massmod.shared_state._note_dm_user(event.from_user)
    if chat.type not in ("group", "supergroup"):
        return
    try:
        await keyboards_assets_start.assets_welcome.send_group_welcome(
            chat.id, keyboards_assets_start.assets_welcome.BOT_ADDED_WELCOME
        )
    except Exception as e:
        logging.warning(f"Could not send group intro to {chat.id}: {e}")
    if event.new_chat_member.status == "administrator" and members_settings_admin.mentions_members.MEMBER_TRACKING:
        await _silent_scan(chat.id)


async def _silent_scan(chat_id: int) -> None:
    """Record the group's members quietly. Nothing is posted in the group."""
    if not members_settings_admin.mentions_members.MEMBER_TRACKING:
        return
    try:
        await mass_actions_members.mass_kick_ban._bootstrap_members(chat_id)
    except Exception:
        logging.warning("Silent scan failed for %s", chat_id, exc_info=True)
    finally:
        await member_store.release(chat_id)


@boot_config.dp.my_chat_member()
async def on_bot_status_change(event: ChatMemberUpdated):
    """Mikasa promoted to admin in a group -> start full member tracking."""
    if event.chat.type == "private":
        if event.new_chat_member.status in ("kicked", "left"):
            broadcast_massmod.shared_state._forget_dm_user(event.from_user.id)
        elif event.new_chat_member.status == "member":
            broadcast_massmod.shared_state._note_dm_user(event.from_user)
        return
    if event.new_chat_member.status in ("left", "kicked"):
        spaces_registry._forget_group(event.chat.id)
    elif event.new_chat_member.status in ("member", "administrator", "restricted"):
        spaces_registry._note_group(event.chat)
    if (
        members_settings_admin.mentions_members.MEMBER_TRACKING
        and event.chat.type in ("group", "supergroup")
        and event.new_chat_member.status == "administrator"
        and event.old_chat_member.status != "administrator"
    ):
        await _silent_scan(event.chat.id)


# ════════════════════════════════════════════════════════════
#  INLINE MODE — @Ig_MikasaBot <question> → Ask AI
# ════════════════════════════════════════════════════════════

INLINE_SYSTEM = (
    "You are a smart, concise AI assistant. "
    "Answer the user's question clearly and accurately. "
    "Keep answers short (2–5 sentences max) unless more detail is truly needed. "
    "No roleplay, no personality — just clean, helpful answers. "
    "Use simple, common, everyday words and avoid needlessly complex vocabulary. "
    "If the question is vague, give the most useful interpretation."
)


@boot_config.dp.inline_query()
async def handle_inline_query(query: InlineQuery):
    q = query.query.strip()

    # Show a placeholder while user is still typing
    if not q:
        await query.answer(
            results=[
                InlineQueryResultArticle(
                    id="placeholder",
                    title="🤖 Ask AI",
                    description="Type your question after the bot username…",
                    input_message_content=InputTextMessageContent(message_text="❓ Type a question~"),
                )
            ],
            cache_time=0,
            is_personal=True,
        )
        return

    # Call Groq for a clean AI answer
    try:
        res = await boot_config.groq_client.chat.completions.create(
            model=boot_config.GROQ_MODEL,
            messages=[
                {"role": "system", "content": INLINE_SYSTEM},
                {"role": "user", "content": q},
            ],
            max_tokens=300,
            temperature=0.7,
        )
        answer = res.choices[0].message.content.strip()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        answer = style.note("🥀", style.reply_line("busy"))

    result = InlineQueryResultArticle(
        id="ai_answer",
        title="🤖 Ask AI",
        description=answer[:120] + ("…" if len(answer) > 120 else ""),
        input_message_content=InputTextMessageContent(
            message_text=f"❓ <b>{html.escape(q)}</b>\n\n{answer if answer.startswith('<blockquote>') else html.escape(answer)}",
            parse_mode="HTML",
        ),
    )

    await query.answer(
        results=[result],
        cache_time=10,
        is_personal=True,
    )


# ── Inline font styler (same-message preview) ─────────────────
_FONT_SESSIONS: dict[str, str] = {}
_FONT_BODY: dict[str, str] = {}  # token -> last rendered card (kept so paging can rebuild the message)


def _font_card(text: str, style: str | None = None) -> str:
    """Preview card: the styled text sits in a blockquote as monospace so it is easy to copy."""
    title = "<b>ғᴏɴᴛ sᴛʏʟᴇʀ</b>" + (f" · {html.escape(style)}" if style else "")
    return f"{title}\n\n<blockquote><code>{html.escape(text)}</code></blockquote>"


def _font_trim_sessions(limit: int = 300) -> None:
    for store in (_FONT_SESSIONS, _FONT_BODY):
        while len(store) > limit:
            store.pop(next(iter(store)), None)


async def _font_show(
    bot_or_message_chat: int, message_id: int, token: str, body: str, page: int | None, keep_buttons: bool = True
) -> None:
    """Edit the font message in place. Buttons live inside the rich message; keyboard is only a fallback."""
    _FONT_BODY[token] = body
    rich = body + (_font_buttons_html(token, page or 0) if keep_buttons else "")
    try:
        await boot_config._telegram_api(
            "editMessageText",
            {
                "chat_id": bot_or_message_chat,
                "message_id": message_id,
                "rich_message": {"html": rich},
            },
        )
    except Exception:
        logging.exception("Font in-message edit failed; using keyboard fallback")
        payload = {"chat_id": bot_or_message_chat, "message_id": message_id, "rich_message": {"html": body}}
        if keep_buttons:
            payload["reply_markup"] = _font_keyboard(token, page or 0).model_dump(mode="json", exclude_none=True)
        await boot_config._telegram_api("editMessageText", payload)


_FONT_STYLES = [
    "Typewriter",
    "Outline",
    "Serif",
    "Bold Serif",
    "Italic Serif",
    "Small Caps",
    "Script",
    "Bold Script",
    "Tiny",
    "Sans",
    "Bold Sans",
    "Italic Sans",
    "Circled",
    "Gothic",
    "Clouds",
    "Happy",
    "Sad",
]

_FONT_MAPS = {
    "Typewriter": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣",
    ),
    "Outline": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ𝕒𝕓𝕔𝕕𝕖𝕗𝕘𝕙𝕚𝕛𝕜𝕝𝕞𝕟𝕠𝕡𝕢𝕣𝕤𝕥𝕦𝕧𝕨𝕩𝕪𝕫",
    ),
    "Serif": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳",
    ),
    "Italic Serif": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧",
    ),
    "Small Caps": ("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ"),
    "Script": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵𝒶𝒷𝒸𝒹ℯ𝒻ℊ𝒽𝒾𝒿𝓀𝓁𝓂𝓃ℴ𝓅𝓆𝓇𝓈𝓉𝓊𝓋𝓌𝓍𝓎𝓏",
    ),
    "Bold Script": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝓐𝓑𝓒𝓓𝓔𝓕𝓖𝓗𝓘𝓙𝓚𝓛𝓜𝓝𝓞𝓟𝓠𝓡𝓢𝓣𝓤𝓥𝓦𝓧𝓨𝓩𝓪𝓫𝓬𝓭𝓮𝓯𝓰𝓱𝓲𝓳𝓴𝓵𝓶𝓷𝓸𝓹𝓺𝓻𝓼𝓽𝓾𝓿𝔀𝔁𝔂𝔃",
    ),
    "Sans": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝖠𝖡𝖢𝖣𝖤𝖥𝖦𝖧𝖨𝖩𝖪𝖫𝖬𝖭𝖮𝖯𝖰𝖱𝖲𝖳𝖴𝖵𝖶𝖷𝖸𝖹𝖺𝖻𝖼𝖽𝖾𝖿𝗀𝗁𝗂𝗃𝗄𝗅𝗆𝗇𝗈𝗉𝗊𝗋𝗌𝗍𝗎𝗏𝗐𝗑𝗒𝗓",
    ),
    "Bold Sans": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇",
    ),
    "Circled": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ",
    ),
    "Gothic": (
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝔄𝔅ℭ𝔇𝔈𝔉𝔊ℌℑ𝔍𝔎𝔏𝔐𝔑𝔒𝔓𝔔ℜ𝔖𝔗𝔘𝔙𝔚𝔛𝔜ℨ𝔞𝔟𝔠𝔡𝔢𝔣𝔤𝔥𝔦𝔧𝔨𝔩𝔪𝔫𝔬𝔭𝔮𝔯𝔰𝔱𝔲𝔳𝔴𝔵𝔶𝔷",
    ),
}


def _font_transform(text: str, style: str) -> str:
    if style == "Clouds":
        return "☁️ " + " ".join(text) + " ☁️"
    if style == "Happy":
        return "".join(c + ("̈" if c.isalpha() else "") for c in text)
    if style == "Sad":
        return "".join(c + ("̤" if c.isalpha() else "") for c in text)
    if style == "Tiny":
        return text.translate(str.maketrans("abcdefghijklmnopqrstuvwxyz", "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖᑫʳˢᵗᵘᵛʷˣʸᶻ"))
    source, target = _FONT_MAPS.get(style, ("", ""))
    return text.translate(str.maketrans(source, target)) if source and len(source) == len(target) else text


# Each button label is rendered in the font style it applies.
# Keep the style names recognizable while making the preview buttons self-demonstrating.
_FONT_BUTTON_LABELS = {
    name: _font_transform(name.lower() if name == "Small Caps" else name, name) for name in _FONT_STYLES
}


def _font_keyboard(token: str, page: int = 0) -> InlineKeyboardMarkup:
    start, end = page * 15, min((page + 1) * 15, len(_FONT_STYLES))
    styles = _FONT_STYLES[start:end]
    rows = [
        [
            InlineKeyboardButton(
                text=_FONT_BUTTON_LABELS.get(name, name),
                callback_data=f"font:{token}:{_FONT_STYLES.index(name)}:{page}",
            )
            for name in styles[i : i + 3]
        ]
        for i in range(0, len(styles), 3)
    ]
    nav = []
    if page:
        nav.append(InlineKeyboardButton(text="⬅ ᴘʀᴇᴠ", callback_data=f"fontpage:{token}:{page - 1}"))
    nav.append(InlineKeyboardButton(text="ᴄʟᴏꜱᴇ", callback_data=f"fontclose:{token}"))
    if end < len(_FONT_STYLES):
        nav.append(InlineKeyboardButton(text="ɴᴇxᴛ ➜", callback_data=f"fontpage:{token}:{page + 1}"))
    rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _font_buttons_html(token: str, page: int = 0) -> str:
    """Font picker buttons inside the rich message (Bot API 10.3), grey like the reference."""
    start, end = page * 15, min((page + 1) * 15, len(_FONT_STYLES))
    styles = _FONT_STYLES[start:end]
    out = []
    for i in range(0, len(styles), 3):
        row = "".join(
            f'<tg-button type="callback_data" data="font:{token}:{_FONT_STYLES.index(name)}:{page}">'
            f"{html.escape(_FONT_BUTTON_LABELS.get(name, name))}</tg-button>"
            for name in styles[i : i + 3]
        )
        out.append(f"<tg-button-row>{row}</tg-button-row>")
    nav = [f'<tg-button type="callback_data" data="fontclose:{token}">CLOSE</tg-button>']
    if page:
        nav.append(f'<tg-button type="callback_data" data="fontpage:{token}:{page - 1}">⬅ PREV</tg-button>')
    if end < len(_FONT_STYLES):
        nav.append(f'<tg-button type="callback_data" data="fontpage:{token}:{page + 1}">NEXT ➜</tg-button>')
    out.append(f"<tg-button-row>{''.join(nav)}</tg-button-row>")
    return "\n" + "\n".join(out)


@boot_config.dp.message(Command("font", "fonts", ignore_mention=False))
async def font_styler_command(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    original = parts[1].strip() if len(parts) > 1 else ""
    if not original:
        await message.reply(
            "<blockquote>╭─── ୨♡୧  <b>ғᴏɴᴛ sᴛʏʟᴇʀ</b>\n┊ Usage: <code>/font Hello World!</code>\n╰</blockquote>",
            parse_mode="HTML",
        )
        return
    original = original[:3500]
    token = secrets.token_urlsafe(5).replace("-", "a").replace("_", "b")[:8]
    _FONT_SESSIONS[token] = original
    body = _font_card(original)
    _FONT_BODY[token] = body
    _font_trim_sessions()
    try:
        await boot_config._send_native_rich(
            message.chat.id, html_text=body + _font_buttons_html(token), reply_to_message_id=message.message_id
        )
    except Exception:
        logging.exception("Font buttons in-message failed; using keyboard fallback")
        await boot_config._send_native_rich(
            message.chat.id, html_text=body, reply_markup=_font_keyboard(token), reply_to_message_id=message.message_id
        )


@boot_config.dp.callback_query(F.data.startswith("font:"))
async def font_styler_callback(query: CallbackQuery):
    await apply_font_choice(query)


async def apply_font_choice(query: CallbackQuery):
    try:
        _, token, idx, page = query.data.split(":")
        original = _FONT_SESSIONS.get(token)
        if original is None or query.message is None:
            await query.answer(style.reply_line("expired"), show_alert=True)
            return
        font_style = _FONT_STYLES[int(idx)]
        await _font_show(
            query.message.chat.id,
            query.message.message_id,
            token,
            _font_card(_font_transform(original, font_style), font_style),
            int(page),
        )
        await query.answer(font_style)
    except (ValueError, IndexError):
        await query.answer("Could not apply that font.", show_alert=True)


@boot_config.dp.callback_query(F.data.startswith("fontpage:"))
async def font_styler_page(query: CallbackQuery):
    try:
        _, token, page = query.data.split(":")
        body = _FONT_BODY.get(token)
        if body is None or query.message is None:
            await query.answer(style.reply_line("expired"), show_alert=True)
            return
        await _font_show(query.message.chat.id, query.message.message_id, token, body, int(page))
        await query.answer()
    except (ValueError, IndexError):
        await query.answer()


@boot_config.dp.callback_query(F.data.startswith("fontclose:"))
async def font_styler_close(query: CallbackQuery):
    token = query.data.split(":", 1)[1]
    body = _FONT_BODY.pop(token, None)
    _FONT_SESSIONS.pop(token, None)
    if body and query.message is not None:
        try:
            await _font_show(query.message.chat.id, query.message.message_id, token, body, None, keep_buttons=False)
        except Exception:
            logging.warning("Could not close font card", exc_info=True)
    await query.answer("Font menu closed.")
