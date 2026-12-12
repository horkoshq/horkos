"""ConfigDocument: horkos.yaml loaded for editing, and its text when dumped.

The file is read by the loader's rules first (YAML 1.2, no tags, no duplicate keys), so a file
the loader refuses is refused here too, with the same located problems. Then ruamel.yaml's
round-trip loader reads it, which keeps comments, key order, quoting, flow or block style and
blank lines. What that loader doesn't keep, the line endings, the byte order mark, the final
line break, the --- and ... markers and the indentation, is read from the text and put back by
text(). Loading a file and dumping it untouched gives the same bytes, except for the few changes
listed in tests/config/document/test_round_trip.py.
"""

import io
from pathlib import Path, PurePath
from typing import Any, Self

from ruamel.yaml import YAML

from horkos.config.document.gaps import Node, is_list, is_mapping
from horkos.config.document.layout import BYTE_ORDER_MARK, Layout, as_lf, read_layout
from horkos.config.loader.read_yaml import read_yaml

WIDTH = 1_000_000
"""Wider than any line horkos.yaml holds, so no line is ever wrapped."""


class ConfigDocument:
    """horkos.yaml, loaded for editing. Change it with the functions in edits.py, which keep
    comments in place, then dump it with text()."""

    def __init__(self, path: Path, root: Node, layout: Layout, original: str) -> None:
        self.path = path
        """The file it was read from, and the one it's written back to."""
        self.root = root
        """The top-level mapping, as ruamel.yaml's round-trip loader holds it."""
        self.layout = layout
        self.original = original
        """The file's text as read, byte order mark and line endings included."""

    @classmethod
    def load(cls, path: Path, *, shown_as: PurePath | None = None) -> Self:
        """Read `path` for editing. Problems name it as `shown_as`, by default its name.

        Raises ConfigLoadError, with every problem located, for a file the loader would refuse
        before validation: unreadable, not UTF-8, a syntax error, a tag or a duplicate key.
        """
        read_yaml(path, shown_as=shown_as or PurePath(path.name))
        return cls.parse(path.read_bytes().decode("utf-8"), path)

    @classmethod
    def parse(cls, text: str, path: Path) -> Self:
        """Read `text`, already checked by read_yaml, as the content of `path`."""
        root: Node = _yaml(Layout()).load(as_lf(text))
        _keep_anchors(root)
        layout = read_layout(text, root)
        return cls(path, root, layout, text)

    def text(self) -> str:
        """The document as the file should hold it, in the layout it was read in."""
        stream = io.StringIO()
        _yaml(self.layout).dump(self.root, stream)
        body = stream.getvalue()
        if not self.layout.final_newline:
            body = body.removesuffix("\n")
        body = body.replace("\n", self.layout.newline)
        return BYTE_ORDER_MARK + body if self.layout.byte_order_mark else body


def _yaml(layout: Layout) -> Any:
    yaml: Any = YAML(typ="rt", pure=True)
    yaml.preserve_quotes = True
    yaml.width = WIDTH
    yaml.indent(mapping=layout.mapping, sequence=layout.sequence, offset=layout.offset)
    yaml.brace_single_entry_mapping_in_flow_sequence = True  # [{a: 1}], never [a: 1].
    yaml.version = (1, 2) if layout.directive else None
    yaml.explicit_start = layout.explicit_start
    yaml.explicit_end = layout.explicit_end
    return yaml


def _keep_anchors(root: Node) -> None:
    """Mark every anchor to be written back, even one no alias uses, which ruamel.yaml drops."""
    pending: list[Any] = [root]
    while pending:
        value = pending.pop()
        anchor = getattr(value, "anchor", None)
        if anchor is not None and getattr(anchor, "value", None):
            anchor.always_dump = True
        if is_mapping(value):
            pending.extend(value.values())
        elif is_list(value):
            pending.extend(value)
