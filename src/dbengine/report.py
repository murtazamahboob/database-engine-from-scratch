"""Deterministic demo and benchmark scenarios (fictional data only)."""

from __future__ import annotations

import random

from .engine import DatabaseEngine

# Invented book catalog: integer ids -> fictional titles.
_CATALOG = {
    101: "The Clockwork Garden",
    102: "Salt and Cinder",
    103: "A Field Guide to Clouds",
    104: "The Ninth Archive",
    105: "Paper Moons",
    106: "The Glass Observatory",
    107: "Winter Arithmetic",
    108: "The Mapmaker's Daughter",
    109: "Signals in the Static",
    110: "The Last Ferry",
    111: "An Atlas of Small Hours",
    112: "The Velvet Engine",
}


def run_demo() -> str:
    lines: list[str] = []
    lines.append("=== Database Engine from Scratch — demo ===")
    lines.append("")
    engine = DatabaseEngine(btree_max_keys=4, buffer_pool_capacity=3)

    tx1 = engine.begin()
    for key in sorted(_CATALOG):
        engine.put(tx1, key, _CATALOG[key])
    engine.commit(tx1)
    lines.append(f"tx{tx1} committed: inserted {len(_CATALOG)} fictional catalog records")

    tx2 = engine.begin()
    engine.put(tx2, 103, "A Field Guide to Clouds (2nd ed.)")
    engine.delete(tx2, 105)
    engine.put(tx2, 120, "The Hollow Meridian")
    engine.commit(tx2)
    lines.append(f"tx{tx2} committed: updated 103, deleted 105, inserted 120")

    tx3 = engine.begin()
    engine.put(tx3, 130, "Ghost Record (never committed)")
    engine.put(tx3, 101, "Overwritten (never committed)")
    lines.append(f"tx{tx3} wrote 130 and overwrote 101, then the process CRASHES")
    lines.append("")

    report = engine.crash_and_recover()
    lines.append("Recovery from the write-ahead log:")
    lines.append(f"  committed transactions redone: {report.committed_txids}")
    lines.append(f"  operations redone: {report.redone_ops}")
    lines.append(f"  uncommitted operations skipped: {report.skipped_uncommitted_ops}")
    lines.append(f"  get(130) after recovery: {engine.get(130)}")
    lines.append(f"  get(101) after recovery: {engine.get(101)!r} (original, not the overwrite)")
    lines.append(f"  get(105) after recovery: {engine.get(105)} (committed delete stands)")
    lines.append("")
    lines.append("Range scan 100..125 after recovery:")
    for key, value in engine.range_scan(100, 125):
        lines.append(f"  {key}: {value}")
    lines.append("")
    stats = engine.stats()
    lines.append(
        "B+ tree: height={height} leaves={leaf_nodes} internal={internal_nodes} "
        "live keys={live_keys} tombstones={tombstones}".format(**stats["btree"])
    )
    lines.append(
        "Buffer pool: hits={hits} misses={misses} evictions={evictions} "
        "writebacks={writebacks}".format(**stats["buffer_pool"])
    )
    lines.append(f"Heap pages: {stats['pages']['heap_pages']}, WAL entries: {stats['wal']['entries']}")
    return "\n".join(lines) + "\n"


def run_benchmark() -> str:
    lines: list[str] = []
    lines.append("=== Database Engine from Scratch — benchmark ===")
    lines.append("")
    rng = random.Random(20261223)
    keys = list(range(1, 201))
    rng.shuffle(keys)

    for max_keys in (4, 16):
        engine = DatabaseEngine(btree_max_keys=max_keys, buffer_pool_capacity=4)
        tx = engine.begin()
        for key in keys:
            engine.put(tx, key, f"record-{key}")
        engine.commit(tx)
        oracle = {key: f"record-{key}" for key in keys}
        ok = all(engine.get(key) == value for key, value in oracle.items())
        scan_ok = engine.range_scan(50, 59) == [(k, oracle[k]) for k in range(50, 60)]
        stats = engine.stats()["btree"]
        lines.append(
            f"B+ tree max_keys={max_keys}: height={stats['height']} "
            f"leaves={stats['leaf_nodes']} internal={stats['internal_nodes']} "
            f"200 lookups match oracle: {ok}, range scan 50..59 ok: {scan_ok}"
        )
    lines.append("")

    for capacity in (2, 8):
        engine = DatabaseEngine(btree_max_keys=8, buffer_pool_capacity=capacity)
        tx = engine.begin()
        for key in range(1, 61):
            engine.put(tx, key, f"record-{key}")
        engine.commit(tx)
        for _ in range(3):
            engine.range_scan(1, 60)
        pool = engine.stats()["buffer_pool"]
        lines.append(
            f"Buffer pool capacity={capacity}: hits={pool['hits']} misses={pool['misses']} "
            f"evictions={pool['evictions']} writebacks={pool['writebacks']} "
            f"(3 full scans of 60 records)"
        )
    lines.append("")

    engine = DatabaseEngine()
    tx = engine.begin()
    for key in range(1, 31):
        engine.put(tx, key, f"record-{key}")
    engine.commit(tx)
    tx = engine.begin()
    engine.delete(tx, 7)
    engine.put(tx, 31, "record-31")
    engine.commit(tx)
    tx = engine.begin()
    engine.put(tx, 32, "ghost")
    engine.delete(tx, 8)
    report = engine.crash_and_recover()
    expected = [k for k in range(1, 32) if k != 7]
    lines.append(
        f"Crash recovery: redone={report.redone_ops} skipped={report.skipped_uncommitted_ops} "
        f"recovered keys match last committed state: {report.recovered_keys == expected}"
    )
    return "\n".join(lines) + "\n"
