import pytest

from dbengine.engine import DatabaseEngine


def _engine_with(records):
    engine = DatabaseEngine()
    tx = engine.begin()
    for key, value in records.items():
        engine.put(tx, key, value)
    engine.commit(tx)
    return engine


def test_put_get_commit():
    engine = _engine_with({1: "one", 2: "two"})
    assert engine.get(1) == "one"
    assert engine.get(2) == "two"
    assert engine.get(3) is None


def test_read_your_writes_inside_transaction():
    engine = DatabaseEngine()
    tx = engine.begin()
    engine.put(tx, 5, "five")
    assert engine.get(5) == "five"  # visible before commit
    engine.commit(tx)
    assert engine.get(5) == "five"


def test_abort_undoes_insert_update_and_delete():
    engine = _engine_with({1: "one", 2: "two"})
    tx = engine.begin()
    engine.put(tx, 3, "three")
    engine.put(tx, 1, "ONE")
    engine.delete(tx, 2)
    engine.abort(tx)
    assert engine.get(3) is None
    assert engine.get(1) == "one"
    assert engine.get(2) == "two"


def test_committed_delete_and_range_scan():
    engine = _engine_with({k: f"v{k}" for k in range(1, 11)})
    tx = engine.begin()
    assert engine.delete(tx, 4) is True
    assert engine.delete(tx, 999) is False
    engine.commit(tx)
    assert engine.get(4) is None
    assert engine.range_scan(3, 6) == [(3, "v3"), (5, "v5"), (6, "v6")]


def test_crash_recovery_redoes_only_committed():
    engine = _engine_with({1: "one", 2: "two"})
    tx = engine.begin()
    engine.put(tx, 3, "three")
    engine.commit(tx)
    tx = engine.begin()
    engine.put(tx, 4, "ghost")
    engine.put(tx, 1, "OVERWRITTEN")
    engine.delete(tx, 2)
    # crash without commit
    report = engine.crash_and_recover()
    assert engine.get(1) == "one"
    assert engine.get(2) == "two"
    assert engine.get(3) == "three"
    assert engine.get(4) is None
    assert report.recovered_keys == [1, 2, 3]
    assert report.skipped_uncommitted_ops == 3
    assert report.redone_ops == 3


def test_crash_recovery_keeps_committed_delete():
    engine = _engine_with({1: "one", 2: "two"})
    tx = engine.begin()
    engine.delete(tx, 2)
    engine.commit(tx)
    report = engine.crash_and_recover()
    assert engine.get(2) is None
    assert report.recovered_keys == [1]


def test_aborted_transaction_is_not_redone():
    engine = _engine_with({1: "one"})
    tx = engine.begin()
    engine.put(tx, 2, "two")
    engine.abort(tx)
    report = engine.crash_and_recover()
    assert engine.get(2) is None
    assert report.recovered_keys == [1]
    assert report.skipped_uncommitted_ops == 1


def test_wal_records_before_images():
    engine = _engine_with({1: "one"})
    tx = engine.begin()
    engine.put(tx, 1, "uno")
    engine.commit(tx)
    puts = [e for e in engine.wal.entries if e.op == "PUT" and e.after == "uno"]
    assert len(puts) == 1
    assert puts[0].before == "one"


def test_inactive_transaction_raises():
    engine = DatabaseEngine()
    tx = engine.begin()
    engine.commit(tx)
    with pytest.raises(ValueError):
        engine.put(tx, 1, "x")
    with pytest.raises(ValueError):
        engine.commit(tx)
    with pytest.raises(ValueError):
        engine.abort(9999)


def test_put_type_validation():
    engine = DatabaseEngine()
    tx = engine.begin()
    with pytest.raises(TypeError):
        engine.put(tx, "not-an-int", "x")
    with pytest.raises(TypeError):
        engine.put(tx, 1, 42)
    engine.abort(tx)


def test_many_records_span_multiple_pages():
    engine = _engine_with({k: f"record-{k}" for k in range(1, 81)})
    assert engine.stats()["pages"]["heap_pages"] > 1
    for key in range(1, 81):
        assert engine.get(key) == f"record-{key}"
    report = engine.crash_and_recover()
    assert report.recovered_keys == list(range(1, 81))
