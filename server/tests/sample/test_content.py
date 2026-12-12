"""Acme Platform's files: the templates, the PNG and the seed data."""

import struct
import zlib
from pathlib import Path

import pytest

from horkos.sample.content import (
    ACME_BLUE,
    EXECUTABLE,
    LOGO,
    SEED,
    initial_files,
    logo_png,
    read_tree,
    seed_data,
    templates,
)


def test_templates_are_utf8_with_lf_and_end_with_a_line_break() -> None:
    for path, content in templates().items():
        assert b"\r" not in content, path
        assert content.endswith(b"\n"), path
        content.decode("utf-8")


def test_template_names_become_the_sample_repo_s_paths() -> None:
    paths = set(templates())
    assert {".gitattributes", ".github/workflows/ci.yml", "api/app.py", "README.md"} <= paths
    assert not [path for path in paths if path.endswith(".tmpl") or "dot-" in path]
    assert paths >= EXECUTABLE


def test_the_project_has_its_sensitive_and_binary_files() -> None:
    files = initial_files()
    assert any(path.startswith("migrations/") for path in files)
    assert {"infra/terraform/network/main.tf", "infra/terraform/service/main.tf"} <= set(files)
    assert files[LOGO] == logo_png(ACME_BLUE)
    assert files[SEED] == seed_data()


def test_read_tree_stores_crlf_as_lf(tmp_path: Path) -> None:
    (tmp_path / "dot-github").mkdir()
    (tmp_path / "dot-github" / "ci.yml.tmpl").write_bytes(b"a: 1\r\nb: 2\r\n")
    assert read_tree(tmp_path) == {".github/ci.yml": b"a: 1\nb: 2\n"}


def chunks(png: bytes) -> list[tuple[bytes, bytes]]:
    """Each chunk's type and data, after checking its CRC."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    found: list[tuple[bytes, bytes]] = []
    offset = 8
    while offset < len(png):
        (length,) = struct.unpack(">I", png[offset : offset + 4])
        kind = png[offset + 4 : offset + 8]
        data = png[offset + 8 : offset + 8 + length]
        (crc,) = struct.unpack(">I", png[offset + 8 + length : offset + 12 + length])
        assert crc == zlib.crc32(kind + data)
        found.append((kind, data))
        offset += 12 + length
    return found


@pytest.mark.parametrize("size", [16, 200])
def test_the_logo_is_a_valid_png(size: int) -> None:
    # 200 pixels make more than 65,535 bytes of pixel data: two stored deflate blocks.
    found = chunks(logo_png(ACME_BLUE, size))
    assert [kind for kind, _ in found] == [b"IHDR", b"IDAT", b"IEND"]
    assert struct.unpack(">II", found[0][1][:8]) == (size, size)
    pixels = zlib.decompress(found[1][1])
    assert len(pixels) == size * (1 + 3 * size)
    row, column = 2, 2  # The first pixel of the coloured square.
    start = row * (1 + 3 * size) + 1 + 3 * column
    assert pixels[start : start + 3] == bytes(ACME_BLUE)


def test_another_colour_changes_the_logo_s_bytes_only() -> None:
    assert logo_png(ACME_BLUE) != logo_png((0, 0, 0))
    assert len(logo_png(ACME_BLUE)) == len(logo_png((0, 0, 0)))


def test_the_seed_data_is_binary_to_git() -> None:
    assert b"\0" in seed_data()[:8000]
    assert seed_data() == seed_data()
