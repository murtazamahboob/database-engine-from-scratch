import pytest

from dbengine.pages import BufferPool, DiskImage, Page


def test_page_insert_read_update_delete():
    page = Page(page_id=0)
    slot = page.insert_record(1, "alpha")
    assert slot == 0
    assert page.read_record(0) == [1, "alpha"]
    assert page.update_record(0, 1, "beta") is True
    assert page.read_record(0) == [1, "beta"]
    page.delete_record(0)
    assert page.read_record(0) is None
    assert page.live_count() == 0


def test_page_reuses_free_slot():
    page = Page(page_id=0)
    page.insert_record(1, "a")
    page.insert_record(2, "b")
    page.delete_record(0)
    assert page.insert_record(3, "c") == 0
    assert page.read_record(0) == [3, "c"]


def test_page_full_returns_none():
    page = Page(page_id=0)
    inserted = 0
    while page.insert_record(inserted, "x" * 40) is not None:
        inserted += 1
        assert inserted < 100  # must fill up well before this
    assert inserted >= 5
    assert page.live_count() == inserted


def test_page_serialize_roundtrip():
    page = Page(page_id=7)
    page.insert_record(3, "gamma")
    page.insert_record(4, "delta")
    page.delete_record(0)
    clone = Page.deserialize(page.serialize())
    assert clone.page_id == 7
    assert clone.records == page.records


def test_buffer_pool_hit_and_miss():
    pool = BufferPool(DiskImage(), capacity=2)
    pool.fetch(0)
    pool.fetch(0)
    assert pool.misses == 1
    assert pool.hits == 1


def test_buffer_pool_lru_eviction_order():
    pool = BufferPool(DiskImage(), capacity=2)
    pool.fetch(0)
    pool.fetch(1)
    pool.fetch(0)  # 0 becomes most-recently used; 1 is now LRU
    pool.fetch(2)  # evicts 1
    assert pool.evictions == 1
    hits_before = pool.hits
    pool.fetch(0)
    assert pool.hits == hits_before + 1  # 0 survived
    misses_before = pool.misses
    pool.fetch(1)
    assert pool.misses == misses_before + 1  # 1 was evicted


def test_buffer_pool_dirty_writeback_on_eviction_and_flush():
    disk = DiskImage()
    pool = BufferPool(disk, capacity=1)
    page = pool.fetch(0)
    page.insert_record(1, "alpha")
    pool.mark_dirty(0)
    pool.fetch(1)  # evicts dirty page 0 -> writeback
    assert pool.writebacks == 1
    assert disk.read(0) is not None
    reloaded = pool.fetch(0)
    assert reloaded.read_record(0) == [1, "alpha"]
    reloaded.update_record(0, 1, "beta")
    pool.mark_dirty(0)
    pool.flush()
    assert Page.deserialize(disk.read(0)).read_record(0) == [1, "beta"]


def test_buffer_pool_invalid_capacity():
    with pytest.raises(ValueError):
        BufferPool(DiskImage(), capacity=0)
