"""In-memory LRU cache with a time-to-live (TTL), plus per-user "document versions".

Two caches are used by the RAG pipeline:
  1. query-embedding cache: same question text -> skip re-embedding it
  2. answer cache: same user + same documents + same question -> skip retrieval AND the LLM call

Invalidation problem: if a user uploads a new lease, an old cached answer
("I don't know") may now be wrong. Solution: every user has a version number
that we bump on upload/delete, and the version is part of the cache key:

    key v1: (user=7, version=1, "what is the rent?")  -> cached
    user uploads a file -> version becomes 2
    key v2: (user=7, version=2, "what is the rent?")  -> miss, recomputed

Old v1 entries are never read again and age out via TTL/LRU.
For multiple server instances, swap this for Redis with the same interface.
"""

import time
from collections import OrderedDict
from collections.abc import Hashable
from threading import Lock
from typing import Any


class TTLCache:
    def __init__(self, max_items: int = 1000, ttl_seconds: int = 3600):
        self.max_items = max_items
        self.ttl = ttl_seconds
        self._data: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: Hashable) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if item is None or item[0] < time.monotonic():
                if item is not None:
                    del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)  # mark as recently used
            self.hits += 1
            return item[1]

    def set(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + self.ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self.max_items:
                self._data.popitem(last=False)  # evict least recently used

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = self.misses = 0


_user_versions: dict[int, int] = {}
_versions_lock = Lock()


def user_doc_version(user_id: int) -> int:
    return _user_versions.get(user_id, 0)


def bump_user_doc_version(user_id: int) -> None:
    with _versions_lock:
        _user_versions[user_id] = _user_versions.get(user_id, 0) + 1


def normalize_question(q: str) -> str:
    """'  What is the RENT? ' -> 'what is the rent'"""
    return " ".join(q.lower().strip().rstrip("?.! ").split())
