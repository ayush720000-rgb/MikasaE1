"""Group member lists: kept in MongoDB (mikasa_members), loaded per chat when the chat is active,
and cleared from RAM once the chat has been idle for CACHE_TTL seconds.

  * Documents: one per (chat_id, user_id), with the member info as JSON text.
  * RAM: boot_config.seen_members only holds chats that were used recently.
  * ensure(chat_id): loads a chat from the database when a feature needs it (mass actions, scans).
  * release(chat_id): erases a chat from RAM when its mass action finishes.
  * The sweeper saves changed chats and erases ones idle for 5 minutes. Nothing is loaded at startup.
  * Without a database nothing is persisted and nothing is evicted (members stay in RAM, as before).

Part of bot/mikasa_parts/ (one of several parts).
"""

import asyncio
import datetime
import json
import logging
import time

from . import boot_config
from . import store

CACHE_TTL = 300.0  # seconds a chat stays in RAM after its last use (5 minutes)
SWEEP_EVERY = 60.0  # seconds between sweeps (save changed chats, drop idle ones)
CHUNK = 500  # documents per bulk write

_enabled = False
_loaded: set[int] = set()  # chats whose RAM copy holds the full list from the database
_dirty: set[int] = set()  # chats changed since their last save
_touched: dict[int, float] = {}  # chat_id -> monotonic time of last use
_load_locks: dict[int, asyncio.Lock] = {}


def _coll():
    database = store.db()
    return None if database is None else database[store.MEMBERS_COLLECTION]


def enabled() -> bool:
    return _enabled


async def start() -> bool:
    """Make sure the members collection is indexed by chat. Call once at startup."""
    global _enabled
    coll = _coll()
    if coll is None:
        _enabled = False
        logging.info("Members: no database; they stay in RAM and are not persisted")
        return False
    try:
        await coll.create_index("chat_id")  # every per-chat load filters on chat_id
    except Exception:
        _enabled = False
        logging.exception("Members: the database collection could not be prepared; members stay in RAM only")
        return False
    _enabled = True
    logging.info("Members: MongoDB (%s); RAM copy cleared after %d s idle", store.MEMBERS_COLLECTION, int(CACHE_TTL))
    return True


def _doc_id(chat_id: int, user_id: int) -> str:
    return f"{chat_id}:{user_id}"


async def _fetch(chat_id: int) -> dict[int, dict]:
    cursor = _coll().find({"chat_id": chat_id}, {"_id": 0, "user_id": 1, "info": 1})
    return {int(d["user_id"]): json.loads(d["info"]) async for d in cursor}


async def ensure(chat_id: int) -> None:
    """Make sure this chat's members are in RAM. Loads them from the database when needed."""
    if not _enabled:
        return
    _touched[chat_id] = time.monotonic()
    if chat_id in _loaded:
        return
    lock = _load_locks.setdefault(chat_id, asyncio.Lock())
    async with lock:
        if chat_id in _loaded:
            return
        try:
            rows = await _fetch(chat_id)
        except Exception:
            logging.warning("Could not load members of chat %s from the database", chat_id, exc_info=True)
            return
        # Keep anything already in RAM (it is newer than the database copy).
        boot_config.seen_members[chat_id] = {**rows, **boot_config.seen_members.get(chat_id, {})}
        _loaded.add(chat_id)


def mark_loaded(chat_id: int) -> None:
    """Call after a full member list was built in RAM (for example a complete scan)."""
    _loaded.add(chat_id)


def mark_dirty(chat_id: int) -> None:
    """This chat has a change to save; the next sweep (or shutdown) writes it."""
    _dirty.add(chat_id)


def mark_all_dirty() -> None:
    """Every chat in RAM has changes to save; the next sweep (or shutdown) writes them."""
    _dirty.update(boot_config.seen_members)


