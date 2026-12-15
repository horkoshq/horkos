"""For any bytes, split into chunks anywhere: the stored file is named by the SHA-256 of the
whole, holds exactly those bytes, and its kind is the same however the bytes were split."""

import hashlib
import itertools
import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from horkos.config import FilesSection
from horkos.files import FileRefused, FileStore, tell
from horkos.files.formats import HEAD, SIGNATURES, TextCheck

STARTS = [pattern for pattern, *_ in SIGNATURES] + [b"\xef\xbb\xbf", b"PK\x03\x04", b"MZ"]
FILES = st.one_of(
    st.binary(max_size=300),
    st.text(max_size=200).map(str.encode),
    st.tuples(st.sampled_from(STARTS), st.binary(max_size=100)).map(b"".join),
)


def name_for(data: bytes) -> str:
    """A name that agrees with the format of `data`, as one chunk tells it."""
    text = TextCheck()
    text.feed(data, final=True)
    found = tell(data[:HEAD], text)
    return f"file{found.endings[0]}" if not isinstance(found, tuple) and found.endings else "f.txt"


def outcome(store: FileStore, data: bytes, cuts: list[int]) -> tuple[str, str]:
    """The kind kept, or the code refused, with `data` cut at `cuts`."""
    points = [0, *sorted(cut % (len(data) + 1) for cut in cuts), len(data)]
    try:
        with store.upload(name_for(data)) as upload:
            for start, end in itertools.pairwise(points):
                upload.write(data[start:end])
            stored = upload.finish()
    except FileRefused as refused:
        return "refused", refused.code
    assert stored.sha256 == hashlib.sha256(data).hexdigest()
    with store.open_file(stored.sha256) as file:
        assert file.read() == data
    return "kept", stored.kind


@given(data=FILES, cuts=st.lists(st.integers(min_value=0, max_value=400), max_size=8))
def test_any_bytes_any_split(data: bytes, cuts: list[int]) -> None:
    """The danger: a file kept under a hash that isn't its own, with bytes it wasn't sent, or told
    as another kind because a signature or a character fell across two chunks."""
    with tempfile.TemporaryDirectory() as folder:
        store = FileStore.open(Path(folder), FilesSection())
        assert outcome(store, data, cuts) == outcome(store, data, [])
        assert list(store.incoming.iterdir()) == []
