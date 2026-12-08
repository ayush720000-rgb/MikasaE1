"""Guest Mode chess / ludo keyword cards: keyword detection and the answerGuestQuery call."""

import asyncio
import unittest
from unittest import mock

from tests import support

support.install()

from bot.mikasa_parts import boot_config  # noqa: E402
from bot.mikasa_parts import couple_search_moderation as csm  # noqa: E402


class KeywordTests(unittest.TestCase):
    def test_chess_and_ludo_are_detected_as_whole_words(self):
        self.assertEqual(csm._guest_game_keyword("chess"), "chess")
        self.assertEqual(csm._guest_game_keyword("play LUDO please"), "ludo")
        self.assertEqual(csm._guest_game_keyword("mention chess mikasa"), "chess")

    def test_other_words_do_not_trigger_a_card(self):
        self.assertIsNone(csm._guest_game_keyword("what is checkers"))
        self.assertIsNone(csm._guest_game_keyword("chessboard"))
        self.assertIsNone(csm._guest_game_keyword(""))


class CardTests(unittest.TestCase):
    def test_card_sends_answer_guest_query_with_the_game_link(self):
        sent = []

        async def fake_api(method, payload):
            sent.append((method, payload))
            return {}

        with mock.patch.object(boot_config, "_telegram_api", fake_api):
            asyncio.run(csm._send_guest_game_card("query-1", "chess"))

        self.assertEqual(len(sent), 1)
        method, payload = sent[0]
        self.assertEqual(method, "answerGuestQuery")
        self.assertEqual(payload["guest_query_id"], "query-1")
        result = payload["result"]
        self.assertEqual(result["type"], "article")
        button = result["reply_markup"]["inline_keyboard"][0][0]
        self.assertEqual(button["url"], "https://t.me/Ig_MikasaBot/Chess")
        self.assertEqual(button["style"], "primary")  # chess is blue

    def test_ludo_button_is_red(self):
        sent = []

        async def fake_api(method, payload):
            sent.append(payload)
            return {}

        with mock.patch.object(boot_config, "_telegram_api", fake_api):
            asyncio.run(csm._send_guest_game_card("query-3", "ludo"))
        button = sent[0]["result"]["reply_markup"]["inline_keyboard"][0][0]
        self.assertEqual(button["style"], "danger")  # ludo is red

    def test_falls_back_to_plain_text_when_telegram_rejects_the_rich_card(self):
        sent = []

        async def fake_api(method, payload):
            sent.append(payload)
            if len(sent) <= 2:
                raise RuntimeError("rejected")
            return {}

        with mock.patch.object(boot_config, "_telegram_api", fake_api), mock.patch.object(csm.logging, "exception"):
            asyncio.run(csm._send_guest_game_card("query-2", "ludo"))

        self.assertEqual(len(sent), 3)
        fallback = sent[2]["result"]["input_message_content"]
        self.assertIn("https://t.me/Ig_MikasaBot/ludo", fallback["message_text"])


if __name__ == "__main__":
    unittest.main()
