import pytest

from horkos.config import ServerSection
from tests.config.examples import errors


def test_the_server_listens_on_127_0_0_1_port_8787_by_default() -> None:
    server = ServerSection()
    assert (server.host, server.port) == ("127.0.0.1", 8787)


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_a_loopback_host_is_accepted(host: str) -> None:
    assert ServerSection(host=host).host == host


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "acme.example", "::", "127.0.0.2"])  # noqa: S104
def test_any_other_host_is_refused(host: str) -> None:
    assert errors(ServerSection, {"host": host}) == [
        (
            "host",
            f"{host} isn't a loopback address. Use 127.0.0.1, ::1 or localhost: "
            "remote access would need an ADR first.",
        )
    ]


@pytest.mark.parametrize("port", [1, 65535])
def test_the_port_runs_from_1_to_65535(port: int) -> None:
    assert ServerSection(port=port).port == port


def test_a_port_out_of_range_is_refused() -> None:
    assert errors(ServerSection, {"port": 0}) == [
        ("port", "Input should be greater than or equal to 1")
    ]
    assert errors(ServerSection, {"port": 65536}) == [
        ("port", "Input should be less than or equal to 65535")
    ]


@pytest.mark.parametrize("port", ["8787", True, 8787.0])
def test_the_port_must_be_a_whole_number_as_written(port: object) -> None:
    assert errors(ServerSection, {"port": port}) == [("port", "Input should be a valid integer")]
