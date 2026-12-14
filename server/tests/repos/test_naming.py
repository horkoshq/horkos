"""naming: the id and path horkos repos add writes for a clone."""

from pathlib import Path

from horkos.repos.naming import suggest_id, written_path


def test_suggest_id_and_written_path(tmp_path: Path) -> None:
    """An id from the folder's name, made unique; a path from ~ when it's in home."""
    assert suggest_id(Path("/src/Acme Commerce"), ()) == "acme-commerce"
    assert suggest_id(Path("/src/acme"), ("acme", "acme-2")) == "acme-3"
    assert suggest_id(Path("/src/2024"), ()) == "repo"
    assert written_path(tmp_path / "a" / "b", tmp_path) == "~/a/b"
    assert written_path(Path("/srv/acme").absolute(), tmp_path) == str(Path("/srv/acme").absolute())
