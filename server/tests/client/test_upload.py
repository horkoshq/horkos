"""The client's upload: a file streamed from disk as the raw body, with its Content-Length, under a
timeout that grows with its size."""

import asyncio
import re
from dataclasses import replace
from pathlib import Path

from horkos.client import RoomClient, find_server
from horkos.client.http import upload_timeout
from horkos.client.locate import Address
from tests.access.live import live_room

ANSWER = b"HTTP/1.1 201 Created\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}"


async def _capture(client: RoomClient, path: Path) -> tuple[bytes, bytes]:
    """Upload `path` with `client` to a socket that keeps what it's sent: the head and the body."""
    got: list[bytes] = []

    async def take(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        length = re.search(rb"(?im)^content-length: *(\d+)\r$", head)
        got.extend([head, await reader.readexactly(int(length.group(1))) if length else b""])
        writer.write(ANSWER)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(take, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    aimed = replace(client.located, address=Address(f"http://127.0.0.1:{port}", shown="test"))
    async with server:
        with path.open("rb") as file:
            file.read(10)  # A retry may start from anywhere: the whole file is sent each time.
            reply = await RoomClient(aimed, "token").upload("/api/rooms/R-1/files?name=a", file)
    assert reply.status == 201
    return got[0], got[1]


def test_an_upload_carries_its_content_length_and_the_exact_bytes(tmp_path: Path) -> None:
    """The danger: a body sent chunked, which the upload route refuses (411), or one cut, padded
    or read from the wrong place. The file is larger than one read, so it's sent in parts."""
    data = bytes(range(256)) * 1500
    (tmp_path / "big.bin").write_bytes(data)
    with live_room(tmp_path / "room") as room:
        client = RoomClient(find_server(room.folder), "token")
        head, body = asyncio.run(_capture(client, tmp_path / "big.bin"))
    assert re.search(rb"(?im)^content-length: 384000\r$", head)
    assert b"transfer-encoding" not in head.lower()
    assert body == data


def test_the_upload_timeout_grows_with_the_size() -> None:
    """The danger: the 10 s of a JSON request cutting off a large upload, or no limit at all."""
    assert (upload_timeout(0).total, upload_timeout(0).connect) == (10, 3)
    assert upload_timeout(25 * 1024 * 1024).total == 35
