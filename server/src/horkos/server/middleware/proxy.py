"""Step 2, proxy: who the client is, and over which scheme and host it came.

What it protects against: a client faking its address, scheme or host. X-Forwarded-For, -Proto
and -Host, or Forwarded (RFC 7239), are believed only from a peer in server.trusted_proxies, or on
the Unix socket with server.trust_socket_proxy; anyone else's are ignored, so the logs and the later
checks see the real peer. The client is the last X-Forwarded-For address not one of your proxies.
"""

import ipaddress
from dataclasses import dataclass
from typing import cast

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from horkos.config import ServerSection
from horkos.server.context import REQUEST

type Address = ipaddress.IPv4Address | ipaddress.IPv6Address
SOCKET_PEER = "unix"  # The address of a socket peer, which has no IP address.


def on_socket(request: web.BaseRequest) -> bool:
    """Whether the request came over the Unix socket."""
    return isinstance(
        request.transport and request.transport.get_extra_info("sockname"), str | bytes
    )


def peer(request: web.BaseRequest) -> str:
    """The address of whatever connected: the client, or your proxy."""
    name = request.transport and request.transport.get_extra_info("peername")
    return str(cast(tuple[str, int], name)[0]) if isinstance(name, tuple) else SOCKET_PEER


def _address(text: str) -> Address | None:
    """The IP address in one X-Forwarded-For or Forwarded for= value, without quotes or a port."""
    text = text.strip().strip('"')
    text = text[1 : text.find("]")] if text.startswith("[") else text
    text = text.split(":")[0] if text.count(":") == 1 else text
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _values(request: web.BaseRequest, header: str, key: str) -> list[str]:
    """Each value in `header`, split at commas, or else each Forwarded element's `key`."""
    found = [part.strip() for part in ",".join(request.headers.getall(header, [])).split(",")]
    return [each for each in found if each] or [e[key] for e in request.forwarded if key in e]


@dataclass(frozen=True, slots=True)
class Trust:
    """Which peers' forwarded headers the server believes."""

    networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    socket: bool

    @classmethod
    def of(cls, server: ServerSection) -> "Trust":
        networks = tuple(ipaddress.ip_network(each) for each in server.trusted_proxies)
        return cls(networks, server.trust_socket_proxy)

    def covers(self, address: Address | None) -> bool:
        return address is not None and any(address in network for network in self.networks)

    def trusts(self, request: web.BaseRequest) -> bool:
        """Whether the peer is a trusted proxy."""
        return self.socket if on_socket(request) else self.covers(_address(peer(request)))

    def client(self, request: web.BaseRequest) -> str:
        """The client: from the right, the first address that isn't a trusted proxy."""
        found = peer(request)
        for address in map(_address, reversed(_values(request, "X-Forwarded-For", "for"))):
            found = str(address) if address is not None else found
            if not self.covers(address):  # Not a proxy of yours, or not an address: stop.
                break
        return found


def proxy(server: ServerSection) -> Middleware:
    """The middleware: works out the client, scheme and host, and hands on a request with them."""
    trust = Trust.of(server)

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        facts = request[REQUEST]
        facts.client, facts.scheme, facts.host = peer(request), request.scheme, request.host
        if trust.trusts(request):
            facts.client = trust.client(request)
            scheme = ["", *_values(request, "X-Forwarded-Proto", "proto")][-1].lower()
            facts.scheme = scheme if scheme in ("http", "https") else facts.scheme
            facts.host = [facts.host, *_values(request, "X-Forwarded-Host", "host")][-1]
        clone = request.clone(remote=facts.client, scheme=facts.scheme, host=facts.host)
        return await handler(clone)

    return middleware
