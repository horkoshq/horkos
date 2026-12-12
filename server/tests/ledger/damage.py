"""Damage a ledger on purpose, as a failing disk could: zero one leaf page of the events table,
found from its root page, so the test knows exactly which seqs are lost on any SQLite build.

Source, checked 12 Dec 2026: https://www.sqlite.org/fileformat2.html#b_tree_pages. A table
interior page starts with 0x05; its header holds the cell count at offset 3 and the right-most
child at 8; each cell is a 4-byte child page number then a varint, the largest rowid under it.
"""

import sqlite3
from pathlib import Path

INTERIOR_TABLE = 0x05
LEAF_TABLE = 0x0D


def _varint(data: bytes, offset: int) -> int:
    value = 0
    for index in range(9):
        byte = data[offset + index]
        if index == 8:
            return (value << 8) | byte
        value = (value << 7) | (byte & 0x7F)
        if byte < 0x80:
            return value
    raise AssertionError("a varint has at most 9 bytes")


def zero_a_leaf(path: Path) -> tuple[int, int]:
    """Zero the middle leaf of the events table in the closed ledger at `path`. Returns the
    first and last seq that were on it."""
    connection = sqlite3.connect(path)
    try:
        root: tuple[int] = connection.execute(
            "SELECT rootpage FROM sqlite_schema WHERE name = 'events'"
        ).fetchone()
        size: tuple[int] = connection.execute("PRAGMA page_size").fetchone()
    finally:
        connection.close()
    data = bytearray(path.read_bytes())
    start = (root[0] - 1) * size[0]
    page = bytes(data[start : start + size[0]])
    assert page[0] == INTERIOR_TABLE, "the events table needs more than one page"
    cells = int.from_bytes(page[3:5], "big")
    middle = cells // 2
    keys: list[int] = []
    children: list[int] = []
    for index in range(cells):
        cell = int.from_bytes(page[12 + 2 * index : 14 + 2 * index], "big")
        children.append(int.from_bytes(page[cell : cell + 4], "big"))
        keys.append(_varint(page, cell + 4))
    offset = (children[middle] - 1) * size[0]
    assert data[offset] == LEAF_TABLE, "the events table needs exactly two levels of pages"
    data[offset : offset + size[0]] = bytes(size[0])
    path.write_bytes(bytes(data))
    return keys[middle - 1] + 1 if middle else 1, keys[middle]
