"""Write-ahead log (WAL) with before-images and redo-based recovery.

Every mutating operation is appended to the log *before* it is applied,
together with the value it overwrites (its before-image). A transaction
is durable once its COMMIT record is in the log. Recovery replays, in
LSN order, only the operations of committed transactions — operations
of transactions that never committed are skipped, which is exactly the
state a crash mid-transaction must recover to.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

BEGIN = "BEGIN"
PUT = "PUT"
DELETE = "DELETE"
COMMIT = "COMMIT"
ABORT = "ABORT"


@dataclass(frozen=True)
class WALEntry:
    lsn: int
    txid: int
    op: str
    key: Optional[int] = None
    before: Optional[str] = None
    after: Optional[str] = None


class WriteAheadLog:
    def __init__(self) -> None:
        self._entries: list[WALEntry] = []
        self._next_lsn = 1

    def append(
        self,
        txid: int,
        op: str,
        key: Optional[int] = None,
        before: Optional[str] = None,
        after: Optional[str] = None,
    ) -> WALEntry:
        entry = WALEntry(
            lsn=self._next_lsn, txid=txid, op=op, key=key, before=before, after=after
        )
        self._entries.append(entry)
        self._next_lsn += 1
        return entry

    @property
    def entries(self) -> list[WALEntry]:
        return list(self._entries)

    def __len__(self) -> int:
        return len(self._entries)

    def committed_txids(self) -> set[int]:
        return {entry.txid for entry in self._entries if entry.op == COMMIT}

    def redo_ops(self) -> list[WALEntry]:
        """PUT/DELETE entries belonging to committed transactions, in LSN order."""
        committed = self.committed_txids()
        return [
            entry
            for entry in self._entries
            if entry.op in (PUT, DELETE) and entry.txid in committed
        ]

    def skipped_ops(self) -> list[WALEntry]:
        """PUT/DELETE entries of transactions that never committed."""
        committed = self.committed_txids()
        return [
            entry
            for entry in self._entries
            if entry.op in (PUT, DELETE) and entry.txid not in committed
        ]
