"""The conformance cases for the server section: each key's valid values and each rule broken.

CASES in cases.py takes these in place, so the corpus stays one list."""

from tests.config.schema.case_kit import Case, bad, ok, setting


def server(key: str, value: object) -> Case:
    """A valid case that sets server.<key> to `value`."""
    return ok(f"{key} {value!r}", f"server.{key}", setting(f"server.{key}", value))


def refused(key: str, value: object, **extra: str) -> Case:
    """An invalid case that sets server.<key> to `value`."""
    return bad(
        f"{key} {value!r} refused", f"server.{key}", setting(f"server.{key}", value), **extra
    )


def tls(name: str, valid: bool, **files: str | None) -> Case:
    """A case that sets server.tls to `files`."""
    keys = ("server.tls", *(f"server.tls.{key}" for key in files))
    return Case(f"tls {name}", setting("server.tls", files), valid, keys)


PEM = "~/tls/cert.pem"
KEY = "~/tls/key.pem"

SERVER_CASES: list[Case] = [
    bad("server is a number", "server", setting("server", 8787)),
    bad("unknown server key", "server", setting("server.address", "::1")),
    ok("host 127.0.0.1", "server.host", setting("server.host", "127.0.0.1")),
    ok("host ::1", "server.host", setting("server.host", "::1")),
    ok("host localhost", "server.host", setting("server.host", "localhost")),
    bad("host 0.0.0.0", "server.host", setting("server.host", "0.0.0.0")),  # noqa: S104
    bad("host in capitals", "server.host", setting("server.host", "LOCALHOST")),
    ok("port 0 picks one", "server.port", setting("server.port", 0)),
    ok("port 1", "server.port", setting("server.port", 1)),
    ok("port 65535", "server.port", setting("server.port", 65535)),
    bad("port -1", "server.port", setting("server.port", -1)),
    bad("port 65536", "server.port", setting("server.port", 65536)),
    bad("port as text", "server.port", setting("server.port", "8787")),
    bad("port true", "server.port", setting("server.port", True)),
    bad("port 87.5", "server.port", setting("server.port", 87.5)),
    bad(
        "port with a point",
        "server.port",
        setting("server.port", 8787.0),
        cant_express="whole-number-with-point",
    ),
    # socket
    server("socket", "~/horkos-state/acme/room.sock"),
    server("socket", None),
    refused("socket", ""),
    refused("socket", 8787),
    # tls
    tls("both files", True, cert=PEM, key=KEY),
    tls("neither file", True, cert=None, key=None),
    tls("cert alone", False, cert=PEM),
    tls("key alone", False, key=KEY),
    tls("key null", False, cert=PEM, key=None),
    tls("empty cert", False, cert="", key=KEY),
    bad("tls is text", "server.tls", setting("server.tls", PEM)),
    bad("unknown tls key", "server.tls", setting("server.tls", {"chain": PEM})),
    # allowed_hosts
    server("allowed_hosts", ["room.example.org", "room.example.org:8443"]),
    server("allowed_hosts", ["10.0.0.5", "[::1]:9000", "Room.Example.Org"]),
    server("allowed_hosts", []),
    refused("allowed_hosts", ["https://room.example.org"]),
    refused("allowed_hosts", ["*.example.org"]),
    refused("allowed_hosts", ["room.example.org/room"]),
    refused("allowed_hosts", ["room.example.org:0"]),
    refused("allowed_hosts", ["room.example.org:65536"]),
    refused("allowed_hosts", ["room.example.org."]),
    refused("allowed_hosts", ["-room.example.org"]),
    refused("allowed_hosts", "room.example.org"),
    refused("allowed_hosts", ["[1:2:3]"], cant_express="addresses-valid"),
    # allowed_origins
    server("allowed_origins", ["https://room.example.org", "http://localhost:3000"]),
    server("allowed_origins", ["https://[::1]:8443"]),
    refused("allowed_origins", ["room.example.org"]),
    refused("allowed_origins", ["https://room.example.org/"]),
    refused("allowed_origins", ["https://room.example.org/room"]),
    refused("allowed_origins", ["https://*.example.org"]),
    refused("allowed_origins", ["null"]),
    refused("allowed_origins", ["ftp://room.example.org"]),
    refused("allowed_origins", ["https://[::1::2]"], cant_express="addresses-valid"),
    # trusted_proxies
    server("trusted_proxies", ["127.0.0.1", "::1", "10.0.0.0/8", "fd00::/8"]),
    server("trusted_proxies", ["127.0.0.1/32"]),
    refused("trusted_proxies", ["proxy.example.org"]),
    refused("trusted_proxies", ["0.0.0.0/0"]),
    refused("trusted_proxies", ["::/0"]),
    refused("trusted_proxies", ["10.0.0.5/8"], cant_express="addresses-valid"),
    refused("trusted_proxies", ["300.1.1.1"], cant_express="addresses-valid"),
    # trust_socket_proxy
    server("trust_socket_proxy", True),
    server("trust_socket_proxy", False),
    refused("trust_socket_proxy", "yes"),
    refused("trust_socket_proxy", 1),
    # max_request_bytes
    server("max_request_bytes", 1024),
    server("max_request_bytes", 67108864),
    refused("max_request_bytes", 1023),
    refused("max_request_bytes", 67108865),
    refused("max_request_bytes", "1048576"),
    # shutdown_timeout
    server("shutdown_timeout", 0.5),
    server("shutdown_timeout", 300),
    refused("shutdown_timeout", 0),
    refused("shutdown_timeout", 301),
    refused("shutdown_timeout", "10"),
    refused("shutdown_timeout", True),
    # session_idle_hours
    server("session_idle_hours", 1),
    server("session_idle_hours", 168),
    refused("session_idle_hours", 0),
    refused("session_idle_hours", 169),
    refused("session_idle_hours", "12"),
    refused("session_idle_hours", 1.5),
]
