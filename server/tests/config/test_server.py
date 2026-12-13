import pytest

from horkos.config import ServerSection
from tests.config.examples import errors


def test_the_defaults_listen_on_loopback_and_believe_no_one() -> None:
    server = ServerSection()
    assert (server.host, server.port, server.socket) == ("127.0.0.1", 8787, None)
    assert (server.tls.cert, server.tls.key) == (None, None)
    assert (server.allowed_hosts, server.allowed_origins, server.trusted_proxies) == ((), (), ())
    assert server.trust_socket_proxy is False
    assert (server.max_request_bytes, server.shutdown_timeout) == (1048576, 10)
    assert server.session_idle_hours == 12


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_a_loopback_host_is_accepted(host: str) -> None:
    assert ServerSection(host=host).host == host


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "acme.example", "::", "127.0.0.2"])  # noqa: S104
def test_any_other_host_is_refused_with_the_proxy_route(host: str) -> None:
    assert errors(ServerSection, {"host": host}) == [
        (
            "host",
            f"{host} isn't a loopback address. Use 127.0.0.1, ::1 or localhost. To reach the "
            "room from elsewhere, put it behind your own proxy: see the guide Behind a proxy. "
            "Direct network access waits for a decision on remote access.",
        )
    ]


@pytest.mark.parametrize("port", [0, 1, 65535])
def test_the_port_runs_from_0_to_65535(port: int) -> None:
    assert ServerSection(port=port).port == port


def test_a_port_out_of_range_is_refused() -> None:
    assert errors(ServerSection, {"port": -1}) == [
        ("port", "Input should be greater than or equal to 0")
    ]
    assert errors(ServerSection, {"port": 65536}) == [
        ("port", "Input should be less than or equal to 65535")
    ]


@pytest.mark.parametrize("port", ["8787", True, 8787.0])
def test_the_port_must_be_a_whole_number_as_written(port: object) -> None:
    assert errors(ServerSection, {"port": port}) == [("port", "Input should be a valid integer")]


def test_tls_takes_both_files_or_neither() -> None:
    both = ServerSection.model_validate({"tls": {"cert": "c.pem", "key": "k.pem"}})
    assert (both.tls.cert, both.tls.key) == ("c.pem", "k.pem")
    assert errors(ServerSection, {"tls": {"cert": "c.pem"}}) == [
        (
            "tls",
            "TLS needs both files, but key isn't set. Set server.tls.key too, or remove "
            "server.tls.",
        )
    ]
    assert errors(ServerSection, {"tls": {"key": "k.pem"}}) == [
        (
            "tls",
            "TLS needs both files, but cert isn't set. Set server.tls.cert too, or remove "
            "server.tls.",
        )
    ]


@pytest.mark.parametrize(
    "host", ["room.example.org", "room.example.org:8443", "10.0.0.5", "[::1]:9000", "Room.Example"]
)
def test_an_allowed_host_is_a_name_with_an_optional_port(host: str) -> None:
    assert ServerSection(allowed_hosts=(host,)).allowed_hosts == (host,)


@pytest.mark.parametrize(
    "host",
    [
        "https://room.example.org",
        "*.example.org",
        "room.example.org/room",
        "room.example.org:0",
        "room.example.org:65536",
        "room.example.org.",
        "",
    ],
)
def test_an_allowed_host_with_a_scheme_wildcard_or_path_is_refused(host: str) -> None:
    assert errors(ServerSection, {"allowed_hosts": [host]}) == [
        (
            "allowed_hosts.0",
            f"{host} isn't a host name. Write the name and, if you want, a port, such as "
            "room.example.org or room.example.org:8443, with no scheme, wildcard or path.",
        )
    ]


def test_an_ipv6_host_must_be_a_real_address() -> None:
    assert errors(ServerSection, {"allowed_hosts": ["[1:2:3]"]}) == [
        ("allowed_hosts.0", "[1:2:3] holds [1:2:3], which isn't an IPv6 address.")
    ]


@pytest.mark.parametrize(
    "origin", ["https://room.example.org", "http://localhost:3000", "https://[::1]:8443"]
)
def test_an_allowed_origin_is_a_scheme_a_host_and_an_optional_port(origin: str) -> None:
    assert ServerSection(allowed_origins=(origin,)).allowed_origins == (origin,)


@pytest.mark.parametrize(
    "origin",
    [
        "room.example.org",
        "https://room.example.org/",
        "https://room.example.org/room",
        "https://*.example.org",
        "null",
        "ftp://room.example.org",
    ],
)
def test_an_allowed_origin_with_a_path_or_no_scheme_is_refused(origin: str) -> None:
    assert errors(ServerSection, {"allowed_origins": [origin]}) == [
        (
            "allowed_origins.0",
            f"{origin} isn't an origin. Write http:// or https://, the host and, if it isn't the "
            "default, the port, such as https://room.example.org, with no path or trailing /.",
        )
    ]


@pytest.mark.parametrize("proxy", ["127.0.0.1", "::1", "10.0.0.0/8", "fd00::/8", "127.0.0.1/32"])
def test_a_trusted_proxy_is_an_address_or_a_range(proxy: str) -> None:
    assert ServerSection(trusted_proxies=(proxy,)).trusted_proxies == (proxy,)


@pytest.mark.parametrize("proxy", ["proxy.example.org", "10.0.0.5/8", "300.1.1.1", "10.0.0.0/33"])
def test_a_trusted_proxy_that_is_not_an_address_is_refused(proxy: str) -> None:
    assert errors(ServerSection, {"trusted_proxies": [proxy]}) == [
        (
            "trusted_proxies.0",
            f"{proxy} isn't an address or a CIDR range. Write one such as 127.0.0.1, ::1 or "
            "10.0.0.0/8, with no bits set after the prefix.",
        )
    ]


@pytest.mark.parametrize("proxy", ["0.0.0.0/0", "::/0"])
def test_trusting_every_address_is_refused(proxy: str) -> None:
    """A /0 range would believe anyone's forwarded headers: the check, turned off."""
    assert errors(ServerSection, {"trusted_proxies": [proxy]}) == [
        (
            "trusted_proxies.0",
            f"{proxy} would trust every address, which turns the check off. Name your proxy's "
            "address, such as 127.0.0.1.",
        )
    ]


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("trust_socket_proxy", "yes", "Input should be a valid boolean"),
        ("max_request_bytes", 1023, "Input should be greater than or equal to 1024"),
        ("max_request_bytes", 67108865, "Input should be less than or equal to 67108864"),
        ("max_request_bytes", "1048576", "Input should be a valid integer"),
        ("shutdown_timeout", 0, "Input should be greater than 0"),
        ("shutdown_timeout", 301, "Input should be less than or equal to 300"),
        ("shutdown_timeout", True, "Input should be a valid number"),
        ("session_idle_hours", 0, "Input should be greater than or equal to 1"),
        ("session_idle_hours", 169, "Input should be less than or equal to 168"),
        ("session_idle_hours", 1.5, "Input should be a valid integer"),
    ],
)
def test_the_limits_are_strict_numbers_in_range(key: str, value: object, message: str) -> None:
    assert errors(ServerSection, {key: value}) == [(key, message)]
