#!/usr/bin/env python3
"""Check the architecture decision records (ADRs) in docs/adr/.

    uv run --no-project python scripts/adr_check.py [--adr-dir DIR]

`just check-adrs` runs it, so `just check` and the Docs workflow do too. It reads only text files
and needs only the standard library. Every file in the folder except index.md and template.md is
an ADR, and the check fails unless:

- its name is NNNN-slug.md, numbers are unique and run from 0001 with no gap;
- its front matter has a title "ADR-NNNN: ...", a description, a status from the allowed set, a
  date and, if given, a decided date no later than the date;
- its heading repeats the title, and the line under it states the status and dates as the front
  matter does, so the page shows them;
- "Superseded by ADR-NNNN" names another ADR that exists and says "Supersedes" this one;
- the index table has its row, and docs/adr/.nav.yml lists it, by name or with the ADR glob.

Each problem prints as `error:` and `fix:` lines. Exit codes: 0 every ADR passes, 1 a problem.
See docs/adr/index.md.
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADR_DIR = ROOT / "docs" / "adr"
NOT_ADRS = frozenset({"index.md", "template.md"})
NAME = re.compile(r"^(?P<number>\d{4})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
STATUS = re.compile(r"^(?:Proposed|Accepted|Deprecated|Superseded by ADR-(?P<by>\d{4}))$")
STATUSES = "Proposed, Accepted, Deprecated, or Superseded by ADR-NNNN"
# The entry in docs/adr/.nav.yml that lists every ADR without naming it.
NAV_GLOB = '"[0-9][0-9][0-9][0-9]-*.md"'
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass
class Adr:
    path: Path
    number: str
    meta: dict[str, str]
    lines: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def short_title(self) -> str:
        return self.meta.get("title", "").removeprefix(f"ADR-{self.number}: ")


@dataclass(frozen=True)
class Problem:
    where: str
    error: str
    fix: str

    def __str__(self) -> str:
        return f"error: {self.where}: {self.error}\nfix: {self.fix}"


def front_matter(lines: list[str]) -> tuple[dict[str, str], int] | None:
    """The `key: value` pairs between the opening and closing `---`, and the line after them."""
    if not lines or lines[0].strip() != "---":
        return None
    meta: dict[str, str] = {}
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return meta, index + 1
        key, colon, value = line.partition(":")
        if colon and key.strip() and not key.startswith((" ", "#")):
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            meta[key.strip()] = value
    return None


def show_date(text: str) -> str:
    """2026-12-11 as the voice guide writes dates: 11 Dec 2026."""
    day = datetime.date.fromisoformat(text)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def parse_date(text: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(text) if re.fullmatch(r"\d{4}-\d\d-\d\d", text) else None
    except ValueError:
        return None


def status_text(adr: Adr, adrs: dict[str, Adr]) -> str:
    """The status as the page shows it: a superseded ADR links its successor."""
    status = adr.meta["status"]
    match = STATUS.match(status)
    by = match["by"] if match else None
    if by and by in adrs:
        return f"Superseded by [ADR-{by}]({adrs[by].name})"
    return status


def status_line(adr: Adr, adrs: dict[str, Adr]) -> str:
    line = f"**Status:** {status_text(adr, adrs)}. **Date:** {show_date(adr.meta['date'])}."
    if adr.meta.get("decided"):
        line += f" **Decided:** {show_date(adr.meta['decided'])}."
    return line


def index_row(adr: Adr) -> str:
    date = show_date(adr.meta["date"])
    status = adr.meta["status"]
    return f"| [{adr.number}]({adr.name}) | {adr.short_title} | {status} | {date} |"


def read_adrs(adr_dir: Path, problems: list[Problem]) -> list[Adr]:
    adrs: list[Adr] = []
    for path in sorted(adr_dir.glob("*.md")):
        if path.name in NOT_ADRS:
            continue
        match = NAME.match(path.name)
        if not match:
            problems.append(
                Problem(
                    path.name,
                    "the name is not NNNN-slug.md.",
                    "rename it to the next free number and a lowercase slug, such as "
                    "0007-short-title.md.",
                )
            )
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        parsed = front_matter(lines)
        if parsed is None:
            problems.append(
                Problem(
                    path.name,
                    "it has no front matter.",
                    "start it with the front matter block from template.md, between two --- lines.",
                )
            )
            continue
        meta, body = parsed
        adrs.append(Adr(path, match["number"], meta, lines[body:]))
    return adrs


def check_numbers(adrs: list[Adr], problems: list[Problem]) -> None:
    seen: dict[str, Adr] = {}
    for adr in adrs:
        if adr.number in seen:
            problems.append(
                Problem(
                    adr.name,
                    f"it has the same number as {seen[adr.number].name}.",
                    f"give the newer one the next free number, {len(adrs):04d} or above, and "
                    "change its title to match.",
                )
            )
        seen.setdefault(adr.number, adr)
    numbers = sorted(int(number) for number in seen)
    for expected, number in enumerate(numbers, start=1):
        if number != expected:
            problems.append(
                Problem(
                    f"{seen[f'{number:04d}'].name}",
                    f"there is no ADR {expected:04d}, so the numbers have a gap.",
                    f"number ADRs one after another from 0001: rename it to {expected:04d}-..., "
                    "or restore the missing one.",
                )
            )
            return


def check_meta(adr: Adr, adrs: dict[str, Adr], problems: list[Problem]) -> bool:
    """Check the front matter. False when it is too broken to check the rest of the file."""
    meta, start = adr.meta, len(problems)
    for key in ("title", "description", "status", "date"):
        if not meta.get(key):
            problems.append(
                Problem(
                    adr.name, f"the front matter has no {key}.", f"add `{key}:` as in template.md."
                )
            )
    if meta.get("title") and not meta["title"].startswith(f"ADR-{adr.number}: "):
        problems.append(
            Problem(
                adr.name,
                f'the title "{meta["title"]}" does not start with "ADR-{adr.number}: ".',
                f'write the title as "ADR-{adr.number}: <what was decided>".',
            )
        )
    for key in ("date", "decided"):
        if meta.get(key) and parse_date(meta[key]) is None:
            problems.append(
                Problem(
                    adr.name, f'{key} "{meta[key]}" is not a date.', f"write {key} as YYYY-MM-DD."
                )
            )
    date, decided = parse_date(meta.get("date", "")), parse_date(meta.get("decided", ""))
    if date and decided and decided > date:
        problems.append(
            Problem(
                adr.name,
                "decided is later than date.",
                "set decided to the day the decision was made, on or before date, or remove it.",
            )
        )
    status = STATUS.match(meta.get("status", ""))
    if meta.get("status") and not status:
        problems.append(
            Problem(
                adr.name,
                f'the status "{meta["status"]}" is not allowed.',
                f"use one of: {STATUSES}.",
            )
        )
    elif status and status["by"]:
        successor = adrs.get(status["by"])
        if successor is None or successor is adr:
            problems.append(
                Problem(
                    adr.name,
                    f"it is superseded by ADR-{status['by']}, which is not another ADR here.",
                    "name the number of the ADR that replaces it.",
                )
            )
        elif f"Supersedes [ADR-{adr.number}]({adr.name})" not in "\n".join(successor.lines):
            problems.append(
                Problem(
                    successor.name,
                    f"it supersedes ADR-{adr.number} but does not say so.",
                    f"add this line under Links: Supersedes [ADR-{adr.number}]({adr.name}).",
                )
            )
    return len(problems) == start


def check_body(adr: Adr, adrs: dict[str, Adr], problems: list[Problem]) -> None:
    lines = [line for line in adr.lines if line.strip()]
    heading = f"# {adr.meta['title']}"
    if not lines or lines[0] != heading:
        problems.append(
            Problem(
                adr.name,
                "the first heading is not the title.",
                f"make the first line after the front matter: {heading}",
            )
        )
        return
    expected = status_line(adr, adrs)
    if len(lines) < 2 or lines[1] != expected:
        problems.append(
            Problem(
                adr.name,
                "the line under the heading does not match the front matter.",
                f"make it read: {expected}",
            )
        )


def check_index(adr_dir: Path, adrs: list[Adr], problems: list[Problem]) -> None:
    index = adr_dir / "index.md"
    rows = index.read_text(encoding="utf-8").splitlines() if index.is_file() else []
    for adr in adrs:
        expected = index_row(adr)
        if expected in rows:
            continue
        listed = any(f"]({adr.name})" in row for row in rows if row.startswith("|"))
        problems.append(
            Problem(
                "index.md",
                f"the row for {adr.name} {'does not match it' if listed else 'is missing'}.",
                f"{'make the row read' if listed else 'add this row to the table'}: {expected}",
            )
        )


def check_nav(adr_dir: Path, adrs: list[Adr], problems: list[Problem]) -> None:
    nav = adr_dir / ".nav.yml"
    text = nav.read_text(encoding="utf-8") if nav.is_file() else ""
    entries = [line.split("#", 1)[0].strip() for line in text.splitlines()]
    if f"- {NAV_GLOB}" in entries:
        return
    for adr in adrs:
        if not any(entry.endswith(adr.name) for entry in entries):
            problems.append(
                Problem(
                    ".nav.yml",
                    f"the nav lists ADRs by name and leaves out {adr.name}.",
                    f"add it, or list every ADR with the entry - {NAV_GLOB}",
                )
            )


def check(adr_dir: Path) -> tuple[list[Adr], list[Problem]]:
    problems: list[Problem] = []
    adrs = read_adrs(adr_dir, problems)
    check_numbers(adrs, problems)
    by_number = {adr.number: adr for adr in adrs}
    complete = [adr for adr in adrs if check_meta(adr, by_number, problems)]
    for adr in complete:
        check_body(adr, by_number, problems)
    check_index(adr_dir, complete, problems)
    check_nav(adr_dir, adrs, problems)
    return adrs, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the ADRs in docs/adr/.")
    parser.add_argument("--adr-dir", type=Path, default=ADR_DIR, help="the folder to check")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    adrs, problems = check(args.adr_dir)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"error: {len(problems)} problem(s) in the ADRs.", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - started
    print(f"ADRs: {len(adrs)} records, numbered, indexed and in the nav ({elapsed:.2f} s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
