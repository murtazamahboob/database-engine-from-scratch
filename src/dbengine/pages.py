"""Page-based storage: slotted pages, a simulated disk, and an LRU buffer pool.

A page is a fixed-size (512-byte serialized) slotted container of
``[key, value]`` records; a deleted record leaves a ``None`` slot. The
"disk" is an in-memory dict of page images so the demo is deterministic
and touches no real files. The buffer pool caches pages in front of the
disk with least-recently-used eviction and writes dirty pages back on
eviction or flush.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

PAGE_SIZE = 512


@dataclass
class Page:
    page_id: int
    records: list[Optional[list]] = field(default_factory=list)

    def serialize(self) -> bytes:
        payload = {"page_id": self.page_id, "records": self.records}
        return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()

    @classmethod
    def deserialize(cls, raw: bytes) -> "Page":
        payload = json.loads(raw.decode())
        return cls(page_id=payload["page_id"], records=payload["records"])

    def _fits(self) -> bool:
        return len(self.serialize()) <= PAGE_SIZE

    def insert_record(self, key: int, value: str) -> Optional[int]:
        """Insert into a free slot; return the slot index or None if full."""
        for idx, record in enumerate(self.records):
            if record is None:
                self.records[idx] = [key, value]
                if self._fits():
                    return idx
                self.records[idx] = None
                return None
        self.records.append([key, value])
        if self._fits():
            return len(self.records) - 1
        self.records.pop()
        return None

    def update_record(self, slot: int, key: int, value: str) -> bool:
        old = self.records[slot]
        self.records[slot] = [key, value]
        if self._fits():
            return True
        self.records[slot] = old
        return False

    def delete_record(self, slot: int) -> None:
        self.records[slot] = None

    def read_record(self, slot: int) -> Optional[list]:
        return self.records[slot]

    def live_count(self) -> int:
        return sum(1 for record in self.records if record is not None)


class DiskImage:
    """Simulated disk: page_id -> serialized page bytes."""

    def __init__(self) -> None:
        self._pages: dict[int, bytes] = {}

    def read(self, page_id: int) -> Optional[bytes]:
        return self._pages.get(page_id)

    def write(self, page_id: int, raw: bytes) -> None:
        self._pages[page_id] = raw

    def page_ids(self) -> list[int]:
        return sorted(self._pages)


class BufferPool:
    """LRU page cache in front of a :class:`DiskImage`."""

    def __init__(self, disk: DiskImage, capacity: int = 4) -> None:
        if capacity < 1:
            raise ValueError("buffer pool capacity must be at least 1")
        self.disk = disk
        self.capacity = capacity
        self._cache: "OrderedDict[int, Page]" = OrderedDict()
        self._dirty: set[int] = set()
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.writebacks = 0

    def fetch(self, page_id: int) -> Page:
        if page_id in self._cache:
            self.hits += 1
            self._cache.move_to_end(page_id)
            return self._cache[page_id]
        self.misses += 1
        raw = self.disk.read(page_id)
        page = Page.deserialize(raw) if raw is not None else Page(page_id=page_id)
        while len(self._cache) >= self.capacity:
            evict_id, evict_page = self._cache.popitem(last=False)
            self.evictions += 1
            if evict_id in self._dirty:
                self.disk.write(evict_id, evict_page.serialize())
                self._dirty.discard(evict_id)
                self.writebacks += 1
        self._cache[page_id] = page
        return page

    def mark_dirty(self, page_id: int) -> None:
        self._dirty.add(page_id)

    def flush(self) -> None:
        for page_id in sorted(self._dirty):
            page = self._cache.get(page_id)
            if page is not None:
                self.disk.write(page_id, page.serialize())
                self.writebacks += 1
        self._dirty.clear()

    def stats(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "writebacks": self.writebacks,
            "cached_pages": len(self._cache),
        }
