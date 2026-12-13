"""The server section: where the room server listens, and whom it believes.

Every key here only adds: a listener, a name, an origin, a proxy. None turns a check off, so a
config can open the room to the proxy you run, never to any web page or any user on the machine.
None turns the access token off either (docs/adr/0009-local-access-token.md): session_idle_hours
only sets how long an unused browser session lasts.
See docs/adr/0007-room-server-security-model.md and docs/guides/behind-a-proxy.md.
"""

import ipaddress
import re
from typing import Annotated, Self

from pydantic import AfterValidator, Field, Strict, StrictBool, model_validator
from pydantic.config import JsonDict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.types import LocalPath

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
"""The addresses the server may listen on. Each one reaches this machine only."""


def _check_loopback(value: str) -> str:
    if value not in LOOPBACK_HOSTS:
        raise PydanticCustomError(
            "loopback_host",
            "{host} isn't a loopback address. Use 127.0.0.1, ::1 or localhost. To reach the "
            "room from elsewhere, put it behind your own proxy: see the guide Behind a proxy. "
            "Direct network access waits for a decision on remote access.",
            {"host": value},
        )
    return value


LoopbackHost = Annotated[
    str, AfterValidator(_check_loopback), Field(json_schema_extra={"enum": list(LOOPBACK_HOSTS)})
]
"""One of LOOPBACK_HOSTS."""

Port = Annotated[int, Strict(), Field(ge=0, le=65535)]
"""A TCP port, from 0 to 65535, where 0 picks a free one. Strict, so a quoted number or true is
an error, not a port."""

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOST = rf"(?:{_LABEL}(?:\.{_LABEL})*|\[[0-9A-Fa-f:.]+\])"
_PORT = r"(?:[1-9][0-9]{0,3}|[1-5][0-9]{4}|6[0-4][0-9]{3}|65[0-4][0-9]{2}|655[0-2][0-9]|6553[0-5])"
HOST_SHAPE = re.compile(rf"{_HOST}(?::{_PORT})?")
"""A host name, an IPv4 address or an IPv6 address in brackets, then a port from 1 to 65535."""
ORIGIN_SHAPE = re.compile(rf"https?://{_HOST}(?::{_PORT})?")
"""http:// or https://, then a host as in HOST_SHAPE, and nothing after it."""


def _check_bracketed(value: str) -> str:
    """The IPv6 address in brackets in `value`, if there is one, must be a real address."""
    if "[" in value:
        address = value[value.index("[") + 1 : value.index("]")]
        try:
            ipaddress.IPv6Address(address)
        except ValueError:
            raise PydanticCustomError(
                "ipv6_address",
                "{value} holds [{address}], which isn't an IPv6 address.",
                {"value": value, "address": address},
            ) from None
    return value


def _check_host(value: str) -> str:
    if HOST_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "allowed_host",
            "{value} isn't a host name. Write the name and, if you want, a port, such as "
            "room.example.org or room.example.org:8443, with no scheme, wildcard or path.",
            {"value": value},
        )
    return _check_bracketed(value)


def _check_origin(value: str) -> str:
    if ORIGIN_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "allowed_origin",
            "{value} isn't an origin. Write http:// or https://, the host and, if it isn't the "
            "default, the port, such as https://room.example.org, with no path or trailing /.",
            {"value": value},
        )
    return _check_bracketed(value)


def _check_proxy(value: str) -> str:
    try:
        network = ipaddress.ip_network(value, strict=True)
    except ValueError:
        raise PydanticCustomError(
            "trusted_proxy",
            "{value} isn't an address or a CIDR range. Write one such as 127.0.0.1, ::1 or "
            "10.0.0.0/8, with no bits set after the prefix.",
            {"value": value},
        ) from None
    if network.prefixlen == 0:
        raise PydanticCustomError(
            "trusted_proxy_everyone",
            "{value} would trust every address, which turns the check off. Name your proxy's "
            "address, such as 127.0.0.1.",
            {"value": value},
        )
    return value


AllowedHost = Annotated[
    str,
    AfterValidator(_check_host),
    Field(
        json_schema_extra={
            "pattern": f"^{HOST_SHAPE.pattern}$",
            "patternErrorMessage": "A host name and an optional port, such as room.example.org, "
            "with no scheme, wildcard or path.",
        }
    ),
]
"""A Host name the server answers to besides its own, with an optional port."""

AllowedOrigin = Annotated[
    str,
    AfterValidator(_check_origin),
    Field(
        json_schema_extra={
            "pattern": f"^{ORIGIN_SHAPE.pattern}$",
            "patternErrorMessage": "A full origin, such as https://room.example.org, with no "
            "path or trailing /.",
        }
    ),
]
"""An origin allowed to change state: a scheme, a host and an optional port."""

TrustedProxy = Annotated[
    str,
    AfterValidator(_check_proxy),
    Field(
        json_schema_extra={
            "allOf": [
                {
                    "pattern": r"^[0-9A-Fa-f:.]+(?:/[0-9]{1,3})?$",
                    "patternErrorMessage": "An IP address or a CIDR range, such as 10.0.0.0/8.",
                },
                {
                    "not": {"pattern": r"/0+$"},
                    "patternErrorMessage": "A range of /0 trusts everyone: name your proxy.",
                },
            ]
        }
    ),
]
"""An IP address or a CIDR range whose forwarded headers are believed. Never /0."""

