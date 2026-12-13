"""host_check.py: the server's own names with its port, allowed names, and nothing else."""

from pathlib import Path

import pytest

from horkos.server.middleware.host_check import split_host
from tests.server.kit import client_for, make_app


@pytest.mark.parametrize(
    ("host", "split"),
    [
        ("Room.Example.org", ("room.example.org", None)),
        ("room.example.org:8443", ("room.example.org", 8443)),
        ("[::1]:8787", ("[::1]", 8787)),
        ("[::1]", ("[::1]", None)),
        ("localhost:", ("localhost:", None)),
        ("localhost:http", ("localhost:http", -1)),
        ("localhost:123456", ("localhost:123456", -1)),
    ],
)
def test_a_host_splits_into_its_name_and_port(host: str, split: tuple[str, int | None]) -> None:
    assert split_host(host) == split


@pytest.mark.asyncio
async def test_own_names_pass_with_the_listeners_port_only(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        port = client.port
        statuses = {
            host: (await client.get("/healthz", headers={"Host": host})).status
            for host in (
                f"127.0.0.1:{port}",
                f"LOCALHOST:{port}",
                f"[::1]:{port}",
                "localhost",
                "127.0.0.1",
                "127.0.0.2:" + str(port),
                f"localhost:{port}x",
            )
        }
    assert statuses == {
        f"127.0.0.1:{port}": 200,
        f"LOCALHOST:{port}": 200,
        f"[::1]:{port}": 200,
        "localhost": 421,
        "127.0.0.1": 421,
        f"127.0.0.2:{port}": 421,
        f"localhost:{port}x": 421,
    }


@pytest.mark.asyncio
async def test_an_allowed_host_passes_on_any_port_unless_it_names_one(tmp_path: Path) -> None:
    allowed = ["room.example.org", "acme.example.org:8443"]
    async with client_for(make_app(tmp_path, allowed_hosts=allowed)) as client:
        statuses = [
            (await client.get("/healthz", headers={"Host": host})).status
            for host in (
                "room.example.org",
                "ROOM.example.org:443",
                "acme.example.org:8443",
                "acme.example.org",
                "acme.example.org:443",
                "evil.room.example.org",
            )
        ]
    assert statuses == [200, 200, 200, 421, 421, 421]
