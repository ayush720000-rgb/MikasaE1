"""Single persistence layer for Mikasa's JSON data sets.

Every data set listed in NAMESPACES is read and written through this module:

    store.get("seen_members")          -> the last saved value, or the default
    store.set("seen_members", value)   -> updates memory now, saves in the background

Backends:
  * database  (MONGODB_URI set and reachable): one document per namespace in the
              ``kv_store`` collection, ``{_id: <namespace>, data: <JSON text>}``. Writes are
              batched and flushed in one bulk write shortly after each change, and again
              on shutdown.
  * files     (no MONGODB_URI, or the database could not be reached at startup): each
              namespace is the legacy JSON file in DATA_DIR. Writes are atomic
              (temp file + fsync + replace), exactly as the bot always did.

The in-memory value is the source the features read while the bot runs, so behaviour is
the same on both backends. Values are kept as JSON text, so a value is captured at the moment
it is set (like the old save functions), and ``get`` always returns a fresh copy.

Only this module owns the MongoDB client. Bits (``mikasa_bits``) and member lists
(``mikasa_members``) use their own collections because they are queried per user or per chat;
see docs/PERSISTENCE.md. The collection names are defined here so every module agrees on them.
"""

import asyncio
import builtins
import datetime
import json
import logging
import os
import tempfile
import threading


# namespace -> legacy file name in DATA_DIR. The file is the fallback store;
# it is never deleted by this module.
NAMESPACES: dict[str, str] = {
    "bot_owner_ids": "bot_owner_ids.json",
    "puzzle_history": "puzzle_history.json",
    "word_atlas_state": "word_atlas_state.json",
    "conversation_replies": "conversation_replies.json",
    "bot_groups": "bot_groups.json",
    "claimed_groups": "claimed_groups.json",
    "mod_perms": "mod_perms.json",
    "dm_users": "dm_users.json",
    "bomb_state": "bomb_state.json",
    "game_history": "game_history.json",
    "mtproto_session": "mikasa_mtproto.session.txt",  # a plain string, not JSON on disk
}
TEXT_NAMESPACES = frozenset({"mtproto_session"})
FILE_TO_NAMESPACE = {name: ns for ns, name in NAMESPACES.items()}

# MongoDB collections used by the bot (one place, so every module agrees).
KV_COLLECTION = "kv_store"  # one document per namespace above
BITS_COLLECTION = "mikasa_bits"  # one document per Bits key (per user, plus "_..." settings)
MEMBERS_COLLECTION = "mikasa_members"  # one document per (chat, user)

FLUSH_DELAY = 1.5  # seconds: coalesce bursts of saves into one write
RETRY_DELAY = 5.0
CONNECT_TIMEOUT_MS = 10_000

BACKEND_NONE = "none"  # not initialised yet (values are kept in memory only)
BACKEND_DATABASE = "mongodb"
BACKEND_FILES = "files"


def _encode(namespace: str, value) -> str:
    """The JSON text stored for a value. Text namespaces store the string as a JSON string."""
    return json.dumps(value, ensure_ascii=False)


