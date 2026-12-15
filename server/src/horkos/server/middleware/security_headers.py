"""Step 7, security_headers: the headers that tell a browser to lock the room's pages down.

What it protects against: other sites framing the room (clickjacking), loading its responses as
scripts or styles, reading it through a shared window, or a browser guessing a JSON body is HTML.
Also leaks: of the room's address in a Referer, of a response in a shared cache, and of the
server's software and version in a Server header, which is removed. HSTS is sent only over the
server's own TLS: RFC 6797 forbids it over plain HTTP, and behind your proxy it's the proxy's.

It runs as each response is prepared (aiohttp's on_response_prepare), not as a wrapper, so it
reaches every response: the refusals of the steps before it, 404 and 405, WebSocket handshakes and
streamed responses. No setting turns a header off. The web app (P4.1) may add sources to the
Content-Security-Policy through one hook, extend_csp(), and nothing else.

A route that sends a file someone uploaded asks for the sandbox in one way only: it sets
`response[SANDBOXED] = True` before preparing it. That response then gets SANDBOX_CSP instead of
the room's page policy, and no extend_csp() addition: default-src 'none' loads nothing, and a
sandbox with no flags sets every sandboxing flag, scripts, forms, popups and the origin's among
them, so even a file opened in place can't run a script, load anything, or act as the room's
origin. Sources, checked 15 Dec 2026: https://www.w3.org/TR/CSP3/#directive-sandbox,
https://html.spec.whatwg.org/multipage/browsers.html#parse-a-sandboxing-directive and
https://www.w3.org/TR/CSP3/#directive-default-src
Sources, checked 12 Dec 2026: https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html,
https://owasp.org/www-project-secure-headers/ and https://www.rfc-editor.org/rfc/rfc6797.html
"""

from aiohttp import web

BASE_CSP: dict[str, tuple[str, ...]] = {
    "default-src": ("'self'",),
    "frame-ancestors": ("'none'",),
    "base-uri": ("'none'",),
    "form-action": ("'self'",),
}
LOCKED = frozenset({"frame-ancestors", "base-uri"})
"""Directives that stay 'none': no page may frame the room or move its base URL."""

PERMISSIONS_POLICY = (
    "accelerometer=(), autoplay=(), bluetooth=(), camera=(), display-capture=(), geolocation=(), "
    "gyroscope=(), hid=(), magnetometer=(), microphone=(), midi=(), payment=(), serial=(), "
    "usb=(), xr-spatial-tracking=()"
)
"""Every powerful browser feature the room never uses, turned off."""

STATIC = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": PERMISSIONS_POLICY,
    "Cache-Control": "no-store",
}
"""The headers that never change. Every response is an API response, so none is cached; the
web app (P4.1) decides caching for its own files."""

HSTS = "max-age=31536000"
"""A year, for this host only: includeSubDomains would bind every other name under it."""

NO_ADDITIONS: dict[str, tuple[str, ...]] = {}
CSP_SOURCES = web.AppKey("horkos.csp_sources", dict[str, tuple[str, ...]])
"""The sources extend_csp() added, by directive."""

SANDBOXED = web.ResponseKey("horkos.sandboxed", bool)
"""Set True on a response that sends a file's bytes, to give it SANDBOX_CSP."""
SANDBOX_CSP = "default-src 'none'; sandbox"


def extend_csp(app: web.Application, directive: str, *sources: str) -> None:
    """Add `sources` to `directive` of the app's Content-Security-Policy, before the app starts.

    Raises ValueError for a locked directive or a wildcard source: the hook only adds what a
    page needs, and can't open the room to every site.
    """
    if directive in LOCKED or any(source.strip() in ("*", "'unsafe-eval'") for source in sources):
        raise ValueError(f"{directive} {' '.join(sources)} would weaken the policy")
    added = app.setdefault(CSP_SOURCES, {})
    added[directive] = (*added.get(directive, ()), *sources)


def content_security_policy(added: dict[str, tuple[str, ...]]) -> str:
    """The policy: BASE_CSP with `added`'s sources after each directive's own."""
    directives = {name: (*BASE_CSP.get(name, ()), *added.get(name, ())) for name in BASE_CSP}
    directives |= {name: sources for name, sources in added.items() if name not in BASE_CSP}
    return "; ".join(f"{name} {' '.join(sources)}" for name, sources in directives.items())


async def add_security_headers(request: web.Request, response: web.StreamResponse) -> None:
    """The response-prepare hook: every header above, and no Server header; the sandbox's policy
    for a response marked SANDBOXED."""
    headers = response.headers
    headers.popall("Server", None)
    added = request.app.get(CSP_SOURCES, NO_ADDITIONS)
    sandboxed = response.get(SANDBOXED, False)
    headers["Content-Security-Policy"] = (
        SANDBOX_CSP if sandboxed else content_security_policy(added)
    )
    headers.update(STATIC)
    transport = request.transport
    if transport is not None and transport.get_extra_info("sslcontext") is not None:
        headers["Strict-Transport-Security"] = HSTS
