"""Premium (custom) emoji on outgoing messages, checked against the REAL aiogram library.

The other tests stub aiogram. These run in a fresh Python process so the genuine package is used:
entity offsets, HTML tags, the Emoji Guess exclusion, and the retry when Telegram rejects an entity.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SNIPPET = r'''
import asyncio
import os
import sys
import textwrap
from types import SimpleNamespace

sys.path.insert(0, os.environ["REPO_ROOT"])

from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMediaGroup, SendMessage
from aiogram.types import InputMediaPhoto, MessageEntity

from bot.mikasa_parts import premium_emoji as pe

BOT = SimpleNamespace(default=None)


def check_data():
    assert len(pe._PREMIUM_IDS) >= 780, len(pe._PREMIUM_IDS)
    assert pe._PREMIUM_IDS["👮\u200d♀"] == "5422464797532759490"  # escaped \\u200d in the CSV is decoded
    assert pe._PREMIUM_IDS["🥇"] == "5440539497383087970"


def check_matching():
    text = "Hi 🥇 🇮🇳 🥇🥇 ❤️\u200d🔥 1\ufe0f\u20e3 plain 1 done"
    found = [(text[s:e], p) for s, e, p in pe._find(text)]
    assert ("🇮🇳", pe._PREMIUM_IDS["🇮🇳"]) in found, found
    assert found.count(("🥇", pe._PREMIUM_IDS["🥇"])) == 3, found
    assert ("1\ufe0f\u20e3", pe._PREMIUM_IDS["1\u20e3"]) in found, found
    # a plain digit is not an emoji
    assert all(s != text.index("plain 1") + 6 for s, _, _ in pe._find(text)), found


def check_plain_text_entities():
    msg = SendMessage(chat_id=1, text="🔥 wins 🥈 <b>x</b>")
    out = pe._transform(msg)
    assert out.text == msg.text  # text itself unchanged
    customs = [(e.offset, e.length, e.custom_emoji_id) for e in out.entities]
    assert customs == [(0, 2, pe._PREMIUM_IDS["🔥"]), (8, 2, pe._PREMIUM_IDS["🥈"])], customs


def check_utf16_offsets_keep_existing_entities():
    # 🎉 is outside the BMP (two UTF-16 units), so the emoji after it starts at offset 2
    msg = SendMessage(chat_id=1, text="🎉🥇 bold", entities=[MessageEntity(type="bold", offset=4, length=5)])
    out = pe._transform(msg)
    bold = [e for e in out.entities if e.type == "bold"]
    assert [(e.offset, e.length) for e in bold] == [(4, 5)], bold
    customs = sorted((e.offset, e.length) for e in out.entities if e.type == "custom_emoji")
    assert customs == [(0, 2), (2, 2)], customs


def check_existing_custom_emoji_is_not_doubled():
    msg = SendMessage(
        chat_id=1,
        text="⭐ hi 🥈",
        entities=[MessageEntity(type="custom_emoji", offset=0, length=1, custom_emoji_id="999")],
    )
    out = pe._transform(msg)
    customs = sorted((e.offset, e.custom_emoji_id) for e in out.entities if e.type == "custom_emoji")
    assert customs == [(0, "999"), (5, pe._PREMIUM_IDS["🥈"])], customs


def check_html_mode():
    msg = SendMessage(
        chat_id=1,
        text='<b>Hello 🥇</b> <a href="x">🥈 link</a> <code>🥉</code> &amp; 🅰',
        parse_mode=ParseMode.HTML,
    )
    out = pe._transform(msg).text
    assert '<b>Hello <tg-emoji emoji-id="%s">🥇</tg-emoji></b>' % pe._PREMIUM_IDS["🥇"] in out, out
    assert '<a href="x">🥈 link</a>' in out, out  # links left alone
    assert "<code>🥉</code>" in out, out  # code left alone
    assert '<tg-emoji emoji-id="%s">🅰</tg-emoji>' % pe._PREMIUM_IDS["🅰"] in out, out


def check_bot_default_parse_mode_is_used():
    msg = SendMessage(chat_id=1, text="x 🥇")  # parse_mode left unset: the bot's default applies
    out = pe._transform(msg, bot_default="HTML")
    assert out.text == 'x <tg-emoji emoji-id="%s">🥇</tg-emoji>' % pe._PREMIUM_IDS["🥇"], out.text


def check_markdown_is_left_alone():
    assert pe._transform(SendMessage(chat_id=1, text="*x* 🥇", parse_mode="MarkdownV2")) is None


def check_media_group_captions():
    group = SendMediaGroup(
        chat_id=1,
        media=[InputMediaPhoto(media="a", caption="🥇 cap"), InputMediaPhoto(media="b", caption="plain")],
    )
    out = pe._transform(group)
    first, second = out.media
    assert [e.type for e in first.caption_entities] == ["custom_emoji"], first.caption_entities
    assert not second.caption_entities


def check_nothing_to_replace_returns_none():
    assert pe._transform(SendMessage(chat_id=1, text="no emoji here")) is None


def run_middleware(method, caller_globals=None, make_request=None):
    calls = []

    async def default_request(bot, sent):
        calls.append(sent)
        return "sent"

    request = make_request or default_request
    mw = pe.PremiumEmojiMiddleware()
    if caller_globals is None:
        result = asyncio.run(mw(request, BOT, method))
    else:
        ns = dict(caller_globals)
        ns.update({"mw": mw, "request": request, "BOT": BOT, "method": method})
        exec(
            textwrap.dedent(
                """
                async def send():
                    return await mw(request, BOT, method)
                """
            ),
            ns,
        )
        result = asyncio.run(ns["send"]())
    return result, calls


def check_emoji_guess_is_never_changed():
    game_globals = {"__name__": "bot.games.emojiguess.emoji_menus"}
    _, calls = run_middleware(SendMessage(chat_id=1, text="🥇 guess this"), caller_globals=game_globals)
    assert calls[0].text == "🥇 guess this" and not calls[0].entities, calls[0]


def check_other_features_are_changed():
    _, calls = run_middleware(SendMessage(chat_id=1, text="🥇 hi"), caller_globals={"__name__": "bot.games.bombgame"})
    assert calls[0].entities and calls[0].entities[0].type == "custom_emoji", calls[0]


def check_rejected_entity_is_resent_as_written():
    calls = []

    async def rejecting(bot, sent):
        calls.append(sent)
        if len(calls) == 1:
            raise TelegramBadRequest(method=sent, message="Bad Request: can't parse entities: custom emoji")
        return "sent"

    pe._paused_until = 0.0
    result, _ = run_middleware(SendMessage(chat_id=1, text="🥇 hi"), make_request=rejecting)
    assert result == "sent"
    assert calls[0].entities and calls[1].entities is None, calls
    assert calls[1].text == "🥇 hi"
    assert pe._paused_until > 0  # premium emoji pause for a while
    pe._paused_until = 0.0


def check_other_errors_are_raised():
    async def failing(bot, sent):
        raise TelegramBadRequest(method=sent, message="Bad Request: chat not found")

    pe._paused_until = 0.0
    try:
        run_middleware(SendMessage(chat_id=1, text="🥇 hi"), make_request=failing)
    except TelegramBadRequest:
        return
    raise AssertionError("expected the error to be raised")



def check_rich_html_including_button_labels():
    rich = {"html": '<p>Hi 🥇</p><tg-button-row><tg-button type="callback_data" data="font:x:1">Pick 🥈</tg-button></tg-button-row>'}
    out = pe._rich_update(rich, [100])
    assert out is not None
    html_out = out["html"]
    assert '<tg-emoji emoji-id="%s">🥇</tg-emoji>' % pe._PREMIUM_IDS["🥇"] in html_out, html_out
    assert '<tg-emoji emoji-id="%s">🥈</tg-emoji>' % pe._PREMIUM_IDS["🥈"] in html_out, html_out
    assert 'data="font:x:1"' in html_out, html_out


def check_rich_markdown_uses_emoji_syntax_and_skips_code_and_links():
    md = "Score 🥇 `🥈 code` [🥉 link](https://t.me/x) https://t.me/🥇 end"
    out = pe._rich_update({"markdown": md}, [100])["markdown"]
    assert "![🥇](tg://emoji?id=%s)" % pe._PREMIUM_IDS["🥇"] in out, out
    assert "`🥈 code`" in out and "[🥉 link](https://t.me/x)" in out, out
    assert out.count("tg://emoji?id=") == 1, out


def check_inline_button_moves_emoji_into_icon():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

    markup = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🥇 Shop", callback_data="shop"), InlineKeyboardButton(text="Plain", callback_data="p")]]
    )
    out = pe._markup_obj(markup, [100])
    first = out.inline_keyboard[0][0]
    assert first.text == "Shop" and first.icon_custom_emoji_id == pe._PREMIUM_IDS["🥇"], first
    assert first.callback_data == "shop"
    assert out.inline_keyboard[0][1].icon_custom_emoji_id is None

    reply = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="🥇 Shop")]])
    assert pe._markup_obj(reply, [100]) is None  # reply buttons send their text back: never changed


def check_emoji_only_button_keeps_its_text():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🥇", callback_data="x")]])
    first = pe._markup_obj(markup, [100]).inline_keyboard[0][0]
    assert first.text == "🥇" and first.icon_custom_emoji_id == pe._PREMIUM_IDS["🥇"], first


def check_raw_payload_rich_buttons_and_guest_result():
    payload = {
        "rich_message": {"html": "<p>x 🥇</p>"},
        "reply_markup": {"inline_keyboard": [[{"text": "🥈 Go", "callback_data": "go"}]]},
    }
    out = pe.transform_payload(payload)
    assert out is not None
    assert "tg-emoji" in out["rich_message"]["html"], out
    button = out["reply_markup"]["inline_keyboard"][0][0]
    assert button == {"text": "Go", "callback_data": "go", "icon_custom_emoji_id": pe._PREMIUM_IDS["🥈"]}, button

    guest = {"result": {"type": "article", "input_message_content": {"rich_message": {"html": "<p>🥉</p>"}}}}
    out = pe.transform_payload(guest)
    assert "tg-emoji" in out["result"]["input_message_content"]["rich_message"]["html"], out

    assert pe.transform_payload({"chat_id": 1, "text": "no emoji"}) is None


def check_raw_send_resends_as_written_only_on_400():
    calls = []

    async def post(method, payload):
        calls.append(payload)
        if len(calls) == 1:
            raise RuntimeError("Telegram sendRichMessage failed (400): can't parse rich message")
        return {"ok": True}

    pe._paused_until = 0.0
    result = asyncio.run(pe.send_raw(post, "sendRichMessage", {"rich_message": {"html": "<p>🥇</p>"}}))
    assert result == {"ok": True}
    assert "tg-emoji" in calls[0]["rich_message"]["html"] and calls[1]["rich_message"]["html"] == "<p>🥇</p>"
    pe._paused_until = 0.0

    calls.clear()

    async def flood(method, payload):
        calls.append(payload)
        raise RuntimeError("Telegram sendRichMessage failed (429): Too Many Requests")

    try:
        asyncio.run(pe.send_raw(flood, "sendRichMessage", {"rich_message": {"html": "<p>🥇</p>"}}))
    except RuntimeError:
        pass
    assert len(calls) == 1, calls  # other errors are not retried


def check_install_registers_the_middleware():
    registered = []

    class Manager:
        def register(self, middleware):
            registered.append(middleware)

    fake_bot = SimpleNamespace(session=SimpleNamespace(middleware=Manager()))
    pe.install(fake_bot)
    assert len(registered) == 1 and isinstance(registered[0], pe.PremiumEmojiMiddleware)


CHECKS = [
    check_data,
    check_matching,
    check_plain_text_entities,
    check_utf16_offsets_keep_existing_entities,
    check_existing_custom_emoji_is_not_doubled,
    check_html_mode,
    check_bot_default_parse_mode_is_used,
    check_markdown_is_left_alone,
    check_media_group_captions,
    check_nothing_to_replace_returns_none,
    check_emoji_guess_is_never_changed,
    check_other_features_are_changed,
    check_rejected_entity_is_resent_as_written,
    check_other_errors_are_raised,
    check_rich_html_including_button_labels,
    check_rich_markdown_uses_emoji_syntax_and_skips_code_and_links,
    check_inline_button_moves_emoji_into_icon,
    check_emoji_only_button_keeps_its_text,
    check_raw_payload_rich_buttons_and_guest_result,
    check_raw_send_resends_as_written_only_on_400,
    check_install_registers_the_middleware,
]

for check in CHECKS:
    check()
print("OK", len(CHECKS))
'''


class PremiumEmojiRealAiogramTests(unittest.TestCase):
    def test_premium_emoji_behaviour_with_real_aiogram(self):
        env = dict(os.environ, REPO_ROOT=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        env.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-NOT-REAL-AAAAAAAAAAAAAAAAAA")
        env.setdefault("DATA_DIR", "/tmp/mikasa-premium-emoji-test")
        env["MONGODB_URI"] = ""
        result = subprocess.run(
            [sys.executable, "-c", SNIPPET],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
