"""Say-tag menus and feature info cards.

Part of bot/mikasa_parts/callbacks_fun_meters/ (one of several parts)."""

from aiogram import F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import members_settings_admin
from .. import keyboards_assets_start
from bot.games import emojiguess


# ── /say guide (usage) and its emotion-tag reference ─────────
SAY_TAG_GROUPS = (
    ("laughing & amusement", "laugh laughs laughter giggles chuckle chuckles cackle snicker snort"),
    ("crying & sadness", "cry crying sob whimper sigh sighs"),
    ("breathing & physical sounds", "breath heavy&#160;breath exhales gasp pant yawn cough sneeze throat-clearing"),
    (
        "anger & aggression",
        "anger aggression annoyance agitation frustration shouting shout roar growl grr grunt grunting",
    ),
    ("excitement & happiness", "excited excitement enthusiasm cheer amusement positive adoration admiration"),
    ("fear & nervousness", "scared panicked nervousness trembling tension scream shriek whimper"),
    ("surprise & curiosity", "amazed awe curious interest confusion"),
    ("attitude & personality", "sarcastic mischievously serious bored tired reluctantly determination hope robotic"),
    ("voice & delivery", "whispers whispering shouting fast very&#160;fast extremely&#160;fast slow very&#160;slow"),
    ("pauses & timing", "short&#160;pause medium&#160;pause long&#160;pause"),
    ("other vocal reactions", "argh groan moan hiss pff phew tsk"),
    (
        "emotional tone",
        "positive negative neutral amusement anger confusion adoration awe enthusiasm determination nervousness frustration excitement hope",
    ),
)

SAY_TAG_PAGE_SIZE = 4  # tag groups per page; keeps each page under the 1024-char photo caption limit


def _say_tag_pages() -> list[list[tuple[str, str]]]:
    groups = list(SAY_TAG_GROUPS)
    return [groups[i : i + SAY_TAG_PAGE_SIZE] for i in range(0, len(groups), SAY_TAG_PAGE_SIZE)]


def _say_tags_html(page: int) -> str:
    lines = []
    for title, tags in _say_tag_pages()[page]:
        items = " ".join(f"<code>[{t.replace('&#160;', ' ')}]</code>" for t in tags.split())
        lines.append(f"━ <b>{members_settings_admin.admin_rights._sc_html(title.upper())}</b>\n{items}")
    return "\n\n".join(lines)


def _say_info_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎭 Emotion Tags", callback_data="fun_say_tags:0", style="success")],
            [InlineKeyboardButton(text="⬅️ Back to Fun", callback_data="cat_ent_fun", style="primary")],
        ]
    )


