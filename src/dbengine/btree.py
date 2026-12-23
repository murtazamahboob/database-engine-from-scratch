"""B+ tree index from scratch over integer keys.

Leaves hold ``(key, value)`` pairs and are linked left-to-right for range
scans. Internal nodes hold separator keys only, where ``keys[i]`` is the
first key stored in ``children[i + 1]``. Deletes are tombstones (the slot
keeps its key so separators stay valid) and :meth:`BPlusTree.compact`
rebuilds the tree without them — the same tombstone-plus-compaction
pattern real storage engines use.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional

DELETED = object()  # tombstone marker stored in place of a value


@dataclass
class _Leaf:
    keys: list[int] = field(default_factory=list)
    values: list[Any] = field(default_factory=list)
    next_leaf: Optional["_Leaf"] = None
    is_leaf: bool = True


@dataclass
class _Internal:
    keys: list[int] = field(default_factory=list)
    children: list[Any] = field(default_factory=list)
    is_leaf: bool = False


class BPlusTree:
    """A B+ tree mapping ``int`` keys to arbitrary values."""

    def __init__(self, max_keys: int = 4) -> None:
        if max_keys < 3:
            raise ValueError("max_keys must be at least 3")
        self.max_keys = max_keys
        self._root: Any = _Leaf()

    # -- lookup ---------------------------------------------------------
    def _find_leaf(self, key: int) -> _Leaf:
        node = self._root
        while not node.is_leaf:
            idx = bisect.bisect_right(node.keys, key)
            node = node.children[idx]
        return node

    def get(self, key: int) -> Any:
        """Return the value for ``key``, or ``None`` if absent/deleted."""
        leaf = self._find_leaf(key)
        idx = bisect.bisect_left(leaf.keys, key)
        if idx < len(leaf.keys) and leaf.keys[idx] == key:
            value = leaf.values[idx]
            return None if value is DELETED else value
        return None

    def __contains__(self, key: int) -> bool:
        return self.get(key) is not None

    # -- insert ---------------------------------------------------------
    def insert(self, key: int, value: Any) -> None:
        split = self._insert(self._root, key, value)
        if split is not None:
            promoted, new_node = split
            self._root = _Internal(keys=[promoted], children=[self._root, new_node])

    def _insert(self, node: Any, key: int, value: Any) -> Optional[tuple[int, Any]]:
        if node.is_leaf:
            idx = bisect.bisect_left(node.keys, key)
            if idx < len(node.keys) and node.keys[idx] == key:
                node.values[idx] = value
                return None
            node.keys.insert(idx, key)
            node.values.insert(idx, value)
            if len(node.keys) <= self.max_keys:
                return None
            mid = (len(node.keys) + 1) // 2
            new_leaf = _Leaf(
                keys=node.keys[mid:],
                values=node.values[mid:],
                next_leaf=node.next_leaf,
            )
            node.keys = node.keys[:mid]
            node.values = node.values[:mid]
            node.next_leaf = new_leaf
            return (new_leaf.keys[0], new_leaf)

        idx = bisect.bisect_right(node.keys, key)
        split = self._insert(node.children[idx], key, value)
        if split is None:
            return None
        promoted, new_child = split
        node.keys.insert(idx, promoted)
        node.children.insert(idx + 1, new_child)
        if len(node.keys) <= self.max_keys:
            return None
        mid = len(node.keys) // 2
        promoted_up = node.keys[mid]
        new_internal = _Internal(
            keys=node.keys[mid + 1 :],
            children=node.children[mid + 1 :],
        )
        node.keys = node.keys[:mid]
        node.children = node.children[: mid + 1]
        return (promoted_up, new_internal)

    # -- delete / compaction --------------------------------------------
    def delete(self, key: int) -> bool:
        """Tombstone ``key``. Returns True if a live entry was deleted."""
        leaf = self._find_leaf(key)
        idx = bisect.bisect_left(leaf.keys, key)
        if idx < len(leaf.keys) and leaf.keys[idx] == key:
            if leaf.values[idx] is DELETED:
                return False
            leaf.values[idx] = DELETED
            return True
        return False

    def compact(self) -> None:
        """Rebuild the tree keeping only live entries (drops tombstones)."""
        live = list(self.items())
        self._root = _Leaf()
        for key, value in live:
            self.insert(key, value)

    # -- scans ----------------------------------------------------------
    def items(self) -> Iterator[tuple[int, Any]]:
        node = self._root
        while not node.is_leaf:
            node = node.children[0]
        while node is not None:
            for key, value in zip(node.keys, node.values):
                if value is not DELETED:
                    yield key, value
            node = node.next_leaf

    def range_scan(self, lo: int, hi: int) -> list[tuple[int, Any]]:
        """All live ``(key, value)`` pairs with ``lo <= key <= hi``, in order."""
        if lo > hi:
            return []
        leaf = self._find_leaf(lo)
        out: list[tuple[int, Any]] = []
        node: Optional[_Leaf] = leaf
        while node is not None:
            for key, value in zip(node.keys, node.values):
                if key > hi:
                    return out
                if key >= lo and value is not DELETED:
                    out.append((key, value))
            node = node.next_leaf
        return out

    # -- statistics -----------------------------------------------------
    def stats(self) -> dict[str, int]:
        height = 1
        node = self._root
        while not node.is_leaf:
            height += 1
            node = node.children[0]

        leaves = internals = live = tombstones = 0
        stack = [self._root]
        while stack:
            current = stack.pop()
            if current.is_leaf:
                leaves += 1
                for value in current.values:
                    if value is DELETED:
                        tombstones += 1
                    else:
                        live += 1
            else:
                internals += 1
                stack.extend(current.children)
        return {
            "height": height,
            "leaf_nodes": leaves,
            "internal_nodes": internals,
            "live_keys": live,
            "tombstones": tombstones,
        }
