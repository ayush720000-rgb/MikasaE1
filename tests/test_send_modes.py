"""Delivery routing for send modes: anonymous copies, visible forwards, and the '~ name' fallback.

The entity maths is checked against the real aiogram in test_send_modes_real.py.
"""

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from tests import support

support.install()

from bot.mikasa_parts import boot_config, spaces_registry  # noqa: E402
from bot.mikasa_parts.broadcast_massmod import broadcast_send, send_mode, shared_state  # noqa: E402

OWNER = SimpleNamespace(id=555, full_name="Dazai Osamu")


class TelegramBadRequest(Exception):
    """Stand-in for aiogram's error; the stubbed aiogram in this suite isn't an exception class."""


def _fake_with_sender(text, entities, user, limit=4096):
    """Stand-in for the entity builder: the same text, with a marker entity."""
    separator = "\n" if text else ""
    joined = text + separator + "~ " + user.full_name
    if len(joined) > limit:
        return None
    return joined, list(entities or []) + [SimpleNamespace(type="text_mention", user=user)]


class FakeBot:
    def __init__(self, forward_error=None):
        self.calls = []
        self.forward_error = forward_error

    async def forward_message(self, chat_id, from_chat_id, message_id, **kw):
        self.calls.append(("forward", chat_id, from_chat_id, message_id))
        if self.forward_error:
            raise self.forward_error
        return SimpleNamespace(message_id=900, forward_origin=None)

    async def copy_message(self, chat_id, from_chat_id, message_id, **kw):
        self.calls.append(("copy", chat_id, message_id, kw))
        return SimpleNamespace(message_id=901, forward_origin=None)

    async def send_message(self, chat_id, text, **kw):
        self.calls.append(("send", chat_id, text, kw))
        return SimpleNamespace(message_id=902, forward_origin=None)

    async def delete_message(self, chat_id, message_id):
        self.calls.append(("delete", chat_id, message_id))
        return True


class DeliveryRoutingTests(unittest.TestCase):
    def setUp(self):
        self._saved_mode = send_mode._mode
        self._patches = [
            mock.patch.object(send_mode, "with_sender", _fake_with_sender),
            mock.patch.object(broadcast_send, "TelegramBadRequest", TelegramBadRequest),
        ]
        for patch in self._patches:
            patch.start()
        send_mode._mode = "visible"

    def tearDown(self):
        send_mode._mode = self._saved_mode
        for patch in self._patches:
            patch.stop()

    def _payload(self, **kw):
        base = {
            "kind": "copy",
            "from_chat": OWNER.id,
            "message_id": 7,
            "source_user": OWNER.id,
            "reply_markup": None,
            "captionable": True,
            "restyled": False,
            "preview": "x",
            "media": True,
        }
        base.update(kw)
        return send_mode.stamp(base, SimpleNamespace(from_user=OWNER))

    def _send(self, fake, payload):
        with mock.patch.object(boot_config, "bot", fake):
            return asyncio.run(broadcast_send._send_payload(42, payload))

    def test_anonymous_mode_copies_with_no_name_and_no_forward(self):
        send_mode._mode = "anonymous"
        fake = FakeBot()
        self._send(fake, self._payload())
        self.assertEqual([c[0] for c in fake.calls], ["copy"])
        self.assertNotIn("caption", fake.calls[0][3])

    def test_visible_mode_forwards_the_owners_own_message(self):
        fake = FakeBot()
        self._send(fake, self._payload())
        self.assertEqual(fake.calls, [("forward", 42, OWNER.id, 7)])

    def test_forward_refused_falls_back_to_copy_with_the_name_in_caption(self):
        fake = FakeBot(forward_error=TelegramBadRequest("can't be forwarded"))
        self._send(fake, self._payload(caption="Look", caption_entities=[]))
        kind, _, _, kw = fake.calls[-1]
        self.assertEqual(kind, "copy")
        self.assertEqual(kw["caption"], "Look\n~ Dazai Osamu")

    def test_sticker_has_no_caption_so_the_name_is_sent_on_its_own(self):
        fake = FakeBot(forward_error=TelegramBadRequest("can't be forwarded"))
        self._send(fake, self._payload(captionable=False))
        self.assertEqual([c[0] for c in fake.calls], ["forward", "copy", "send"])
        self.assertEqual(fake.calls[-1][2], "~ Dazai Osamu")

    def test_typed_text_has_no_source_so_it_gets_the_name_line(self):
        fake = FakeBot()
        payload = self._payload(kind="text", text="Hello", entities=[], from_chat=None, message_id=None)
        self._send(fake, payload)
        kind, _, text, _ = fake.calls[-1]
        self.assertEqual((kind, text), ("send", "Hello\n~ Dazai Osamu"))

    def test_link_buttons_stop_forwarding_so_buttons_survive(self):
        fake = FakeBot()
        markup = object()
        self._send(fake, self._payload(reply_markup=markup))
        self.assertEqual(fake.calls[0][0], "copy")
        self.assertIs(fake.calls[0][3]["reply_markup"], markup)

    def test_hidden_forward_is_removed_and_resent_with_the_name(self):
        fake = FakeBot()
        hidden = SimpleNamespace(message_id=900, forward_origin=SimpleNamespace(type="hidden_user"))

        async def forward(chat_id, from_chat_id, message_id, **kw):
            fake.calls.append(("forward", chat_id, from_chat_id, message_id))
            return hidden

        fake.forward_message = forward
        self._send(fake, self._payload())
        self.assertEqual([c[0] for c in fake.calls], ["forward", "delete", "copy"])
        self.assertEqual(fake.calls[-1][3]["caption"], "~ Dazai Osamu")

    def test_restyled_text_is_not_forwarded_because_a_forward_keeps_the_old_text(self):
        fake = FakeBot()
        self._send(fake, self._payload(restyled=True))
        self.assertEqual(fake.calls[0][0], "copy")