def _say_tags_keyboard(page: int) -> InlineKeyboardMarkup:
    pages = len(_say_tag_pages())
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀ PREV", callback_data=f"fun_say_tags:{page - 1}", style="primary"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="NEXT ▶", callback_data=f"fun_say_tags:{page + 1}", style="primary"))
    rows = [nav] if nav else []
    rows.append([InlineKeyboardButton(text="⬅️ Back to /say", callback_data="fun_say_info", style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@boot_config.dp.callback_query(F.data == "fun_say_info")
async def cb_fun_say_info(call: CallbackQuery):
    text = (
        f"🎙 <b>{members_settings_admin.admin_rights._sc_html('Say Command')}</b>\n\n"
        "<blockquote expandable>"
        f"📌 <b>{members_settings_admin.admin_rights._sc_html('Usage')}</b>\n"
        "• <code>/say hello, how are you?</code> — English voice\n"
        "• <code>/say hi नमस्ते, कैसे हो?</code> — Hindi voice\n"
        "• <code>/say en hello</code> — force English\n"
        "• <code>/say [laugh] wait, really?</code> — add an emotion tag\n\n"
        f"📝 <b>{members_settings_admin.admin_rights._sc_html('Rules')}</b>\n"
        "• Max <b>1,000</b> characters per message\n"
        "• Mikasa replies with a voice note\n"
        "• Tags like <code>[sigh]</code> and <code>[long pause]</code> shape how it's spoken"
        "</blockquote>\n\n"
        f"<i>{members_settings_admin.admin_rights._sc_html('Tap Emotion Tags to see every tag you can use.')}</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, _say_info_keyboard())
    await call.answer()


@boot_config.dp.callback_query(F.data.startswith("fun_say_tags:"))
async def cb_fun_say_tags(call: CallbackQuery):
    try:
        page = int(call.data.split(":", 1)[1])
    except ValueError:
        page = 0
    page = max(0, min(page, len(_say_tag_pages()) - 1))
    text = (
        f"🎭 <b>{members_settings_admin.admin_rights._sc_html('Say Emotion Tags')}</b> <i>({page + 1}/{len(_say_tag_pages())})</i>\n\n"
        "<blockquote expandable>" + _say_tags_html(page) + "</blockquote>\n\n"
        f"<i>{members_settings_admin.admin_rights._sc_html('Put a tag in square brackets inside your /say text.')}</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, _say_tags_keyboard(page))
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_bits_info")
async def cb_fun_bits_info(call: CallbackQuery):
    text = (
        "🎰 <b>Gamble</b>\n\n"
        "<blockquote>"
        "Start with <code>100 $Bits</code>. The six Telegram dart results split "
        "evenly: 1–3 (including both outer rings) lose; 4–6 hit and pay back 2× "
        "your bet. Throws have a 5-second cooldown.\n\n"
        "<code>/dart 10</code> — throw a dart\n"
        "<code>/dice 10 e</code> — bet 10 on even (<code>e</code>) or odd (<code>o</code>); rolls immediately and a right call doubles your bet\n"
        "<code>/bal</code> — check your wallet · <code>/stats</code> — profile\n"
        "<code>/shop</code> and <code>/buy rose</code> — collect items\n"
        "Reply to someone with <code>/give 10</code> or <code>/gift rose</code>.\n"
        "Use <code>/economy</code> for all commands and rules."
        "</blockquote>\n\n"
        "<i>Virtual points only — have fun~ 🌸</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        text,
        boot_config.navigation_back_keyboard(call, "games_guide"),
    )
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_chain_info")
async def cb_fun_chain_info(call: CallbackQuery):
    text = (
        "🧠 <b>WordChain</b>\n\n"
        "<blockquote>"
        "<code>/chain 500</code> opens an Easy lobby with a 500 $Bits entry fee. "
        "Use <code>/start normal 500</code> for Normal or "
        "<code>/chainhard 500</code> for Hard. "
        "Players join and pay the entry fee with <code>/join</code>. "
        "Use <code>/forcestart</code> to start early with 2 players; the "
        "lobby lasts 60 seconds and announces 30- and 15-second countdowns.\n\n"
        "On your turn, send one English word as an ordinary text message. "
        "You have 40 seconds (time shrinks every 5 rounds, minimum 15s). Invalid or repeated words do not advance the turn. "
        "Every 3 consecutive valid answers raises the required word length.\n\n"
        "Use <code>/extend</code> to add lobby time. Any player "
        "can use <code>/stop</code> to end WordChain. "
        "<code>/flee</code> forfeits your entry fee in both lobby and active game; "
        "there are no refunds for fleeing. The winner takes the whole pot."
        "</blockquote>"
    )
    await keyboards_assets_start.keyboards.edit_msg(
        call, text, boot_config.navigation_back_keyboard(call, "games_guide")
    )
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_puzzle_info")
async def cb_fun_puzzle_info(call: CallbackQuery):
    text = (
        "🧩 <b>AI Puzzle</b>\n\n"
        "<blockquote>"
        "Use <code>/puzzle</code> for a fresh AI-generated riddle. "
        "The answer appears, hidden by Telegram spoiler formatting, in the same message. "
        "Mikasa does not collect guesses or award Bits."
        "</blockquote>"
    )
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        text,
        InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="⬅️ Back to Entertainment",
                        callback_data="cat_entertainment",
                        style="primary",
                    )
                ]
            ]
        ),
    )
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_emoji_info")
async def cb_fun_emoji_info(call: CallbackQuery):
    text = (
        "🎭 <b>Emoji Guesser</b>\n\n"
        "<blockquote>"
        "Guess the word or title represented by the emojis before the timer runs out.\n\n"
        "🌱 Easy: 2 points · 🌟 Medium: 3 points · 🔥 Hard: 4 points\n"
        "Choose 5, 10, 15, 20, or 25 rounds. Each round lasts 60 seconds.\n"
        f"💡 Hints cost {emojiguess.emoji_config.HINT_COST} $Bits.\n\n"
        "The game starter or a group admin can use <code>/skip</code> or <code>/end</code>.\n\n"
        "Start from the button or use <code>/emojiguess</code>."
        "</blockquote>"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎭 Start Game",
                    callback_data="emoji_guess_start",
                    style="success",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Back",
                    callback_data=boot_config.navigation_back_callback(call, "games_guide"),
                    style="primary",
                )
            ],
        ]
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboard)
    await call.answer()
