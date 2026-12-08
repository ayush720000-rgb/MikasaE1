"""A small in-memory stand-in for pymongo's AsyncMongoClient (only what Mikasa uses).

Data lives in a module-level registry keyed by URI, so a "restart" (a new client for the same
URI) sees the same documents, like a real server would. Filters support equality, $in, $nin and
$eq on top-level fields, which is all the bot queries.
"""

import copy

from pymongo import DeleteMany, ReplaceOne, UpdateOne

_SERVERS: dict[str, dict] = {}


def reset() -> None:
    _SERVERS.clear()


def _matches(doc: dict, flt: dict) -> bool:
    for key, cond in flt.items():
        value = doc.get(key)
        if isinstance(cond, dict):
            for op, arg in cond.items():
                if op == "$in" and value not in arg:
                    return False
                if op == "$nin" and value in arg:
                    return False
                if op == "$eq" and value != arg:
                    return False
        elif value != cond:
            return False
    return True


class FakeCursor:
    def __init__(self, docs):
        self._docs = [copy.deepcopy(d) for d in docs]

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._docs:
            raise StopAsyncIteration
        return self._docs.pop(0)


class FakeCollection:
    def __init__(self, docs: dict):
        self._docs = docs  # _id -> document

    def find(self, flt=None, projection=None):
        flt = flt or {}
        return FakeCursor([d for d in self._docs.values() if _matches(d, flt)])

    async def create_index(self, *args, **kwargs):
        return "index"

    async def delete_many(self, flt):
        for _id in [i for i, d in self._docs.items() if _matches(d, flt)]:
            del self._docs[_id]

    async def bulk_write(self, ops, ordered=False):
        for op in ops:
            if isinstance(op, DeleteMany):
                await self.delete_many(op._filter)
            elif isinstance(op, UpdateOne):
                target = next((d for d in self._docs.values() if _matches(d, op._filter)), None)
                if target is None and op._upsert:
                    target = dict(op._filter)
                    self._docs[target["_id"]] = target
                if target is not None:
                    for key, val in op._doc.get("$set", {}).items():
                        target[key] = copy.deepcopy(val)
            elif isinstance(op, ReplaceOne):
                _id = op._filter["_id"]
                if _id in self._docs or op._upsert:
                    self._docs[_id] = copy.deepcopy(op._doc)
            else:
                raise TypeError(f"fake collection does not support {type(op).__name__}")


class FakeDatabase:
    def __init__(self, name: str, server: dict):
        self._name = name
        self._server = server

    def __getitem__(self, collection: str) -> FakeCollection:
        docs = self._server.setdefault(f"{self._name}.{collection}", {})
        return FakeCollection(docs)

    async def command(self, name, *args, **kwargs):
        if name != "dbStats":
            raise ValueError(f"fake does not implement {name}")
        size = 0
        for key, docs in self._server.items():
            if key.startswith(f"{self._name}."):
                size += sum(len(repr(d)) for d in docs.values())
        return {"dataSize": size}


class _Admin:
    async def command(self, name, *args, **kwargs):
        return {"ok": 1.0}


class FakeAsyncMongoClient:
    def __init__(self, uri, **kwargs):
        self._uri = uri
        self._server = _SERVERS.setdefault(uri, {})
        self.admin = _Admin()

    def __getitem__(self, name: str) -> FakeDatabase:
        return FakeDatabase(name, self._server)

    async def close(self):
        return None
