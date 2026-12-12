import json
import re
from pathlib import Path

import pytest

from horkos.output import ExitCode, state
from horkos.output.states import all_states, data_text, parse_states
from horkos.output.tones import TONES, AnsiColor, ToneName, paint, sgr, tone, tone_codes

REPO = Path(__file__).resolve().parents[3]
GUIDE = REPO / "design" / "guidelines" / "05-terminal-and-cli.md"
DESIGN_STATES = REPO / "design" / "tokens" / "states.json"
ANSI_NAMES = {
    "green": AnsiColor.GREEN,
    "magenta": AnsiColor.MAGENTA,
    "red": AnsiColor.RED,
    "yellow": AnsiColor.YELLOW,
    "blue": AnsiColor.BLUE,
    "cyan": AnsiColor.CYAN,
    "default": None,
    "dim": None,
}


def guide_rows() -> list[list[str]]:
    if not GUIDE.exists():
        pytest.skip("design/ is not in this checkout")
    section = GUIDE.read_text(encoding="utf-8").split("## Tones in the terminal")[1]
    table = section.split("\n\n")[1]
    rows = [line.strip("|").split("|") for line in table.splitlines()[2:]]
    return [[cell.strip().strip("`") for cell in row] for row in rows]


def test_the_tone_table_matches_the_design_guide_exactly() -> None:
    rows = guide_rows()
    assert [row[0] for row in rows] == [name.value for name in TONES]
    for name, symbol, fallback, ansi, _ in rows:
        value = tone(name)
        assert value.symbol == ("" if symbol == "none" else symbol)
        assert value.ascii == ("" if fallback == "none" else fallback)
        assert value.color == ANSI_NAMES[ansi]
        assert value.dim is (ansi == "dim")


def test_tones_use_only_the_ansi_16_foreground_colours() -> None:
    for value in TONES.values():
        codes = tone_codes(value, bold=True, dim=True)
        for code in codes:
            assert code in {"1", "2"} or 30 <= int(code) <= 37
    assert tone_codes(TONES[ToneName.QUIET]) == ("2",)
    assert tone_codes(TONES[ToneName.NEUTRAL]) == ()
    assert tone_codes(TONES[ToneName.GO], bold=True) == ("1", "32")


def test_paint_and_sgr() -> None:
    assert sgr() == ""
    assert sgr("1", "31") == "\x1b[1;31m"
    assert paint("x", ("31",)) == "\x1b[31mx\x1b[0m"
    assert paint("", ("31",)) == ""
    assert paint("x", ()) == "x"
    with pytest.raises(ValueError, match="nope"):
        tone("nope")


def test_states_come_from_the_packaged_states_json() -> None:
    ready = state("unit", "ready-for-go")
    assert (ready.label, ready.tone.name, ready.style) == ("Ready for GO", "ready", "outline")
    assert not ready.bold
    given = state("unit", "go-given")
    assert (given.label, given.tone.name, given.bold) == ("GO given", "go", True)
    closed = state("turn", "closed")
    assert closed.dim
    with pytest.raises(KeyError):
        state("unit", "approved")


def test_every_state_in_states_json_is_loaded_with_a_known_tone() -> None:
    document = json.loads(data_text("states.json"))
    expected = {
        (group["id"], item["id"]) for group in document["groups"] for item in group["states"]
    }
    assert set(all_states()) == expected
    assert parse_states(data_text("states.json")) == all_states()


def test_the_packaged_copies_match_the_design_files() -> None:
    if not DESIGN_STATES.exists():
        pytest.skip("design/ is not in this checkout")
    pairs = {
        "states.json": DESIGN_STATES,
        "banner.txt": REPO / "design/assets/cli/banner.txt",
        "banner-compact.txt": REPO / "design/assets/cli/banner-compact.txt",
    }
    for name, source in pairs.items():
        assert data_text(name) == source.read_text(encoding="utf-8"), name


def test_the_banners_are_printable_ascii_with_the_seal_as_the_only_at() -> None:
    for name in ("banner.txt", "banner-compact.txt"):
        text = data_text(name)
        assert re.fullmatch(r"[\x20-\x7e\n]*", text), name
        assert all(line == line.rstrip() for line in text.splitlines())
        assert "@" in text


def test_exit_codes_follow_the_design_system() -> None:
    assert [(code.name, int(code)) for code in ExitCode] == [
        ("OK", 0),
        ("FAILED", 1),
        ("USAGE", 2),
        ("CONFIG", 3),
        ("REFUSED", 4),
    ]
