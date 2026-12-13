---
title: "ADR-0007: The room server's security model"
description: "The room server listens on this machine only, refuses hosts and origins it doesn't know, sends no CORS headers, and leaves TLS, logins and rate limits to a proxy the operator runs."
status: Accepted
date: 2026-12-12
---

# ADR-0007: The room server's security model

**Status:** Accepted. **Date:** 12 Dec 2026.

## Context and problem

The room server (`horkos serve`, package `horkos.server`) is the HTTP server that the web app (P4.1), the desktop app and the CLI talk to. Behind it are the ledger and, from P1.8 on, agents that have a shell on the operator's machine. Anyone who can make it act can do what the operator's account can do.

It has no login yet: the access token comes with P1.1-7, and the full threat model with P5.9-1. The question is what the server does now, before both, so that starting it never exposes the room, and what it leaves to others.

What it protects, and from whom:

- **The ledger and the agents**, from other machines on the network, from web pages open in the operator's browser, and from other users on the same machine.
- **The operator's secrets in transit and at rest**: tokens in query strings, headers or bodies must never reach a log, and errors must never show paths, versions or tracebacks.

Out of scope here, as in SECURITY.md: an attacker who already runs code as the operator.

## Decision drivers

- Starting the server must never open the room to the network, whatever the config says.
- A web page must not be able to drive the room, even though browsers send it requests to `127.0.0.1`.
- No setting may turn a security check off. Settings may only widen a check to names the operator lists.
- Remote use must be possible now, without Horkos owning TLS and logins before it is ready to.
- Every check is small, ordered and tested by an attack it stops.

## Options considered

### Bind any address, with a token

- Good: remote use with no other software.
- Bad: the token doesn't exist yet (P1.1-7), and Horkos would own TLS, login and rate limits on day one. A mistake there exposes a shell.

### Loopback only, with remote use through the operator's proxy

- Good: nothing on the network can reach the server. Proxies such as Caddy and nginx already do TLS, logins and rate limits well.
- Bad: remote use needs a proxy and some config. The guide gives both.

### Loopback only, with CORS for other origins

- Good: pages on other sites could call the room.
- Bad: CORS is a way to share responses, not a protection. Every origin it allows can read the room's data. The room has no page on another site that needs it.

## Decision

Chosen: loopback only, with remote use through the operator's proxy, because it keeps the network out until remote access is decided (P4.14), and reuses proxies that already own TLS and logins.

- **Listeners.** TCP binds `127.0.0.1`, `::1` or `localhost` only. The config refuses any other host, and `horkos serve` checks again before binding. The message points to the proxy guide and says that direct network access waits for a decision on remote access. Optional TLS (`server.tls`) uses Python's default server settings, TLS 1.2 or later, and refuses a private key that other users can read. On Linux and macOS, `server.socket` serves on a Unix socket created owner-only (0600), in a folder made owner-only (0700). A socket left by a dead server is removed only once nothing answers on it. Windows has no socket for the server.
- **The chain.** Every request passes these steps, in order:
  1. **request_id** gives it a random 128-bit id, for its log lines and the `X-Request-Id` header. An id the client sends is kept only from a trusted proxy, so a client can't pass its lines off as another's.
  2. **proxy** believes `X-Forwarded-For`, `-Proto` and `-Host`, or `Forwarded`, only from a peer in `server.trusted_proxies`, or from the socket with `server.trust_socket_proxy`. It stops a client faking its address, scheme or host. A range that covers every address is refused.
  3. **host_check** answers only the server's own names with its port, `localhost` on the socket, and `server.allowed_hosts`. Behind a trusted proxy, the `Host` the proxy sent and its `X-Forwarded-Host` must both pass, since a rebound page may set the second. Anything else gets 421. This stops DNS rebinding, where a hostile domain is pointed at `127.0.0.1`.
  4. **origin_check** refuses with 403 a POST, PUT, PATCH, DELETE or WebSocket upgrade whose `Origin` isn't the server's own or in `server.allowed_origins`, or that is marked `Sec-Fetch-Site: cross-site` without an allowed `Origin`. This stops cross-site request forgery and WebSocket hijacking. A request with neither header isn't from a browser page, and passes: the token will guard those.
  5. **limits** refuses with 413 a body over `server.max_request_bytes`, 1 MiB by default. This stops memory exhaustion.
  6. **security_headers** puts a strict CSP, `nosniff`, `no-referrer`, COOP and CORP `same-origin`, a Permissions-Policy that turns every unused feature off, and `no-store` on every response. HSTS goes on only over TLS, and the `Server` header is removed. The headers stop framing, sniffing, leaks through Referer and caching. One hook, `extend_csp`, may add sources for the web app, and refuses locked directives and wildcards.
  7. **errors** turns every error into an RFC 9457 problem detail. A failure says "Something went wrong on the server." with the request id; its traceback goes to the log only.
- **No CORS.** The server never sends `Access-Control-Allow-*` headers, so no page on another site can read a response.
- **Logs.** Logs are written field by field: method, path without query, status, duration, client and request id. They never hold headers, bodies, query strings or cookies.
- **What the proxy owns.** TLS for the network, logins and rate limits. The guide [Behind a proxy](../guides/behind-a-proxy.md) shows Caddy and nginx on the socket, with basic auth.

## Consequences

- Good: a fresh `horkos serve` can't be reached from the network, and a web page can't drive it. Each attack above has a test in `server/tests/server/test_security.py`.
- Good: remote use works today with software people already run and trust.
- Bad: remote use needs a proxy, a certificate and a login set up by the operator. Programs on the same machine can still reach a TCP port until the token (P1.1-7) lands. The socket avoids that on Linux and macOS.
- Bad: a few errors that aiohttp raises while parsing a malformed request are answered before the chain runs, so they lack the problem detail and carry aiohttp's own `Server` header. They reveal no path or traceback.
- Watch: P1.1-7 adds the access token to this chain. P5.9-1 publishes the full threat model. P4.14 decides direct network access. Each needs a new ADR, or one that supersedes this.

## Links

- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html), checked 12 Dec 2026.
- [RFC 9110, section 15.5.20: 421 Misdirected Request](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.20), checked 12 Dec 2026.
- [RFC 6797: HTTP Strict Transport Security](https://www.rfc-editor.org/rfc/rfc6797.html), checked 12 Dec 2026.
- [OWASP HTTP Headers Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html), checked 12 Dec 2026.
- [MDN: Origin](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Origin) and [web.dev: Fetch Metadata](https://web.dev/articles/fetch-metadata), checked 12 Dec 2026.
- [NCC Group: Preventing DNS rebinding attacks](https://github.com/nccgroup/singularity/wiki/Preventing-DNS-Rebinding-Attacks), checked 12 Dec 2026.
- [aiohttp: graceful shutdown](https://docs.aiohttp.org/en/stable/web_advanced.html#graceful-shutdown), checked 12 Dec 2026.
- [Behind a proxy](../guides/behind-a-proxy.md), the guide this ADR points to.
- The access token is added by [ADR-0009](0009-local-access-token.md).