def _decode(text: str):
    return json.loads(text)


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def write_text_atomic(path: str, text: str) -> None:
    """Write a file so a crash never leaves it half-written (temp file, fsync, replace)."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".store-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


class _Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._values: dict[str, str] = {}  # namespace -> JSON text
        self._dirty: builtins.set[str] = builtins.set()
        self.backend = BACKEND_NONE
        self._client = None  # AsyncMongoClient when the database backend is active
        self._db = None  # the database handle (shared with the Bits and member code)
        self._data_dir: str | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._flusher: asyncio.Task | None = None

    # ── public API ───────────────────────────────────────────────────────────

    def get(self, namespace: str, default=None):
        _check(namespace)
        with self._lock:
            text = self._values.get(namespace)
        if text is None:
            return default
        return _decode(text)

    def set(self, namespace: str, value) -> None:
        _check(namespace)
        text = _encode(namespace, value)
        with self._lock:
            self._values[namespace] = text
            self._dirty.add(namespace)
        if self.backend == BACKEND_FILES:
            self._write_file(namespace, text)
        elif self.backend == BACKEND_DATABASE:
            self._kick_flusher()

    def db(self):
        """The MongoDB database handle when the database backend is active, else None."""
        return self._db

    async def init(self, mongo_uri: str, data_dir: str, db_name: str = "mikasa") -> str:
        """Choose the backend and load every namespace. Call once, at startup, before features load.

        Returns the backend name. If the database is set but cannot be reached, the error and its
        traceback are logged and the bot falls back to the JSON files.
        """
        self._data_dir = data_dir
        self._loop = asyncio.get_running_loop()
        if mongo_uri:
            try:
                await self._connect(mongo_uri, db_name)
                self.backend = BACKEND_DATABASE
                logging.info("Storage: MongoDB (%s), %d data set(s) loaded", db_name, len(self._values))
                return self.backend
            except Exception:
                logging.exception(
                    "STORAGE FALLBACK: MongoDB is unreachable at startup; using the local JSON files instead"
                )
                await self._close_client()
        self._load_files()
        self.backend = BACKEND_FILES
        if mongo_uri:
            logging.warning("Storage: local JSON files (FALLBACK, MongoDB not in use)")
        else:
            logging.info("Storage: local JSON files (MONGODB_URI not set)")
        return self.backend

    async def flush_now(self, attempts: int = 3, seconds_per_attempt: float = 10.0) -> None:
        """Write everything still pending. Used on shutdown so a redeploy does not drop changes."""
        if self.backend != BACKEND_DATABASE:
            return
        for _ in range(attempts):
            with self._lock:
                if not self._dirty:
                    return
            try:
                async with asyncio.timeout(seconds_per_attempt):
                    await self._flush_once()
            except Exception:
                logging.warning("Shutdown: could not write data sets to MongoDB", exc_info=True)

    async def wipe(self) -> None:
        """Erase every data set: memory, the kv_store documents, and the JSON files.

        Used by /cleardb. Bits and member documents are erased by the code that owns those collections.
        """
        with self._lock:
            self._values.clear()
            self._dirty.clear()
        if self.backend == BACKEND_DATABASE and self._db is not None:
            await self._db[KV_COLLECTION].delete_many({})
        await asyncio.to_thread(self._remove_namespace_files)

    def _remove_namespace_files(self) -> None:
        for namespace, filename in NAMESPACES.items():
            if self._data_dir and os.path.exists(self._path(namespace)):
                try:
                    os.remove(self._path(namespace))
                except OSError:
                    logging.warning("Could not remove %s", filename, exc_info=True)

    # ── database backend ─────────────────────────────────────────────────────

    async def _connect(self, mongo_uri: str, db_name: str) -> None:
        from pymongo import AsyncMongoClient

        for attempt in range(3):  # a cold cluster can time out on the first try
            client = AsyncMongoClient(
                mongo_uri,
                serverSelectionTimeoutMS=CONNECT_TIMEOUT_MS,
                connectTimeoutMS=CONNECT_TIMEOUT_MS,
                socketTimeoutMS=20_000,
                maxPoolSize=3,
                appname="mikasa-bot",
            )
            try:
                await client.admin.command("ping")
                break
            except Exception:
                await client.close()
                if attempt == 2:
                    raise
                logging.warning("MongoDB not ready (attempt %d/3), retrying", attempt + 1)
                await asyncio.sleep(3 * (attempt + 1))
        self._client = client
        self._db = client[db_name]
        async for row in self._db[KV_COLLECTION].find({}, {"data": 1}):
            if row.get("_id") in NAMESPACES and isinstance(row.get("data"), str):
                self._values[row["_id"]] = row["data"]

    def _kick_flusher(self) -> None:
        """Schedule a flush on the event loop. Safe to call from any thread."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._ensure_flusher)
        except RuntimeError:  # loop closed while shutting down
            pass

    def _ensure_flusher(self) -> None:
        if self._flusher is None or self._flusher.done():
            self._flusher = asyncio.ensure_future(self._flush_loop())

    async def _flush_loop(self) -> None:
        await asyncio.sleep(FLUSH_DELAY)
        while True:
            with self._lock:
                pending = bool(self._dirty)
            if not pending:
                return
            try:
                await self._flush_once()
            except Exception:
                logging.warning("Could not write data sets to MongoDB; will retry", exc_info=True)
                await asyncio.sleep(RETRY_DELAY)

    async def _flush_once(self) -> None:
        from pymongo import UpdateOne

        with self._lock:
            names = sorted(self._dirty)
            snapshot = [(name, self._values[name]) for name in names if name in self._values]
            self._dirty.difference_update(names)
        if not snapshot:
            return
        now = _utcnow()
        ops = [
            UpdateOne({"_id": name}, {"$set": {"data": text, "updated_at": now}}, upsert=True)
            for name, text in snapshot
        ]
        try:
            await self._db[KV_COLLECTION].bulk_write(ops, ordered=False)
        except Exception:
            with self._lock:
                self._dirty.update(names)  # keep them queued; the next flush writes the latest value
            raise

    async def _close_client(self) -> None:
        client, self._client, self._db = self._client, None, None
        if client is not None:
            try:
                await asyncio.wait_for(client.close(), timeout=5)
            except Exception:
                logging.warning("Unexpected error closing MongoDB client in %s", __name__, exc_info=True)

    # ── file backend ─────────────────────────────────────────────────────────

    def _path(self, namespace: str) -> str:
        return os.path.join(self._data_dir or ".", NAMESPACES[namespace])

    def _load_files(self) -> None:
        for namespace, filename in NAMESPACES.items():
            path = self._path(namespace)
            if not os.path.exists(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    raw = fh.read()
                text = _encode(namespace, raw) if namespace in TEXT_NAMESPACES else raw
                _decode(text)
            except (OSError, ValueError) as exc:
                logging.warning("Could not load %s: %s", filename, exc)
                continue
            with self._lock:
                self._values[namespace] = text

    def _write_file(self, namespace: str, text: str) -> None:
        # A text data set is written as the plain string (like the old .session.txt file);
        # every other data set is written as its JSON text (like the old .json files).
        body = _decode(text) if namespace in TEXT_NAMESPACES else text
        try:
            write_text_atomic(self._path(namespace), body)
            with self._lock:
                self._dirty.discard(namespace)
        except OSError:
            logging.warning("Could not save %s", NAMESPACES[namespace], exc_info=True)


def _check(namespace: str) -> None:
    if namespace not in NAMESPACES:
        raise KeyError(f"Unknown data set {namespace!r}; add it to store.NAMESPACES")


_store = _Store()

get = _store.get
set = _store.set
db = _store.db
init = _store.init
flush_now = _store.flush_now
wipe = _store.wipe


def current_backend() -> str:
    """Name of the active backend ("mongodb", "files", or "none"), for logs and status cards."""
    return _store.backend
