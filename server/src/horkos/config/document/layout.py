"""How horkos.yaml is laid out, beyond what ruamel.yaml's round trip keeps: its line endings,
byte order mark, final line break, document markers and indents. ConfigDocument reads them
when it loads a file, and writes the file back in them."""

from dataclasses import dataclass

from ruamel.yaml.events import DocumentEndEvent, DocumentStartEvent

from horkos.config.document.gaps import Node, is_block, is_mapping
from horkos.config.loader.yaml_data import parse_events

BYTE_ORDER_MARK = "\ufeff"


@dataclass(frozen=True)
class Layout:
    """How a file is written, beyond what ruamel.yaml keeps."""

    newline: str = "\n"
    byte_order_mark: bool = False
    final_newline: bool = True
    directive: bool = False
    """Whether the file opens with %YAML 1.2, the only version the loader accepts."""
    explicit_start: bool = False
    explicit_end: bool = False
    mapping: int = 2
    """The spaces a nested mapping's keys are indented by."""
    sequence: int = 4
    """The spaces a list item's value is indented by, from its parent key."""
    offset: int = 2
    """The spaces a list item's dash is indented by, from its parent key."""


def as_lf(text: str) -> str:
    """`text` without its byte order mark, with every line ending a line feed."""
    return text.removeprefix(BYTE_ORDER_MARK).replace("\r\n", "\n").replace("\r", "\n")


def read_layout(text: str, root: Node) -> Layout:
    """The layout of `text`, a file's content, whose YAML ruamel.yaml read as `root`."""
    body = as_lf(text)
    directive, start, end = _markers(body)
    mapping, sequence, offset = _indents(root)
    return Layout(
        newline=_newline(text.removeprefix(BYTE_ORDER_MARK)),
        byte_order_mark=text.startswith(BYTE_ORDER_MARK),
        final_newline=body.endswith("\n"),
        directive=directive,
        explicit_start=start,
        explicit_end=end,
        mapping=mapping,
        sequence=sequence,
        offset=offset,
    )


def _newline(text: str) -> str:
    """The first line ending in `text`: CRLF, LF or a lone CR. LF when there's none."""
    first = text.find("\n")
    if first > 0 and text[first - 1] == "\r":
        return "\r\n"
    if "\r" in (text if first < 0 else text[:first]):
        return "\r"
    return "\n"


def _markers(text: str) -> tuple[bool, bool, bool]:
    """Whether the document opens with %YAML and with ---, and closes with ..., as written."""
    directive = start = end = False
    for event in parse_events(text):
        explicit = bool(getattr(event, "explicit", False))
        if isinstance(event, DocumentStartEvent):
            directive, start = getattr(event, "version", None) is not None, explicit
        elif isinstance(event, DocumentEndEvent):
            end = explicit
    return directive, start, end


def _indents(root: Node) -> tuple[int, int, int]:
    """The mapping indent, sequence indent and dash offset, from the first nested mapping and
    the first block list found under a key. The reference page's layout fills in the rest."""
    mapping: int | None = None
    sequence: tuple[int, int] | None = None
    pending: list[Node] = [root]
    while pending and (mapping is None or sequence is None):
        parent = pending.pop(0)
        for key in parent:
            value: Node = parent[key]
            column: int = parent.lc.key(key)[1]
            if is_mapping(value) and is_block(value):
                mapping = mapping or value.lc.key(next(iter(value)))[1] - column
                pending.append(value)
            elif is_block(value):
                sequence = sequence or (value.lc.item(0)[1] - column, value.lc.col - column)
                pending.extend(item for item in value if is_mapping(item))
    default = Layout()
    mapping = mapping or default.mapping
    indent, offset = sequence or (mapping + default.offset, mapping)
    return mapping, indent, offset
