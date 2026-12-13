"""A role file's front matter: the YAML block between two `---` lines at the top of the file.

It describes the role to people and to Horkos, never to the agent, which gets only the body:

- `title`: the job title, such as Reviewer;
- `summary`: one sentence of at most 120 characters, saying what this agent does for the team.
  The `team` variable shows it to the agent's teammates, and later the UI's role picker shows it;
- `suggested_preset`: fast, balanced or deep, the preset the role is written to run at;
- `reviews`: true for a role whose job is reviewing. Review policy reads it in a later release.

It's read by horkos.yaml's YAML rules. Every key is required and an unknown key is an error, so
a misspelt key can't pass. A role that differs from the library's says why in a YAML comment.
"""

from dataclasses import dataclass
from pathlib import Path, PurePath

from horkos.config import ConfigLoadError, ConfigProblem, KeyPath, Source, read_yaml_value

PRESETS = ("fast", "balanced", "deep")
"""The presets a role can suggest: the built-in ones."""
MAX_TITLE = 60
MAX_SUMMARY = 120
KEYS = ("title", "summary", "suggested_preset", "reviews")
_FENCE = "---"


@dataclass(frozen=True)
class FrontMatter:
    """A role file's front matter, checked."""

    title: str
    summary: str
    suggested_preset: str
    reviews: bool


@dataclass(frozen=True)
class Split:
    """A role file's front matter, when whole and valid, its body, and the body's first line."""

    front_matter: FrontMatter | None
    body: str
    body_line: int
    problems: tuple[ConfigProblem, ...]


def split_role(text: str, shown_as: PurePath) -> Split:
    """Cut `text`, a role file's whole text with LF line endings, into front matter and body,
    and check the front matter. Problems name the file as `shown_as`."""
    lines = text.split("\n")
    if lines[0] != _FENCE:
        message = "A role file starts with front matter: a line of ---, then YAML, then ---."
        fix = "Add title, summary, suggested_preset and reviews between two --- lines."
        return Split(None, text, 1, (_problem(shown_as, 1, None, "no_front_matter", message, fix),))
    end = next((index for index, line in enumerate(lines[1:], 1) if line == _FENCE), None)
    if end is None:
        message = "The front matter opened on line 1 is never closed."
        fix = "Close it with a line of --- before the body."
        return Split(None, "", 1, (_problem(shown_as, 1, None, "front_matter_open", message, fix),))
    # A blank line in place of the opening fence, so every line the reader names is the file's.
    yaml_text = "\n" + "\n".join(lines[1:end]) + "\n"
    body = "\n".join(lines[end + 1 :])
    front_matter, problems = _check(yaml_text, shown_as)
    return Split(front_matter, body, end + 2, tuple(problems))


def _check(yaml_text: str, shown_as: PurePath) -> tuple[FrontMatter | None, list[ConfigProblem]]:
    try:
        value = read_yaml_value(
            Path(shown_as), shown_as=shown_as, subject="front matter", text=yaml_text
        )
    except ConfigLoadError as error:
        return None, list(error.problems)
    data = value.root
    if not isinstance(data, dict):
        message = f"The front matter must be a mapping of {', '.join(KEYS)}."
        return None, [_problem(shown_as, 2, None, "front_matter_shape", message, None)]
    problems: list[ConfigProblem] = []
    for key in data:
        if key not in KEYS:
            message = f"{key} isn't a front matter key. The keys are {', '.join(KEYS)}."
            source = value.origins[KeyPath((key,))].key
            problems.append(_problem(shown_as, source, key, "unknown_key", message, "Remove it."))
    for key in KEYS:
        if key not in data:
            message, fix = f"The front matter has no {key}.", f"Add {key}: {_HINTS[key]}."
            problems.append(_problem(shown_as, 2, key, "missing_key", message, fix))
        elif (found := _value_problem(key, data[key])) is not None:
            source = value.origins[KeyPath((key,))].value
            problems.append(_problem(shown_as, source, key, *found))
    if problems:
        return None, problems
    title, summary, preset, reviews = (data[key] for key in KEYS)
    return FrontMatter(str(title), str(summary), str(preset), reviews is True), []


_HINTS = {
    "title": "a job title, such as Reviewer",
    "summary": "one sentence on what this agent does for the team",
    "suggested_preset": "fast, balanced or deep",
    "reviews": "true for a role whose job is reviewing, else false",
}


def _value_problem(key: str, value: object) -> tuple[str, str, str | None] | None:
    """What's wrong with `value` under `key`, as a code, a message and a fix, or None."""
    if key == "reviews":
        return None if isinstance(value, bool) else ("not_bool", "Write true or false.", None)
    if not isinstance(value, str) or not value.strip():
        return "not_text", f"{key} must be text: {_HINTS[key]}.", None
    if key == "title" and len(value) > MAX_TITLE:
        return "too_long", f"The title is {len(value)} characters, over {MAX_TITLE}.", None
    if key == "suggested_preset" and value not in PRESETS:
        return "unknown_preset", f"{value} isn't a preset.", "Use fast, balanced or deep."
    if key == "summary" and len(value) > MAX_SUMMARY:
        message = f"The summary is {len(value)} characters, over {MAX_SUMMARY}."
        return "summary_too_long", message, "Say what this agent does for the team, shorter."
    if key == "summary" and (not value.endswith(".") or ". " in value or "\n" in value):
        return (
            "summary_not_a_sentence",
            "The summary must be one sentence.",
            "End it in a full stop.",
        )
    return None


def _problem(
    shown_as: PurePath,
    where: Source | int,
    key: str | None,
    code: str,
    message: str,
    fix: str | None,
) -> ConfigProblem:
    """A problem at `where`: a place the YAML reader found, or a line of the file at column 1."""
    source = Source.file(shown_as, where, 1) if isinstance(where, int) else where
    return ConfigProblem(KeyPath((key,)) if key else None, source, message, fix, code)
