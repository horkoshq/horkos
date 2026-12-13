"""The role lint's rules on words: no filler, no placeholders, no tool calls, no em dashes.

A role file is read by an agent as its job description, so every line must be real: a TODO or a
placeholder would be read as an instruction. Roles say what the job is, never how to call a
tool: the room's rules teach the mechanics, and change with the engine. Each rule finds its
matches with a line and a column, from 1.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from horkos.templates.markdown_code import code_segments

ENGINE_TOOLS = (
    "Agent",
    "Bash",
    "Edit",
    "Glob",
    "Grep",
    "LS",
    "MultiEdit",
    "NotebookEdit",
    "Read",
    "SendMessage",
    "Skill",
    "Task",
    "TodoWrite",
    "WebFetch",
    "WebSearch",
    "Write",
)
"""Tool names engines give their agents. Each is refused in inline code, or before "tool"."""

_TOOLS = "|".join(ENGINE_TOOLS)
_CALL = r"\b[A-Za-z_][\w.]*\(\s*[A-Za-z_]\w*\s*[=:]"
"""Call syntax: a name, then a keyword argument, such as ask(to=...). A SQL function or a command
named in code, such as clock_timestamp(), is not a call to a tool and passes."""
_FILLER = re.compile(r"\bTODO\b|\bTBD\b|\blorem\b|\bexample\.com\b", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"<(?!https?://)[A-Za-z][^<>\n]*>")
_TOOL_IN_PROSE = re.compile(
    rf"\b(?:{_TOOLS})\s+tool\b"
    r"|\b(?i:call|calls|calling|invoke|invokes|invoking)\s+the\s+\S+\s+tool\b"
    r"|\b(?i:tool[ _-]?calls?)\b"
    r"|\bmcp__\w+"
    rf"|{_CALL}"
)
_TOOL_IN_CODE = re.compile(rf"`\s*(?:(?:{_TOOLS})\s*`|{_CALL}|mcp__)")
_EM_DASH = "—"


@dataclass(frozen=True)
class WordFinding:
    """One match of a rule: its code, what's wrong, the fix, and where it starts."""

    code: str
    message: str
    fix: str
    line: int
    column: int


_TOOL_FIX = "Say what to do, such as ask the reviewer: the room's rules teach the tools."


def find_words(text: str) -> Iterator[WordFinding]:
    """Every finding in `text`, a role file's whole text, rule by rule: the lint sorts them."""
    lines = _Lines(text)
    for match in _FILLER.finditer(text):
        message = f"{match[0]} is filler. Every line of a role is read as an instruction."
        yield lines.finding("filler", message, "Write the real text, or cut the line.", match)
    for offset, segment, is_code in code_segments(text):
        if is_code:
            tool = _TOOL_IN_CODE.match(segment)
            if tool is not None:
                message = f"{segment.strip()} names a tool or a call. Roles name neither."
                yield lines.at("tool_name", message, _TOOL_FIX, offset)
            continue
        for match in _PLACEHOLDER.finditer(segment):
            message = f"{match[0]} is a placeholder left unfilled."
            yield lines.at("placeholder", message, "Write the real text.", offset + match.start())
        for match in _TOOL_IN_PROSE.finditer(segment):
            message = f"{match[0]} names a tool or a call. Roles name neither."
            yield lines.at("tool_name", message, _TOOL_FIX, offset + match.start())
    for match in re.finditer(_EM_DASH, text):
        fix = "Use a full stop, a colon or a comma."
        yield lines.finding("em_dash", "Roles use no em dashes.", fix, match)


@dataclass(frozen=True)
class _Lines:
    text: str

    def at(self, code: str, message: str, fix: str, offset: int) -> WordFinding:
        line_start = self.text.rfind("\n", 0, offset) + 1
        line = self.text.count("\n", 0, offset) + 1
        return WordFinding(code, message, fix, line, offset - line_start + 1)

    def finding(self, code: str, message: str, fix: str, match: re.Match[str]) -> WordFinding:
        return self.at(code, message, fix, match.start())
