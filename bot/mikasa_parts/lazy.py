"""Deferred module reference.

A module may name a module that is loaded later (a later feature). LazyModule loads it on first
use, so nothing is imported before it is needed and handler registration order stays the same."""

import importlib


class LazyModule:
    def __init__(self, package: str, name: str):
        object.__setattr__(self, "_qualname", f"{package}.{name}")
        object.__setattr__(self, "_module", None)

    def _load(self):
        module = object.__getattribute__(self, "_module")
        if module is None:
            module = importlib.import_module(object.__getattribute__(self, "_qualname"))
            object.__setattr__(self, "_module", module)
        return module

    def __getattr__(self, name):
        return getattr(self._load(), name)

    def __setattr__(self, name, value):
        setattr(self._load(), name, value)
