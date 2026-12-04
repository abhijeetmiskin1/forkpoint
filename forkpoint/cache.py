"""Bounded content-addressed cache for immutable source-blob static analysis."""

from collections import OrderedDict
import hashlib


MAX_ENTRIES = 512


class BlobAnalysisCache:
    """Deterministic LRU cache keyed by exact committed source content and parameters."""

    def __init__(self, max_entries: int = MAX_ENTRIES):
        self._max_entries = max_entries
        self._store: OrderedDict[tuple, tuple] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    @staticmethod
    def key(namespace: str, repo: str, path: str, revision: str, text: str, *extra) -> tuple:
        digest = hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()
        return (namespace, repo, path, revision, digest, extra)

    def get_or_compute(self, cache_key: tuple, compute):
        cached = self._store.get(cache_key)
        if cached is not None:
            self.hits += 1
            self._store.move_to_end(cache_key)
            return cached
        self.misses += 1
        value = tuple(compute())
        self._store[cache_key] = value
        if len(self._store) > self._max_entries:
            self._store.popitem(last=False)
            self.evictions += 1
        return value

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {
            "entries": len(self._store),
            "max_entries": self._max_entries,
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "hit_rate": round(self.hits / total, 4) if total else 0.0,
        }

    def clear(self) -> None:
        self._store.clear()
        self.hits = 0
        self.misses = 0
        self.evictions = 0


ANALYSIS_CACHE = BlobAnalysisCache()


def cache_stats() -> dict:
    return ANALYSIS_CACHE.stats()


def clear_cache() -> None:
    ANALYSIS_CACHE.clear()
