# Persistence

Mikasa keeps its data in one of two places, chosen at startup.

## Backends

| Backend | When it is used | Where data lives |
|---|---|---|
| **MongoDB** | `MONGODB_URI` is set and reachable | `kv_store` collection (one document per data set), `mikasa_bits` (one document per Bits key), `mikasa_members` (one document per chat and user). Database name: `MONGODB_DB` (default `mikasa`). |
| **JSON files** | `MONGODB_URI` is not set, or MongoDB cannot be reached at startup | Files in `DATA_DIR` (see `bot/mikasa_parts/store.py`, `NAMESPACES`) |

If the database is set but unreachable at startup, the bot logs `STORAGE FALLBACK` and uses the files.
Surrounding quotes on `MONGODB_URI` are stripped automatically, but the value should be entered without them.

## Who owns what

- `bot/mikasa_parts/store.py` owns the MongoDB client and every JSON data set. Features call `store.get(name, default)` and `store.set(name, value)`. Each name must be listed in `store.NAMESPACES`; unknown names raise `KeyError`. The collection names live there too (`KV_COLLECTION`, `BITS_COLLECTION`, `MEMBERS_COLLECTION`).
- `bot/mikasa_parts/bits_storage/` owns Bits (the per-user currency). It is queried per user, so it has its own collection and is written in batches.
- `bot/mikasa_parts/member_store.py` owns member lists. Each chat is loaded when a feature needs it and dropped from RAM after 5 idle minutes.

## Write behaviour

- **Files:** each write is atomic (temp file, `fsync`, then replace), so a crash never leaves a half-written file.
- **MongoDB:** writes are coalesced and sent as one bulk write about 1.5 seconds after the last change. A failed write is kept queued and retried.
- **Shutdown:** pending writes are flushed before the process exits, so a redeploy does not drop recent changes.

## Storage size

`/ping` shows the database data size against `MONGODB_STORAGE_LIMIT_MB` (default `512`, the MongoDB Atlas free-tier limit).

## Reset

`/cleardb` empties the `mikasa_bits` and `mikasa_members` collections, the `kv_store` documents, and the JSON files, then resets the RAM copies.

## Running the storage tests

    python -m unittest discover -t . -s tests -v

The storage tests use a temporary folder and an in-memory fake MongoDB client (`tests/fake_mongo.py`). They never touch the real data files or a real database.