RequestBytes = Annotated[int, Strict(), Field(ge=1024, le=64 * 1024 * 1024)]
"""A size in bytes, from 1 KiB to 64 MiB."""

Seconds = Annotated[float, Strict(), Field(gt=0, le=300, allow_inf_nan=False)]
"""A number of seconds, more than 0 and up to 300 (5 minutes)."""

IdleHours = Annotated[int, Strict(), Field(ge=1, le=168)]
"""A whole number of hours, from 1 to 168 (a week)."""


class TlsFiles(ConfigModel):
    """The certificate and private key the server's TCP listener serves TLS with. Set both, or
    neither for plain HTTP on loopback."""

    cert: LocalPath | None = Field(default=None, examples=["~/horkos-state/acme/tls/cert.pem"])
    """The certificate file, in PEM, with any intermediate certificates after it. It must be
    readable when the server starts."""

    key: LocalPath | None = Field(default=None, examples=["~/horkos-state/acme/tls/key.pem"])
    """The private key file, in PEM. The server refuses it when other users can read it, and
    never logs what it holds."""

    @model_validator(mode="after")
    def _both_or_neither(self) -> Self:
        if (self.cert is None) != (self.key is None):
            missing = "key" if self.key is None else "cert"
            raise PydanticCustomError(
                "tls_needs_both",
                "TLS needs both files, but {missing} isn't set. Set server.tls.{missing} too, "
                "or remove server.tls.",
                {"missing": missing, "key_path": f"server.tls.{missing}"},
            )
        return self


TLS_RULE_SCHEMA: JsonDict = {
    "anyOf": [
        {"properties": {"cert": {"type": "null"}, "key": {"type": "null"}}},
        {
            "required": ["cert", "key"],
            "properties": {"cert": {"type": "string"}, "key": {"type": "string"}},
        },
    ]
}
"""TlsFiles._both_or_neither in JSON Schema: both files set, or neither."""


class ServerSection(ConfigModel):
    """Where the room server listens, and whom it believes. It serves this machine only: to reach
    it from elsewhere, put it behind your own proxy."""

    host: LoopbackHost = Field(default="127.0.0.1", examples=["127.0.0.1", "::1", "localhost"])
    """The address the server listens on: 127.0.0.1, ::1 or localhost. Each reaches this
    machine only, so other machines on your network can't connect."""

    port: Port = Field(default=8787, examples=[8787])
    """The port the server listens on, from 1 to 65535, or 0 to pick a free one."""

    socket: LocalPath | None = Field(default=None, examples=["~/horkos-state/acme/room.sock"])
    """A Unix socket to listen on, for a reverse proxy, on Linux and macOS. Only your user can
    connect to it, so only your proxy and you reach the room. With a socket, the server listens on
    TCP too only when you set port. Windows refuses it when the server starts."""

    tls: Annotated[TlsFiles, Field(json_schema_extra=TLS_RULE_SCHEMA)] = Field(
        default_factory=TlsFiles
    )
    """TLS for the TCP listener, TLS 1.2 or later. Most setups leave TLS to the proxy instead."""

    allowed_hosts: tuple[AllowedHost, ...] = Field(default=(), examples=[["room.example.org"]])
    """Host names the server answers to besides its own, such as your proxy's public name. A
    name alone matches it on any port. Any other Host is refused, which stops DNS rebinding."""

    allowed_origins: tuple[AllowedOrigin, ...] = Field(
        default=(), examples=[["https://room.example.org"]]
    )
    """Web origins allowed to change state besides the server's own, such as
    https://room.example.org behind your proxy. Requests from any other web page are refused."""

    trusted_proxies: tuple[TrustedProxy, ...] = Field(default=(), examples=[["127.0.0.1"]])
    """Addresses or CIDR ranges of your proxies. Their X-Forwarded-For, X-Forwarded-Proto and
    X-Forwarded-Host headers are believed; anyone else's are ignored, so no client can fake its
    address."""

    trust_socket_proxy: StrictBool = Field(default=False, examples=[True])
    """Believe the forwarded headers of whoever connects on the socket. Turn it on when your
    proxy is what connects there."""

    max_request_bytes: RequestBytes = Field(default=1024 * 1024, examples=[1048576])
    """The largest request body the server reads, from 1 KiB to 64 MiB. A larger one is
    refused with 413."""

    shutdown_timeout: Seconds = Field(default=10, examples=[10])
    """How long the server waits, in seconds, for requests in progress when it stops, from just
    over 0 to 300. Requests still running then are cut off."""

    session_idle_hours: IdleHours = Field(default=12, examples=[12])
    """How long a browser signed in with horkos open stays signed in while unused, in hours, from
    1 to 168. It also ends when you sign out, rotate the token or stop the server. There's no
    setting to turn the access token off, to keep it past a server start, or to put it in a URL:
    each would let a web page or another user on this machine drive the room."""
