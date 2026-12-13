"""Where code is in Markdown text, so that variables are looked for only outside it.

Code is what CommonMark calls code, kept to what a role file needs:

- a fenced block, opened by three or more backticks or tildes, at any indent so that a fence
  inside a list item counts, and closed by a run of the same character at least as long, or by
  the end of the text;
- an inline code span: a run of backticks closed by a run of exactly the same length before the
  paragraph ends at a blank line. A run with no partner is plain text.

Indented code blocks aren't code here: in a role file, an indented line is almost always a list
item's continuation.
"""

import re

_FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})(.*)")
_BLANK_LINE = re.compile(r"\n[ \t]*\n")
_BACKTICKS = re.compile(r"`+")


def code_segments(text: str) -> list[tuple[int, str, bool]]:
    """`text` as (offset, segment, is code) in order: fenced blocks, inline spans and prose."""
    segments: list[tuple[int, str, bool]] = []
    for offset, block, fenced in _blocks(text):
        if fenced:
            segments.append((offset, block, True))
        else:
            segments.extend((offset + start, part, code) for start, part, code in _spans(block))
    return segments


def _blocks(text: str) -> list[tuple[int, str, bool]]:
    """`text` cut into fenced code blocks and the prose between them."""
    blocks: list[tuple[int, str, bool]] = []
    offset, start, fence = 0, 0, None
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\n")
        if fence is None:
            opened = _FENCE.fullmatch(bare)
            if opened and not (opened[1][0] == "`" and "`" in opened[2]):
                blocks.append((start, text[start:offset], False))
                start, fence = offset, opened[1]
        elif re.fullmatch(rf"[ \t]*{re.escape(fence[0])}{{{len(fence)},}}[ \t]*", bare):
            blocks.append((start, text[start : offset + len(line)], True))
            start, fence = offset + len(line), None
        offset += len(line)
    blocks.append((start, text[start:], fence is not None))
    return [block for block in blocks if block[1]]


def _spans(prose: str) -> list[tuple[int, str, bool]]:
    """`prose` cut into inline code spans and the text between them."""
    spans: list[tuple[int, str, bool]] = []
    start = index = 0
    while (match := _BACKTICKS.search(prose, index)) is not None:
        run = match[0]
        end_of_paragraph = _BLANK_LINE.search(prose, match.end())
        limit = len(prose) if end_of_paragraph is None else end_of_paragraph.start()
        closing = re.compile(rf"(?<!`){run}(?!`)").search(prose, match.end(), limit)
        if closing is None:
            index = match.end()
            continue
        spans.append((start, prose[start : match.start()], False))
        spans.append((match.start(), prose[match.start() : closing.end()], True))
        start = index = closing.end()
    spans.append((start, prose[start:], False))
    return [span for span in spans if span[1]]
