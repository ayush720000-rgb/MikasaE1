"""MongoDB storage behaviour, run against tests/fake_mongo.py (no real server needed).

Covers: the shared data sets (store), member lists (member_store), and Bits (main_database).
"""

import asyncio
import tempfile
import unittest
from unittest import mock

from tests import support

support.install()

from tests import fake_mongo  # noqa: E402
from bot.mikasa_parts import store  # noqa: E402

URI = "mongodb+srv://user:pass@fake-cluster.example.net/?retryWrites=true"


class MongoStoreTests(unittest.TestCase):
    def setUp(self):
        fake_mongo.reset()
        self._patch = mock.patch("pymongo.AsyncMongoClient", fake_mongo.FakeAsyncMongoClient)
        self._patch.start()
        self._tmp = tempfile.TemporaryDirectory()
        self._old_delay = store.FLUSH_DELAY
        store.FLUSH_DELAY = 0.01

    def tearDown(self):
        store.FLUSH_DELAY = self._old_delay
        self._patch.stop()
        self._tmp.cleanup()

    def _start(self, s):
        return asyncio.run(s.init(URI, self._tmp.name, "mikasa_test"))

    def test_backend_is_mongodb_when_uri_is_reachable(self):
        s = store._Store()
        self.assertEqual(self._start(s), store.BACKEND_DATABASE)
        self.assertEqual(s.backend, store.BACKEND_DATABASE)
        self.assertIsNotNone(s.db())

    def test_set_is_flushed_to_kv_collection_and_survives_restart(self):
        async def scenario():
            s = store._Store()
            await s.init(URI, self._tmp.name, "mikasa_test")
            s.set("bot_groups", {"-100123": "Cats"})
            await s.flush_now()
            restarted = store._Store()
            await restarted.init(URI, self._tmp.name, "mikasa_test")
            return restarted.get("bot_groups")

        self.assertEqual(asyncio.run(scenario()), {"-100123": "Cats"})

    def test_stored_document_uses_namespace_as_id(self):
        async def scenario():
            s = store._Store()
            await s.init(URI, self._tmp.name, "mikasa_test")
            s.set("mod_perms", {"42": ["ban"]})
            await s.flush_now()
            return s.db()[store.KV_COLLECTION]

        coll = asyncio.run(scenario())
        doc = coll._docs["mod_perms"]
        self.assertEqual(doc["data"], '{"42": ["ban"]}')

    def test_wipe_erases_documents_and_files(self):
        async def scenario():
            s = store._Store()
            await s.init(URI, self._tmp.name, "mikasa_test")
            s.set("claimed_groups", {"1": "x"})
            await s.flush_now()
            await s.wipe()
            return s.db()[store.KV_COLLECTION]._docs

        self.assertEqual(asyncio.run(scenario()), {})

    def test_unreachable_mongo_falls_back_to_files(self):
        async def broken_connect(self, uri, db_name):
            raise ConnectionError("no server")

        with mock.patch.object(store._Store, "_connect", broken_connect):
            s = store._Store()
            self.assertEqual(self._start(s), store.BACKEND_FILES)
            self.assertIsNone(s.db())


class MongoMemberAndBitsTests(unittest.TestCase):
    """Member lists and Bits, on top of the global store (as the bot runs them)."""

    def setUp(self):
        from bot.mikasa_parts import member_store  # noqa: F401 (registers handlers)

        fake_mongo.reset()
        self._patch = mock.patch("pymongo.AsyncMongoClient", fake_mongo.FakeAsyncMongoClient)
        self._patch.start()
        self._tmp = tempfile.TemporaryDirectory()
        asyncio.run(store.init(URI, self._tmp.name, "mikasa_test"))
        self.assertEqual(store.current_backend(), store.BACKEND_DATABASE)
        asyncio.run(member_store.start())
        self.assertTrue(member_store.enabled())

    def tearDown(self):
        from bot.mikasa_parts import boot_config, member_store

        member_store.forget_ram()
        boot_config.seen_members.clear()
        store._store.backend = store.BACKEND_NONE
        store._store._db = None
        self._patch.stop()
        self._tmp.cleanup()

    def _collection(self, name):
        return store.db()[name]._docs

    def test_members_are_saved_one_document_per_user_and_reload(self):
        from bot.mikasa_parts import boot_config, member_store

        boot_config.seen_members[-100] = {1: {"name": "a"}, 2: {"name": "b"}}
        asyncio.run(member_store.save_chat(-100))
        self.assertEqual(set(self._collection(store.MEMBERS_COLLECTION)), {"-100:1", "-100:2"})

        member_store.forget_ram()
        asyncio.run(member_store.ensure(-100))
        self.assertEqual(boot_config.seen_members[-100], {1: {"name": "a"}, 2: {"name": "b"}})

    def test_replace_removes_members_no_longer_in_ram(self):
        from bot.mikasa_parts import boot_config, member_store

        boot_config.seen_members[-100] = {1: {"name": "a"}, 2: {"name": "b"}}
        asyncio.run(member_store.save_chat(-100))
        member_store.forget_ram()
        asyncio.run(member_store.ensure(-100))  # the RAM copy is now known to be complete
        boot_config.seen_members[-100] = {1: {"name": "a"}}
        asyncio.run(member_store.save_chat(-100, replace=True))
        self.assertEqual(set(self._collection(store.MEMBERS_COLLECTION)), {"-100:1"})

    def test_wipe_clears_member_documents(self):
        from bot.mikasa_parts import boot_config, member_store

        boot_config.seen_members[-5] = {9: {"name": "z"}}
        asyncio.run(member_store.save_chat(-5))
        asyncio.run(member_store.wipe())
        self.assertEqual(self._collection(store.MEMBERS_COLLECTION), {})

    def test_bits_changes_are_written_and_deletions_removed(self):
        from bot.mikasa_parts.bits_storage import bits_io
        from bot.mikasa_parts import main_database

        saved_rows = dict(bits_io._BITS_ROWS)
        try:
            bits_io._BITS_ROWS["77"] = '{"points":5}'
            bits_io._bits_dirty.add("77")
            asyncio.run(main_database._db_write_bits())
            self.assertEqual(self._collection(store.BITS_COLLECTION)["77"]["value"], '{"points":5}')

            bits_io._bits_gone.add("77")
            bits_io._BITS_ROWS.pop("77", None)
            asyncio.run(main_database._db_write_bits())
            self.assertNotIn("77", self._collection(store.BITS_COLLECTION))
        finally:
            bits_io._BITS_ROWS.clear()
            bits_io._BITS_ROWS.update(saved_rows)
            bits_io._bits_dirty.clear()
            bits_io._bits_gone.clear()


if __name__ == "__main__":
    unittest.main()
