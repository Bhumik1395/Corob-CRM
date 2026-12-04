import math
import threading
import time
from typing import Any, Callable

import pandas as pd

from app.core import config


class TTLCache:

    def __init__(self) -> None:
        self._data: dict[Any, tuple[float, Any]] = {}
        self._locks: dict[Any, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock_for(self, key: Any) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def peek(self, key: Any) -> Any:
        hit = self._data.get(key)
        if hit and hit[0] > time.monotonic():
            return _copy(hit[1])
        return None

    def pin(self, key: Any, value: Any) -> None:
        with self._lock_for(key):
            self._data[key] = (math.inf, value)

    def get_or_load(self, key: Any, loader: Callable[[], Any], ttl: int | None = None) -> Any:
        ttl = config.SOURCE_CACHE_TTL_SECONDS if ttl is None else ttl
        hit = self._data.get(key)
        if hit and hit[0] > time.monotonic():
            return _copy(hit[1])
        with self._lock_for(key):
            hit = self._data.get(key)
            if hit and hit[0] > time.monotonic():
                return _copy(hit[1])
            value = loader()
            self._data[key] = (time.monotonic() + ttl, value)
            return _copy(value)

    def invalidate(self, key: Any) -> None:
        with self._guard:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._guard:
            self._data.clear()


def _copy(value: Any) -> Any:
    return value.copy() if isinstance(value, pd.DataFrame) else value


cache = TTLCache()
