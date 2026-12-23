import random

import pytest

from dbengine.btree import BPlusTree


def test_insert_and_get():
    tree = BPlusTree(max_keys=4)
    tree.insert(10, "ten")
    tree.insert(5, "five")
    assert tree.get(10) == "ten"
    assert tree.get(5) == "five"
    assert tree.get(7) is None
    assert 10 in tree and 7 not in tree


def test_insert_replaces_existing_key():
    tree = BPlusTree(max_keys=4)
    tree.insert(1, "old")
    tree.insert(1, "new")
    assert tree.get(1) == "new"
    assert tree.stats()["live_keys"] == 1


def test_range_scan_inclusive_and_ordered():
    tree = BPlusTree(max_keys=4)
    for key in [9, 1, 5, 3, 7, 11, 13]:
        tree.insert(key, f"v{key}")
    assert tree.range_scan(3, 9) == [(3, "v3"), (5, "v5"), (7, "v7"), (9, "v9")]
    assert tree.range_scan(9, 3) == []
    assert tree.range_scan(100, 200) == []


def test_matches_sorted_dict_oracle_on_seeded_keys():
    rng = random.Random(42)
    keys = list(range(1, 201))
    rng.shuffle(keys)
    tree = BPlusTree(max_keys=4)
    oracle = {}
    for key in keys:
        tree.insert(key, f"v{key}")
        oracle[key] = f"v{key}"
    assert list(tree.items()) == sorted(oracle.items())
    for key in range(1, 201):
        assert tree.get(key) == oracle[key]
    assert tree.range_scan(50, 59) == [(k, oracle[k]) for k in range(50, 60)]


def test_splits_grow_height():
    tree = BPlusTree(max_keys=4)
    for key in range(1, 101):
        tree.insert(key, key)
    stats = tree.stats()
    assert stats["height"] >= 3
    assert stats["live_keys"] == 100
    assert stats["leaf_nodes"] > 1
    assert stats["internal_nodes"] >= 1


def test_delete_tombstones_and_compact():
    tree = BPlusTree(max_keys=4)
    for key in range(1, 21):
        tree.insert(key, f"v{key}")
    assert tree.delete(5) is True
    assert tree.delete(5) is False
    assert tree.delete(999) is False
    assert tree.get(5) is None
    assert tree.stats()["tombstones"] == 1
    assert (5, "v5") not in list(tree.items())
    tree.compact()
    assert tree.stats()["tombstones"] == 0
    assert tree.stats()["live_keys"] == 19
    assert tree.get(6) == "v6"


def test_reinsert_after_delete():
    tree = BPlusTree(max_keys=4)
    tree.insert(3, "a")
    tree.delete(3)
    tree.insert(3, "b")
    assert tree.get(3) == "b"
    assert tree.stats()["tombstones"] == 0


def test_invalid_max_keys():
    with pytest.raises(ValueError):
        BPlusTree(max_keys=2)
