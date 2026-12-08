"""Behaviour tests for the JSON data layer (bot/mikasa_parts/store.py), file backend.

These run without a database, Telegram token or network. They use fresh _Store()
instances, so they never touch the shared module-level store used by the bot.
"""

import asyncio
import json
import os
import tempfile
import unittest

from bot.mikasa_parts import store


class FileBackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def _new_store(self):
        s = store._Store()
        asyncio.run(s.init("", self.data_dir))  # empty URL -> file backend
        return s

    def test_backend_is_files_when_no_database_url(self):
        s = self._new_store()
        self.assertEqual(s.backend, store.BACKEND_FILES)

    def test_default_returned_for_unset_namespace(self):
        s = self._new_store()
        self.assertIsNone(s.get("bot_groups"))
        self.assertEqual(s.get("bot_groups", {}), {})

    def test_set_then_get_round_trips(self):
        s = self._new_store()
        s.set("bot_groups", {"-100123": "Cats"})
        self.assertEqual(s.get("bot_groups"), {"-100123": "Cats"})

    def test_value_survives_a_restart(self):
        self._new_store().set("mod_perms", {"42": ["ban"]})
        restarted = self._new_store()
        self.assertEqual(restarted.get("mod_perms"), {"42": ["ban"]})

    def test_get_returns_a_fresh_copy(self):
        s = self._new_store()
        s.set("dm_users", {"1": "a"})
        s.get("dm_users")["2"] = "b"  # mutate the returned object
        self.assertEqual(s.get("dm_users"), {"1": "a"})

    def test_unknown_namespace_is_rejected(self):
        s = self._new_store()
        with self.assertRaises(KeyError):
            s.get("not_a_real_dataset")
        with self.assertRaises(KeyError):
            s.set("not_a_real_dataset", 1)

    def test_text_namespace_is_written_as_plain_text(self):
        s = self._new_store()
        s.set("mtproto_session", "abc123SESSION")
        path = os.path.join(self.data_dir, store.NAMESPACES["mtproto_session"])
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "abc123SESSION")
        self.assertEqual(self._new_store().get("mtproto_session"), "abc123SESSION")

    def test_json_namespace_is_written_as_json(self):
        s = self._new_store()
        s.set("game_history", {"x": [1, 2]})
        path = os.path.join(self.data_dir, store.NAMESPACES["game_history"])
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"x": [1, 2]})

    def test_no_temp_files_are_left_behind(self):
        s = self._new_store()
        for i in range(5):
            s.set("bot_groups", {str(i): i})
        leftovers = [f for f in os.listdir(self.data_dir) if f.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file_is_skipped_not_fatal(self):
        path = os.path.join(self.data_dir, store.NAMESPACES["bot_groups"])
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        s = self._new_store()  # must not raise
        self.assertIsNone(s.get("bot_groups"))

    def test_wipe_removes_files_and_memory(self):
        s = self._new_store()
        s.set("claimed_groups", {"1": "x"})
        asyncio.run(s.wipe())
        self.assertIsNone(s.get("claimed_groups"))
        self.assertFalse(os.path.exists(os.path.join(self.data_dir, store.NAMESPACES["claimed_groups"])))

    def test_every_namespace_has_a_unique_file(self):
        files = list(store.NAMESPACES.values())
        self.assertEqual(len(files), len(set(files)))


if __name__ == "__main__":
    unittest.main()
