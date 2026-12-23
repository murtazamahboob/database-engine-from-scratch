"""The database engine: heap pages + B+ tree index + WAL + transactions.

Records (``int`` key -> ``str`` value) live in slotted heap pages reached
through the buffer pool; the B+ tree indexes each key to its
``(page_id, slot)`` location. Operations apply immediately (so a
transaction reads its own writes) but are logged to the WAL first.
``abort`` undoes a transaction from its before-images; ``crash_and_recover``
throws away all volatile state and rebuilds it by redoing only the
committed transactions from the WAL.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import wal as walmod
from .btree import BPlusTree
from .pages import BufferPool, DiskImage
from .wal import WriteAheadLog

Location = tuple[int, int]  # (page_id, slot)


@dataclass(frozen=True)
class RecoveryReport:
    committed_txids: list[int]
    redone_ops: int
    skipped_uncommitted_ops: int
    recovered_keys: list[int]


class DatabaseEngine:
    def __init__(self, btree_max_keys: int = 4, buffer_pool_capacity: int = 4) -> None:
        self.btree_max_keys = btree_max_keys
        self.buffer_pool_capacity = buffer_pool_capacity
        self.wal = WriteAheadLog()
        self._reset_volatile()
        self._next_txid = 1

    def _reset_volatile(self) -> None:
        self.btree = BPlusTree(max_keys=self.btree_max_keys)
        self.disk = DiskImage()
        self.pool = BufferPool(self.disk, capacity=self.buffer_pool_capacity)
        self._page_ids: list[int] = []
        self._active: dict[int, list[tuple[int, Optional[str]]]] = {}

    # -- heap file -------------------------------------------------------
    def _heap_insert(self, key: int, value: str) -> Location:
        for page_id in self._page_ids:
            page = self.pool.fetch(page_id)
            slot = page.insert_record(key, value)
            if slot is not None:
                self.pool.mark_dirty(page_id)
                return (page_id, slot)
        page_id = (max(self._page_ids) + 1) if self._page_ids else 0
        self._page_ids.append(page_id)
        page = self.pool.fetch(page_id)
        slot = page.insert_record(key, value)
        if slot is None:  # a single record larger than a page
            raise ValueError("record does not fit in an empty page")
        self.pool.mark_dirty(page_id)
        return (page_id, slot)

    def _heap_update(self, loc: Location, key: int, value: str) -> Location:
        page_id, slot = loc
        page = self.pool.fetch(page_id)
        if page.update_record(slot, key, value):
            self.pool.mark_dirty(page_id)
            return loc
        page.delete_record(slot)
        self.pool.mark_dirty(page_id)
        return self._heap_insert(key, value)

    def _heap_delete(self, loc: Location) -> None:
        page_id, slot = loc
        page = self.pool.fetch(page_id)
        page.delete_record(slot)
        self.pool.mark_dirty(page_id)

    def _heap_read(self, loc: Location) -> Optional[list]:
        page_id, slot = loc
        return self.pool.fetch(page_id).read_record(slot)

    # -- internal apply (no logging) ------------------------------------
    def _apply_put(self, key: int, value: str) -> None:
        loc = self.btree.get(key)
        if loc is None:
            loc = self._heap_insert(key, value)
        else:
            loc = self._heap_update(loc, key, value)
        self.btree.insert(key, loc)

    def _apply_delete(self, key: int) -> None:
        loc = self.btree.get(key)
        if loc is not None:
            self._heap_delete(loc)
            self.btree.delete(key)

    # -- transactions -----------------------------------------------------
    def _require_active(self, txid: int) -> None:
        if txid not in self._active:
            raise ValueError(f"transaction {txid} is not active")

    def begin(self) -> int:
        txid = self._next_txid
        self._next_txid += 1
        self.wal.append(txid, walmod.BEGIN)
        self._active[txid] = []
        return txid

    def put(self, txid: int, key: int, value: str) -> None:
        self._require_active(txid)
        if not isinstance(key, int) or not isinstance(value, str):
            raise TypeError("keys must be int and values must be str")
        before = self.get(key)
        self.wal.append(txid, walmod.PUT, key=key, before=before, after=value)
        self._apply_put(key, value)
        self._active[txid].append((key, before))

    def delete(self, txid: int, key: int) -> bool:
        self._require_active(txid)
        before = self.get(key)
        if before is None:
            return False
        self.wal.append(txid, walmod.DELETE, key=key, before=before, after=None)
        self._apply_delete(key)
        self._active[txid].append((key, before))
        return True

    def get(self, key: int) -> Optional[str]:
        loc = self.btree.get(key)
        if loc is None:
            return None
        record = self._heap_read(loc)
        if record is None or record[0] != key:
            return None
        return record[1]

    def commit(self, txid: int) -> None:
        self._require_active(txid)
        self.wal.append(txid, walmod.COMMIT)
        del self._active[txid]
        self.pool.flush()

    def abort(self, txid: int) -> None:
        self._require_active(txid)
        for key, before in reversed(self._active[txid]):
            if before is None:
                self._apply_delete(key)
            else:
                self._apply_put(key, before)
        self.wal.append(txid, walmod.ABORT)
        del self._active[txid]

    # -- crash / recovery -------------------------------------------------
    def crash_and_recover(self) -> RecoveryReport:
        """Discard volatile state and rebuild it from the WAL (redo committed)."""
        redo = self.wal.redo_ops()
        skipped = self.wal.skipped_ops()
        committed = sorted(self.wal.committed_txids())
        self._reset_volatile()
        for entry in redo:
            if entry.op == walmod.PUT:
                self._apply_put(entry.key, entry.after)
            else:
                self._apply_delete(entry.key)
        self.pool.flush()
        return RecoveryReport(
            committed_txids=committed,
            redone_ops=len(redo),
            skipped_uncommitted_ops=len(skipped),
            recovered_keys=[key for key, _ in self.btree.items()],
        )

    # -- scans / stats ------------------------------------------------------
    def range_scan(self, lo: int, hi: int) -> list[tuple[int, str]]:
        out: list[tuple[int, str]] = []
        for key, loc in self.btree.range_scan(lo, hi):
            record = self._heap_read(loc)
            if record is not None and record[0] == key:
                out.append((key, record[1]))
        return out

    def stats(self) -> dict[str, dict[str, int]]:
        return {
            "btree": self.btree.stats(),
            "buffer_pool": self.pool.stats(),
            "pages": {"heap_pages": len(self._page_ids)},
            "wal": {"entries": len(self.wal)},
        }