async def save_chat(chat_id: int, replace: bool = False) -> None:
    """Write one chat's members. replace=True also removes database documents that are not in RAM.

    A replace is only done when the RAM copy is known to be complete, so a failed load
    can never wipe a chat's stored members.
    """
    if not _enabled:
        return
    from pymongo import UpdateOne

    members = boot_config.seen_members.get(chat_id, {})
    replace = replace and chat_id in _loaded
    now = datetime.datetime.now(datetime.timezone.utc)
    ops = [
        UpdateOne(
            {"_id": _doc_id(chat_id, int(uid))},
            {
                "$set": {
                    "chat_id": chat_id,
                    "user_id": int(uid),
                    "info": json.dumps(info, ensure_ascii=False),
                    "updated_at": now,
                }
            },
            upsert=True,
        )
        for uid, info in members.items()
    ]
    coll = _coll()
    for i in range(0, len(ops), CHUNK):
        await coll.bulk_write(ops[i : i + CHUNK], ordered=False)
    if replace:
        keep = [int(uid) for uid in members]
        await coll.delete_many({"chat_id": chat_id, "user_id": {"$nin": keep}})
    _dirty.discard(chat_id)


async def save_safe(chat_id: int, replace: bool = False) -> None:
    try:
        await save_chat(chat_id, replace=replace)
    except Exception:
        logging.warning("Could not save members of chat %s to the database", chat_id, exc_info=True)


async def flush_all() -> None:
    """Save every changed chat. Used on shutdown."""
    for chat_id in list(_dirty):
        await save_safe(chat_id)


async def sweep_once(now: float | None = None) -> None:
    """Save changed chats, then drop chats idle for CACHE_TTL seconds from RAM."""
    if not _enabled:
        return
    now = time.monotonic() if now is None else now
    freed = 0
    for chat_id in list(boot_config.seen_members):
        if chat_id in _dirty:
            try:
                await save_chat(chat_id)
            except Exception:
                logging.warning("Could not save members of chat %s; kept in RAM for now", chat_id, exc_info=True)
                continue
        last = _touched.setdefault(chat_id, now)
        if now - last >= CACHE_TTL:
            _drop_chat(chat_id)
            freed += 1
    if freed:
        boot_config._release_memory()  # give the freed memory back to the OS
        remaining = sum(len(v) for v in boot_config.seen_members.values())
        logging.info(
            "Members: freed %d idle chat(s) from RAM; %d chat(s), %d member(s) still in RAM",
            freed,
            len(boot_config.seen_members),
            remaining,
        )


async def sweep_loop() -> None:
    while True:
        await asyncio.sleep(SWEEP_EVERY)
        try:
            await sweep_once()
        except Exception:
            logging.warning("Member sweep failed", exc_info=True)


def forget_ram() -> None:
    """Empty RAM (used by /forget). The database keeps everything and chats reload on use."""
    boot_config.seen_members.clear()
    from .members_settings_admin import mod_target, member_sync

    mod_target.seen_bots.clear()
    member_sync._mt_deleted_ids.clear()
    member_sync._mt_sync_at.clear()
    _loaded.clear()
    _dirty.clear()
    _touched.clear()


async def wipe() -> None:
    """Erase every stored member (used by /cleardb)."""
    forget_ram()
    if _enabled:
        await _coll().delete_many({})


def _drop_chat(chat_id: int) -> None:
    """Erase one chat from RAM: its members, bots, deleted-account ids and scan timers."""
    boot_config.seen_members.pop(chat_id, None)
    _loaded.discard(chat_id)
    _touched.pop(chat_id, None)
    _dirty.discard(chat_id)
    from .members_settings_admin import mod_target, member_sync

    mod_target.seen_bots.pop(chat_id, None)
    member_sync._mt_deleted_ids.pop(chat_id, None)
    member_sync._mt_sync_at.pop(chat_id, None)


async def release(chat_id: int) -> None:
    """Called when a mass action finishes: save anything changed to MongoDB.

    The chat stays in RAM until it has been idle for CACHE_TTL (5 minutes), then the sweeper erases it.
    """
    if chat_id in _dirty:
        await save_safe(chat_id)
