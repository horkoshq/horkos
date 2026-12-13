"""Acme Platform's files: the text templates in content/ and the binary files made in code.

Every byte the sample repo stores comes from this package, never from the disk around it, so the
blobs are the same everywhere. content/ mirrors the project's tree with two naming rules, which
keep the horkos repository's own tools off the templates:

- Every template ends in `.tmpl`, so Ruff, Pyright, pytest and coverage never take Acme's Python
  for horkos code, and no YAML or shell check takes the rest for ours.
- A name starting with `dot-` starts with a dot in the sample repo: `dot-gitattributes.tmpl` is
  `.gitattributes`. A real `.gitattributes` here would apply to the horkos files around it.

The binaries are built byte by byte: a PNG logo and a seed data blob from a fixed pattern.
"""

import struct
import zlib
from importlib.resources import files
from importlib.resources.abc import Traversable

TEMPLATE_SUFFIX = ".tmpl"
DOT_PREFIX = "dot-"

EXECUTABLE = frozenset({"scripts/deploy.sh"})
"""Files stored with mode 100755. The builder sets the mode with `git update-index --chmod=+x`,
which works the same on Windows, where files on disk have no executable bit."""

LOGO = "assets/logo.png"
SEED = "assets/seed.bin"

ACME_BLUE = (0x1F, 0x5F, 0xBF)
"""The logo's colour on main. The binary situations change it and nothing else."""


def _repo_name(name: str) -> str:
    return "." + name.removeprefix(DOT_PREFIX) if name.startswith(DOT_PREFIX) else name


def read_tree(folder: Traversable, prefix: str = "") -> dict[str, bytes]:
    """Every file under `folder`, by its path in the sample repo, as LF bytes."""
    found: dict[str, bytes] = {}
    # Sorted by name: the order of a folder listing differs between filesystems.
    for entry in sorted(folder.iterdir(), key=lambda each: each.name):
        path = prefix + _repo_name(entry.name)
        if entry.is_dir():
            found |= read_tree(entry, path + "/")
        else:
            # A checkout made with core.autocrlf=true could hold CRLF despite .gitattributes:
            # stored as it is, it would change every text blob's hash.
            text = entry.read_bytes().replace(b"\r\n", b"\n")
            found[path.removesuffix(TEMPLATE_SUFFIX)] = text
    return found


def templates() -> dict[str, bytes]:
    """Every text file of the first commit, by its path in the sample repo: UTF-8, with LF."""
    return read_tree(files("horkos.sample") / "content")


def initial_files() -> dict[str, bytes]:
    """The whole first commit: the templates, the logo and the seed data."""
    return templates() | {LOGO: logo_png(ACME_BLUE), SEED: seed_data()}


def _chunk(kind: bytes, data: bytes) -> bytes:
    """One PNG chunk: its length, type, data and the CRC-32 of type and data."""
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _zlib_stored(data: bytes) -> bytes:
    """`data` as a zlib stream of stored, uncompressed blocks.

    zlib.compress would do, but its bytes depend on the zlib build: CPython may link zlib or
    zlib-ng, which compress the same data differently, and the logo's hash would differ between
    systems. Stored blocks have one encoding. Source: RFC 1950 and RFC 1951, section 3.2.4.
    """
    blocks = bytearray(b"\x78\x01")  # Deflate with a 32K window, no preset dictionary.
    size = 0xFFFF
    for start in range(0, len(data), size):
        block = data[start : start + size]
        final = 1 if start + size >= len(data) else 0
        blocks += bytes([final]) + struct.pack("<HH", len(block), len(block) ^ 0xFFFF) + block
    return bytes(blocks) + struct.pack(">I", zlib.adler32(data))


def logo_png(colour: tuple[int, int, int], size: int = 16) -> bytes:
    """A `size` by `size` RGB PNG: a `colour` square on white with a white bar across it.

    Source for the format: the PNG specification, third edition, https://www.w3.org/TR/png-3/
    """
    white = bytes((0xFF, 0xFF, 0xFF))
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # Each row starts with its filter type: 0, none.
        for x in range(size):
            inside = 2 <= x < size - 2 and 2 <= y < size - 2 and not size // 2 - 1 <= y <= size // 2
            rows += bytes(colour) if inside else white
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB, no interlace.
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", _zlib_stored(bytes(rows)))
        + _chunk(b"IEND", b"")
    )


def seed_data(length: int = 2048) -> bytes:
    """The seed data: a fixed pattern of bytes, with NUL bytes in it, so git sees it as binary
    even without .gitattributes."""
    return bytes((index * 37 + 11) % 251 for index in range(length))
