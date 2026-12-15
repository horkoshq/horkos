"""GET /api/files/{file}/content and the read routes: the exact download headers, the digest, the
sandbox, the bytes, HEAD, file references, missing content, and a room's listing."""

import base64
import hashlib
import json
from pathlib import Path

import pytest

from tests.log_kit import Logs
from tests.server.file_kit import FILES, PNG, files_of, uploaded
from tests.server.kit import client_for
from tests.server.thread_kit import THREADS, threads_app

NAME = 'Résumé "final" 日本.txt'
TEXT = "ünïcode text\n".encode() * 30_000
"""About 420 KB, so the download takes more than one 256 KiB chunk."""


@pytest.mark.asyncio
async def test_the_headers_for_a_non_ascii_name_with_a_quote(tmp_path: Path) -> None:
    """The danger: a name that breaks out of the header, or a download shown in place."""
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, NAME, b"notes\n")
        response = await client.get(file["content"])
        sent = {name: response.headers[name] for name in ("Content-Type", "Content-Length",
                "Content-Disposition", "Accept-Ranges")}  # fmt: skip
        assert sent == {
            "Content-Type": "text/plain; charset=utf-8",
            "Content-Length": "6",
            "Content-Disposition": 'attachment; filename="Resume _final_ __.txt"; '
            "filename*=UTF-8''R%C3%A9sum%C3%A9%20%22final%22%20%E6%97%A5%E6%9C%AC.txt",
            "Accept-Ranges": "none",
        }


@pytest.mark.asyncio
async def test_content_digest_matches_the_bytes(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "notes.txt", TEXT)
        response = await client.get(file["content"])
        digest = base64.b64encode(hashlib.sha256(await response.read()).digest()).decode()
        assert response.headers["Content-Digest"] == f"sha-256=:{digest}:"


@pytest.mark.asyncio
async def test_a_download_is_sandboxed_without_the_page_policy(tmp_path: Path) -> None:
    """The danger: an uploaded page run as the room's own, with its origin."""
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "page.html", b"<script>alert(1)</script>\n")
        response = await client.get(file["content"])
        assert response.headers.getall("Content-Security-Policy") == ["default-src 'none'; sandbox"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.asyncio
async def test_the_bytes_are_those_uploaded(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "notes.txt", TEXT)
        assert await (await client.get(file["content"])).read() == TEXT


@pytest.mark.asyncio
async def test_head_gives_the_headers_and_no_body(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "a.png", PNG)
        response = await client.head(file["content"])
        assert (response.status, await response.read()) == (200, b"")
        assert response.headers["Content-Length"] == "64"
        assert response.headers["Content-Disposition"].startswith("attachment; ")


@pytest.mark.asyncio
async def test_a_file_is_found_by_id_in_any_case_or_number_and_nothing_else(
    tmp_path: Path,
) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "a.png", PNG)
        seq = file["seq"]
        for reference in (f"F-{seq}", f"f-{seq}", str(seq)):
            response = await client.get(f"/api/files/{reference}")
            assert (response.status, (await response.json())["file"]) == (200, file), reference
        posted = await client.post(THREADS + "/main/messages", json={"text": "hi"})
        message = (await posted.json())["message"]["seq"]
        for reference in (f"X-{seq}", str(message), "F-999"):
            response = await client.get(f"/api/files/{reference}")
            problem = await response.json()
            assert (response.status, problem["code"]) == (404, "files.not-found"), reference


@pytest.mark.asyncio
async def test_content_gone_from_the_store_is_404_logged_with_an_error_id(
    tmp_path: Path, logs: Logs
) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "a.png", PNG)
        files_of(client.app).store.path_of(file["sha256"]).unlink()
        response = await client.get(file["content"])
        problem = await response.json()
    assert (response.status, problem["code"]) == (404, "files.content-missing")
    record = logs.one("files.content_missing")
    assert problem["error_id"] in json.dumps(record)
    assert file["id"] in json.dumps(record)
    assert "a.png" not in json.dumps(record)


@pytest.mark.asyncio
async def test_a_room_lists_its_files_newest_first_in_pages(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        made = [await uploaded(client, f"n{n}.txt", f"file {n}\n".encode()) for n in range(3)]
        page = await (await client.get(FILES + "?limit=2")).json()
        assert [each["id"] for each in page["files"]] == [made[2]["id"], made[1]["id"]]
        assert page["usage"] == {"bytes": 21, "quota": 1_073_741_824}
        older = await (await client.get(f"{FILES}?limit=2&before={page['cursor']}")).json()
        assert ([each["id"] for each in older["files"]], older["cursor"]) == ([made[0]["id"]], None)
        await client.post("/api/rooms/R-1/end", json={"reason": "Done"})
        ended = await client.get(FILES)
        assert (ended.status, len((await ended.json())["files"])) == (200, 3)
        unknown = await client.get("/api/rooms/R-9/files")
        assert (unknown.status, (await unknown.json())["code"]) == (404, "rooms.not-found")
