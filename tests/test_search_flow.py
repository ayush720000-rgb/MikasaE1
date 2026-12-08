"""Search mode flow: Wikipedia lookup, photo + answer sending fallbacks, follow-up detection."""

import asyncio
import unittest
from unittest import mock

from tests import support

support.install()

from bot.mikasa_parts import boot_config  # noqa: E402
from bot.mikasa_parts import couple_search_moderation as csm  # noqa: E402
from bot.mikasa_parts.games_menu_hush import games_menu  # noqa: E402


class _FakeResponse:
    def __init__(self, status=200, payload=None, body=b"", headers=None):
        self.status = status
        self._payload = payload
        self._body = body
        self.headers = headers or {}

    async def json(self):
        return self._payload

    async def read(self):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeSession:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def get(self, *args, **kwargs):
        return self._response


def _session_returning(response):
    return mock.patch.object(csm.aiohttp, "ClientSession", lambda *a, **k: _FakeSession(response))


class WikipediaLookupTests(unittest.TestCase):
    def test_first_page_with_a_picture_wins(self):
        payload = {"query": {"pages": [
            {"index": 2, "title": "B", "thumbnail": {"source": "https://x/b.jpg"}, "extract": "B intro"},
            {"index": 1, "title": "A", "original": {"source": "https://x/a.png"}, "extract": "A intro"},
        ]}}
        with _session_returning(_FakeResponse(200, payload)):
            result = asyncio.run(csm._wikipedia_image("topic"))
        self.assertEqual(result, (["https://x/a.png"], "A intro"))

    def test_no_picture_returns_the_intro_only(self):
        payload = {"query": {"pages": [{"index": 1, "title": "A", "extract": "Only text"}]}}
        with _session_returning(_FakeResponse(200, payload)):
            self.assertEqual(asyncio.run(csm._wikipedia_image("topic")), ([], "Only text"))

    def test_http_error_returns_none(self):
        with _session_returning(_FakeResponse(500)):
            self.assertIsNone(asyncio.run(csm._wikipedia_image("topic")))


class DownloadTests(unittest.TestCase):
    def test_oversized_file_is_refused_before_reading(self):
        response = _FakeResponse(200, body=b"x", headers={"Content-Length": "9000000"})
        with _session_returning(response):
            self.assertIsNone(asyncio.run(csm._download_image("https://x/big.jpg")))

    def test_bad_image_bytes_are_not_sent_raw(self):
        response = _FakeResponse(200, body=b"not an image", headers={})
        with _session_returning(response):
            self.assertIsNone(asyncio.run(csm._download_image("https://x/broken.jpg")))


class SendFallbackTests(unittest.TestCase):
    def _message(self):
        message = mock.Mock()
        message.chat.id = -100
        message.message_id = 7
        return message

    def test_no_photo_sends_the_answer_alone(self):
        native = mock.AsyncMock(return_value="sent")
        with mock.patch.object(boot_config, "_send_native_rich", native):
            out = asyncio.run(csm._send_search_rich(self._message(), "<b>x</b>", None))
        self.assertEqual(out, "sent")
        native.assert_awaited_once()

    def test_photo_failure_falls_back_to_the_answer_alone(self):
        native = mock.AsyncMock(return_value="sent")
        with mock.patch.object(csm, "_download_image", mock.AsyncMock(return_value=b"jpegbytes")), \
             mock.patch.object(games_menu, "_telegram_api_multipart", mock.AsyncMock(side_effect=RuntimeError("400"))), \
             mock.patch.object(boot_config, "_send_native_rich", native):
            out = asyncio.run(csm._send_search_rich(self._message(), "<b>x</b>", ["https://x/a.jpg"]))
        self.assertEqual(out, "sent")
        native.assert_awaited_once()

    def test_photo_is_sent_as_one_rich_message_with_the_answer(self):
        multipart = mock.AsyncMock(return_value={"message_id": 9, "chat": {"id": -100, "type": "supergroup"}, "date": 1})
        with mock.patch.object(csm, "_download_image", mock.AsyncMock(return_value=b"jpegbytes")), \
             mock.patch.object(games_menu, "_telegram_api_multipart", multipart):
            asyncio.run(csm._send_search_rich(self._message(), "<blockquote>answer</blockquote>", ["https://x/a.jpg"]))
        method, payload, files = multipart.await_args.args
        self.assertEqual(method, "sendRichMessage")
        self.assertIn("answer", payload["rich_message"]["html"])
        self.assertIn('tg://photo?id=searchimg', payload["rich_message"]["html"])
        self.assertEqual(list(files), ["searchimg"])


class _FakeMessage:
    def __init__(self, text, reply_id):
        self.chat = mock.Mock(id=-100)
        self.text = text
        self.reply_to_message = mock.Mock(message_id=reply_id)


class FollowUpDetectionTests(unittest.TestCase):
    def test_only_plain_replies_to_search_answers_count(self):
        csm._remember_search(-100, 55, "q", "a")
        with mock.patch.object(csm, "Message", _FakeMessage):
            self.assertTrue(csm._is_search_followup(_FakeMessage("and what about its size?", 55)))
            self.assertFalse(csm._is_search_followup(_FakeMessage("/ban", 55)))
            self.assertFalse(csm._is_search_followup(_FakeMessage("plain chat", 56)))

    def test_non_messages_are_ignored(self):
        self.assertFalse(csm._is_search_followup("not a message"))


if __name__ == "__main__":
    unittest.main()