class PanelSendPremiumEmojiTests(unittest.TestCase):
    """/send must turn [premium_emoji_id] into a premium emoji, as the broadcast commands do."""

    EMOJI_ID = "6262292106908278372"

    def _run_send(self, text):
        from bot.mikasa_parts import panel_commands

        sent = {}

        class FakeSendBot:
            async def send_message(self, chat_id, body, **kw):
                sent["body"] = body
                sent["entities"] = kw.get("entities") or []
                return SimpleNamespace(message_id=1)

        proxy = SimpleNamespace(
            text=text,
            entities=[],
            chat=SimpleNamespace(id=-1001, title="Group"),
            reply=mock.AsyncMock(),
        )

        class RecordingEntity(SimpleNamespace):
            """The stubbed MessageEntity drops its fields, so record them here to inspect them."""

        with mock.patch.object(boot_config, "bot", FakeSendBot()), mock.patch.object(
            send_mode, "MessageEntity", RecordingEntity
        ), mock.patch.object(panel_commands.chat_party_games.conversation_replies, "_remember_conversation_reply"):
            asyncio.run(panel_commands._panel_send_command(proxy))
        return sent

    def test_send_converts_emoji_id_to_a_premium_emoji(self):
        sent = self._run_send(f"/send hello 🔥 [{self.EMOJI_ID}]")
        self.assertNotIn(self.EMOJI_ID, sent["body"])
        customs = [e for e in sent["entities"] if getattr(e, "type", None) == "custom_emoji"]
        self.assertEqual([e.custom_emoji_id for e in customs], [self.EMOJI_ID])

    def test_send_without_an_emoji_id_is_unchanged(self):
        sent = self._run_send("/send plain text")
        self.assertEqual(sent["body"], "plain text")
        self.assertEqual(sent["entities"], [])


if __name__ == "__main__":
    unittest.main()


class AudienceTests(unittest.TestCase):
    def test_each_command_targets_the_right_audience(self):
        saved_dm = dict(shared_state.dm_users)
        saved_groups = dict(spaces_registry.bot_groups)
        try:
            shared_state.dm_users.clear()
            shared_state.dm_users.update({10: {"name": "a", "username": ""}, 11: {"name": "b", "username": ""}})
            spaces_registry.bot_groups.clear()
            spaces_registry.bot_groups.update({-1001: {"title": "g"}})
            self.assertEqual(shared_state._scope_targets("dm"), [10, 11])
            self.assertEqual(shared_state._scope_targets("groups"), [-1001])
            self.assertEqual(shared_state._scope_targets("all"), [10, 11, -1001])
        finally:
            shared_state.dm_users.clear()
            shared_state.dm_users.update(saved_dm)
            spaces_registry.bot_groups.clear()
            spaces_registry.bot_groups.update(saved_groups)

    def test_command_names(self):
        self.assertEqual(shared_state.SCOPE_COMMAND, {"all": "allcast", "dm": "dmcast", "groups": "gcast"})
