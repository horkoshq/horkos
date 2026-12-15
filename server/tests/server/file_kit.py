"""Helpers for the file routes tests: an app with R-1 open, uploads over HTTP, and raw requests for
what a client library won't send: headers whose body never comes, or a body cut off."""

import asyncio
import json
import re
from typing import Any

from aiohttp import web

from horkos.files import FileService
from horkos.server.context import CONTEXT
from tests.server.kit import TOKEN, Client

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 56
PDF = b"%PDF-1.7\n" + b"%\xe2\xe3\xcf\xd3\n" * 4
FILES = "/api/rooms/R-1/files"
LENGTH = re.compile(rb"\r\ncontent-length: *(\d+)", re.IGNORECASE)


def files_of(app: web.Application) -> FileService:
    return app[CONTEXT].files


async def upload(client: Client, name: str, data: Any, **headers: str) -> tuple[int, Any, Any]:
    """POST `data` to R-1's files as `name`: the status, the JSON answer and the headers."""
    response = await client.post(FILES, params={"name": name}, data=data, headers=headers or None)
    return response.status, await response.json(), response.headers


async def uploaded(client: Client, name: str, data: bytes) -> dict[str, Any]:
    status, answer, _ = await upload(client, name, data)
    assert status == 201, answer
    return answer["file"]


def head(port: int, path: str, length: int) -> bytes:
    """A POST's request line and headers, with the token and `length`, and no body."""
    lines = [f"POST {path} HTTP/1.1", f"Host: 127.0.0.1:{port}", f"Authorization: Bearer {TOKEN}",
             f"Content-Length: {length}", "", ""]  # fmt: skip
    return "\r\n".join(lines).encode()


async def headers_only(client: Client, path: str, length: int) -> tuple[int, Any]:
    """POST headers saying `length` bytes and send none of them: the status and the problem.
    A server that read the body would wait for bytes that never come, and fail the test."""
    port = client.port
    assert port is not None
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        writer.write(head(port, path, length))
        answer = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        found = LENGTH.search(answer)
        assert found is not None, answer
        body = await asyncio.wait_for(reader.readexactly(int(found.group(1))), 5)
    finally:
        writer.close()
    return int(answer.split()[1]), json.loads(body)
