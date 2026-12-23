# Database Engine from Scratch — B+ Tree Index, Write-Ahead Log, Buffer Pool & Crash Recovery in Pure Python

A database storage engine built from scratch in pure stdlib Python: slotted heap pages behind an LRU buffer pool, a B+ tree index with linked-leaf range scans, a write-ahead log with before-images, and transactions with abort-undo and crash recovery that redoes only committed work. Fully offline and deterministic — fictional records only, no SQL parser, no API key.

## Features

- **B+ tree index from scratch** — integer keys, configurable node size (`max_keys`), node splits with separator promotion, linked leaves for ordered range scans, tombstone deletes plus a `compact()` rebuild, and tree-shape statistics (height, leaf/internal node counts). Lookups and scans are tested against a sorted-dict oracle on 200 seeded keys.
- **Slotted heap pages** — fixed-size (512-byte serialized) pages of `[key, value]` records with free-slot reuse; a record that does not fit rolls back cleanly instead of corrupting the page.
- **LRU buffer pool** — page cache in front of a simulated disk with hit/miss/eviction/writeback counters; dirty pages are written back on eviction and on flush. The benchmark shows capacity 2 vs 8 on the same workload (18 vs 3 misses).
- **Write-ahead log with before-images** — every PUT/DELETE is logged with the value it overwrites *before* it is applied; a transaction is durable only once its COMMIT record is in the log.
- **Transactions** — `begin` / `put` / `delete` / `get` / `commit` / `abort` with read-your-writes; `abort` undoes inserts, updates and deletes from the before-images.
- **Crash recovery** — `crash_and_recover()` discards all volatile state and rebuilds it by redoing, in LSN order, only the operations of committed transactions. Uncommitted writes vanish, committed deletes stand — the demo crashes mid-transaction and proves both.
- **Deterministic by design** — no wall clock anywhere, seeded benchmark data uses a local `random.Random`, and two runs produce byte-identical output.
- **Fictional data only** — an invented book catalog and `record-N` strings. Nothing touches a real database or a real file; the "disk" is an in-memory page image.

## Example output

```text
=== Database Engine from Scratch — demo ===

tx1 committed: inserted 12 fictional catalog records
tx2 committed: updated 103, deleted 105, inserted 120
tx3 wrote 130 and overwrote 101, then the process CRASHES

Recovery from the write-ahead log:
  committed transactions redone: [1, 2]
  operations redone: 15
  uncommitted operations skipped: 2
  get(130) after recovery: None
  get(101) after recovery: 'The Clockwork Garden' (original, not the overwrite)
  get(105) after recovery: None (committed delete stands)

Range scan 100..125 after recovery:
  101: The Clockwork Garden
  102: Salt and Cinder
  103: A Field Guide to Clouds (2nd ed.)
  104: The Ninth Archive
  106: The Glass Observatory
  107: Winter Arithmetic
  108: The Mapmaker's Daughter
  109: Signals in the Static
  110: The Last Ferry
  111: An Atlas of Small Hours
  112: The Velvet Engine
  120: The Hollow Meridian

B+ tree: height=2 leaves=4 internal=1 live keys=12 tombstones=1
Buffer pool: hits=27 misses=1 evictions=0 writebacks=1
Heap pages: 1, WAL entries: 22
```

Benchmark highlights: with 200 seeded keys the B+ tree matches the sorted-dict oracle on every lookup and range scan at both `max_keys=4` (height 4, 69 leaves) and `max_keys=16` (height 2, 17 leaves) — the fan-out/height trade-off, measured. Crash recovery after 32 committed operations and 2 uncommitted ones recovers exactly the last committed state.

## Installation

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # runtime is stdlib-only; installs pytest for tests
.venv/bin/pip install -e .                  # optional: provides the `dbeng` command
```

Requires Python 3.10+. No runtime dependencies.

## Usage

```bash
python examples/demo.py            # transactions, crash, WAL recovery
python examples/benchmark.py       # B+ tree vs oracle, buffer pool, recovery
dbeng demo                         # same demo via the installed CLI
dbeng benchmark                    # same benchmark via the installed CLI
python -m pytest -q                # 32 tests
```

Library use:

```python
from dbengine import DatabaseEngine

engine = DatabaseEngine(btree_max_keys=4, buffer_pool_capacity=4)
tx = engine.begin()
engine.put(tx, 101, "The Clockwork Garden")
engine.put(tx, 102, "Salt and Cinder")
engine.commit(tx)

tx = engine.begin()
engine.put(tx, 103, "Ghost Record")   # never committed
report = engine.crash_and_recover()   # simulate a crash + restart
print(engine.get(103))                # None — uncommitted work is gone
print(engine.range_scan(100, 110))    # [(101, 'The Clockwork Garden'), (102, 'Salt and Cinder')]
print(report.recovered_keys)          # [101, 102]
```

## How it works

1. **Records** (`int` key -> `str` value) live in slotted heap pages. Each page serializes to at most 512 bytes of JSON; inserts reuse tombstoned slots before appending, and an insert that would overflow the page is rolled back.
2. **The buffer pool** caches pages in front of the simulated disk. A fetch is a hit (page becomes most-recently-used) or a miss (page is loaded, evicting the least-recently-used page and writing it back first if dirty). Commit flushes dirty pages.
3. **The B+ tree** maps each key to its `(page_id, slot)` location. Leaves are linked for range scans; internal separators equal the first key of the right child; splits promote the middle separator. Deletes tombstone the leaf entry so separators stay valid, and `compact()` rebuilds without tombstones.
4. **The WAL** records BEGIN/PUT/DELETE/COMMIT/ABORT with monotonically increasing LSNs. PUT/DELETE entries carry the before-image (the value being overwritten), which is what `abort` uses to undo.
5. **Recovery** is redo-only: rebuild empty heap + index, then replay PUT/DELETE entries of committed transactions in LSN order. Because uncommitted operations are simply never replayed, the recovered state equals the last committed state by construction — and the tests check it key by key.

## Honest limitations

This is a teaching storage engine, not a production database: integer keys and short string values only, no SQL parser (that is a query-layer concern), no concurrency control or locking (transactions are sequential), no checkpointing or log truncation, and the "disk" is an in-memory page image rather than a real file, so durability is simulated, not real. Deletes are tombstones until `compact()` runs. It proves the page, index, logging and recovery mechanics correct and deterministic on small fictional workloads — it does not store real data.

## Project structure

```text
database-engine-from-scratch/
├── examples/
│   ├── benchmark.py      # B+ tree vs oracle, buffer-pool capacities, recovery
│   └── demo.py           # the deterministic crash-recovery demo
├── src/dbengine/
│   ├── __init__.py       # public API
│   ├── __main__.py       # python -m dbengine
│   ├── btree.py          # B+ tree index (splits, range scans, tombstones)
│   ├── cli.py            # dbeng demo|benchmark
│   ├── engine.py         # heap + index + WAL + transactions + recovery
│   ├── pages.py          # slotted pages, simulated disk, LRU buffer pool
│   ├── report.py         # demo and benchmark scenarios
│   └── wal.py            # write-ahead log with before-images
├── tests/                # 32 tests (btree, pages, wal/engine, report/cli)
├── LICENSE
├── pyproject.toml
├── README.md
└── requirements.txt
```

## Tech stack

Python 3.10+ standard library only (`dataclasses`, `argparse`, `collections`, `json`, `bisect`, `random` with explicit seeds). Tests use pytest 9.2.0. Fully offline, deterministic, no model or API key.

## License

MIT — see `LICENSE`.
