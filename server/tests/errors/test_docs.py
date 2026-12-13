"""The errors page and the log events page, written from the catalogue and the registry."""

import runpy
import sys
from pathlib import Path

import pytest

from horkos.errors import CATALOGUE, docs
from horkos.errors.entry import entry as make_entry
from horkos.logs import EVENTS

REPOSITORY = Path(__file__).resolve().parents[3]


def test_the_committed_pages_are_what_the_code_writes() -> None:
    """`horkos check generated` checks this too; here it fails with the test that broke it."""
    errors = (REPOSITORY / docs.ERRORS).read_text(encoding="utf-8")
    events = (REPOSITORY / docs.EVENTS_PAGE).read_text(encoding="utf-8")
    assert errors == docs.errors_page(), "run: uv run --project server python -m horkos.errors.docs"
    assert events == docs.events_page()


def test_every_code_has_its_section_at_its_anchor() -> None:
    page = docs.errors_page()
    for entry in CATALOGUE.values():
        assert f"### `{entry.code}` {{#{entry.anchor}}}" in page
    assert "\n\n\n" not in page
    assert "This is a Horkos bug" in page
    assert "## Configuration {#config}" in page


def test_every_event_and_level_is_in_its_table() -> None:
    page = docs.events_page()
    for name, found in EVENTS.items():
        assert f"| `{name}` | {found.level or 'any'} | {found.area} |" in page


def test_text_can_start_no_tag_link_or_emphasis() -> None:
    assert docs.text("set HORKOS_SECRET_<NAME> & *x* [y]") == (
        "set HORKOS\\_SECRET\\_&lt;NAME> &amp; \\*x\\* \\[y\\]"
    )
    assert docs.text("keep `duration_s` as code") == "keep `duration_s` as code"
    assert (
        docs.text(f"report it at {docs.REPORT}, please") == f"report it at <{docs.REPORT}>, please"
    )


def test_a_new_area_needs_a_heading(monkeypatch: pytest.MonkeyPatch) -> None:
    # A copy without logs: delitem would put it back last, and change the page's order.
    monkeypatch.setattr(docs, "AREAS", {k: v for k, v in docs.AREAS.items() if k != "logs"})
    with pytest.raises(ValueError, match="Give each area a heading in AREAS: \\['logs'\\]"):
        docs.errors_page()


def test_main_writes_both_pages_with_lf(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    docs.main(tmp_path)
    assert (tmp_path / docs.ERRORS).read_bytes() == docs.errors_page().encode()
    assert b"\r\n" not in (tmp_path / docs.EVENTS_PAGE).read_bytes()
    assert capsys.readouterr().out == (
        "Wrote docs/reference/errors.md and docs/reference/log-events.md.\n"
    )


def test_a_reserved_code_names_the_unit_that_raises_it() -> None:
    causes, fixes = ("A cause.",), ("a fix.",)
    _, reserved = make_entry("engines.later", "Later", "It comes later.", causes, fixes,
                             reserved_for="P2.1-1")  # fmt: skip
    assert "Reserved: unit P2.1-1 raises it." in docs.section(reserved)


def test_run_as_a_module_it_writes_both_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["docs", str(tmp_path)])
    runpy.run_path(docs.__file__, run_name="__main__")
    assert (tmp_path / docs.ERRORS).read_text(encoding="utf-8") == docs.errors_page()
    assert (tmp_path / docs.EVENTS_PAGE).read_text(encoding="utf-8") == docs.events_page()
    assert capsys.readouterr().out.startswith("Wrote docs/reference/errors.md and ")
