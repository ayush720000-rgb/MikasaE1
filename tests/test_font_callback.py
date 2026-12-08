"""Regression: the font picker callback must not shadow the `style` module (was an UnboundLocalError)."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from bot.mikasa_parts import stickers_join_inline as sji
from bot.mikasa_parts import replies, style


def _query(data, with_message=True):
    message = SimpleNamespace(chat=SimpleNamespace(id=-100), message_id=7) if with_message else None
    return SimpleNamespace(data=data, message=message, answer=mock.AsyncMock())


class FontCallbackTests(unittest.TestCase):
    def test_expired_preview_gets_the_human_line_not_a_crash(self):
        query = _query("font:missing-token:0:0")
        asyncio.run(sji.apply_font_choice(query))
        query.answer.assert_awaited_once()
        self.assertIn(query.answer.await_args.args[0], replies.POOLS["expired"])

    def test_chosen_style_is_applied_and_answered(self):
        token = "tok-1"
        sji._FONT_SESSIONS[token] = "hello"
        query = _query(f"font:{token}:0:0")
        with mock.patch.object(sji, "_font_show", mock.AsyncMock()) as show:
            asyncio.run(sji.apply_font_choice(query))
        show.assert_awaited_once()
        query.answer.assert_awaited_once_with(sji._FONT_STYLES[0])
        sji._FONT_SESSIONS.pop(token, None)

    def test_no_module_level_style_is_shadowed(self):
        self.assertIs(sji.style, style)


if __name__ == "__main__":
    unittest.main()
