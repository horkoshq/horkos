---
title: "ADR-0009: Local access token"
description: "Every call to the room server carries a credential: a new 256-bit access token at each start, in an owner-only file, sent as a Bearer header, with one-time sign-in codes that give a browser its own session. No cookies, and no setting turns it off."
status: Accepted
date: 2026-12-13
---

# ADR-0009: Local access token

**Status:** Accepted. **Date:** 13 Dec 2026.

## Context and problem

Whoever can call the room can, sooner or later, give GO, start agents that have a shell, and read the whole history. [ADR-0007](0007-room-server-security-model.md) keeps the network out: the server listens on this machine only, and refuses hosts and origins it doesn't know. That still leaves everything on this machine. Another user's program can connect to a loopback port, and any web page can make your browser send requests to `127.0.0.1`. The Host and Origin checks stop the browser attacks they know about. They don't prove that a call comes from the operator.

The question is how every call proves that, in a way the operator never has to think about day to day, that works for the CLI, the desktop app, a browser and a script, and that a mistake can't turn off.

## Decision drivers

- Every route but a few harmless ones needs a credential, checked in one place.
- The CLI and the desktop app need no setup; a browser signs in with one command.
- No credential in a URL, a log, an error, `--json` output, `server.json` or a backup.
- A credential stolen once stops working soon: at the next start, after a rotation, or within a minute for a sign-in link.
- No setting that turns the check off or weakens it.
- Honest limits: say what isn't protected.

## Options considered

### No auth: rely on loopback and the Host and Origin checks

- Good: nothing to set up.
- Bad: loopback isn't private. Every user and every program on the machine can connect, and a browser bug or a check we missed would expose a shell.

### A static token in horkos.yaml

- Good: easy to script.
- Bad: `horkos.yaml` is committed, reviewed, pasted into issues and backed up. A token that never changes stays useful to whoever saw it, forever.

### A session cookie

- Good: the usual way to keep a browser signed in.
- Bad: cookies aren't isolated by port (RFC 6265, section 8.5). Another user's program on `127.0.0.1:9999` receives every cookie your browser holds for `127.0.0.1`, a Horkos session included, as soon as you open one of its pages. Two rooms on two ports would overwrite each other's cookie. And the browser sends cookies by itself, which is what makes cross-site request forgery possible.

### A Bearer token, with one-time codes for browsers

- Good: a header that only code which holds the value can send. Browsers keep their session in `localStorage`, which is scoped to scheme, host and port. The token can change at every start because the CLI reads it from a file.
- Bad: a script injected into the room's page could read `localStorage`. OWASP's session cheat sheet advises against keeping session tokens there for that reason. A browser needs one command to sign in.

## Decision

Chosen: a Bearer token, with one-time codes for browsers, because it gives every client a credential no other program or page is handed automatically, without cookies.

**The credentials.** All three go in `Authorization: Bearer <value>`, and all three formats are in `TOKEN_FORMATS`, so the log filter masks one that slips into a log and the config guard refuses one pasted into `horkos.yaml`.

| Credential | Format | Where it lives | Lifetime |
| --- | --- | --- | --- |
| Access token | `horkos_local_` + 43 URL-safe characters (256 bits) | `<state folder>/access-token`, readable by you alone. The CLI, the desktop app and scripts read it there. | From one start to the next, or a `horkos token rotate`. |
| Sign-in code | `horkos_code_` + 22 characters (128 bits) | Made by `horkos open`, sent to the browser in the URL fragment (`#code=`), which browsers never send to a server. | 60 seconds, one use. |
| Session | `horkos_session_` + 43 characters | The browser's `localStorage` under `horkos.session`, for that exact origin. | Until unused for `server.session_idle_hours` (12 by default, 1 to 168), sign-out, rotation or stop. |

The server keeps SHA-256 digests only, in memory, and compares them with `hmac.compare_digest`. Codes and sessions end at a restart, on purpose. The token file is written atomically (an `O_EXCL` 0600 temporary file, then `os.replace`), and checked afterwards: on Linux and macOS, mode 0600 and owned by you; on Windows, in your profile's standard state folder or one you made. The server writes it after taking the lock and opening the ledger, and before it listens; it can't start without it (`auth.cant-write-token`, exit 1). It removes the file after the listeners close and before it releases the lock. A file left by a crash is harmless: no server accepts it, and the next start replaces it.

**The chain.** The `access` step joins the chain after `origin_check`, so a rebound host (421) or a cross-site change (403) is refused before any credential is looked at, and those refusals never reveal whether a credential was right:

1. request_id
2. proxy
3. host_check
4. origin_check
5. **access**: refuses a credential in the query string or path with 400, a request with none with 401 and `WWW-Authenticate: Bearer realm="horkos"`, and a wrong or expired one with 401 and `error="invalid_token"`. A browser session asking for what only the token may do gets 403. It decides from the route the router matched, never from the raw path, so no spelling of a path skips it, and an unknown path gets 401, not 404.
6. limits
7. security_headers
8. errors

Four routes are open: `GET /healthz`, `GET /sign-in`, `GET /sign-in.js` and `POST /api/auth/session`, the last of which takes a sign-in code. Only the access token makes sign-in codes or rotates the token.

**WebSockets.** A browser can't set headers on a WebSocket handshake. So an upgrade with no `Authorization` header passes the access step only when it carries an `Origin` that `origin_check` already accepted, and its route is marked `websocket_route`. That handler's first act is `authenticate_websocket()`, which waits 5 seconds for `{"type": "auth", "token": ...}` and otherwise closes with 4401. An upgrade with neither header nor `Origin` gets 401. A test walks the route table and holds every marked route to this.

**What this protects against, and what it doesn't.**

| Who | Can they drive the room? |
| --- | --- |
| Another machine on the network | No: the server listens on this machine only ([ADR-0007](0007-room-server-security-model.md)). |
| A web page in your browser | No: it can't read the token file. A rebound host gets 421, a cross-site change gets 403, and every other call needs a credential it doesn't have. |
| Another user on this machine | No: the token file and the state folder are readable by you alone. |
| A program of another user listening on another port | It can't get a session: sessions aren't cookies, so nothing is sent to it. |
| Someone with a sign-in link you pasted somewhere | Only within 60 seconds, and only if you haven't used it. |
| **A program running as your own user, including the agents Horkos starts** | **Yes: it could read the file, as it could read your SSH keys.** Horkos limits this in other ways: agents get a scrubbed environment (P1.8-2), the guard keeps them out of the state folder (P1.12), and the Docker runtime isolates them (P1.9-2). The full threat model comes with P5.9-1. |

**No cookies.** For the two reasons above: no port isolation, and browsers send them unasked. The room sets none and reads none.

**No off switch.** No setting turns the check off, makes the token outlive a start, or puts it in a URL, as with every other check in ADR-0007. An off switch would be copied from a forum post into a config, and stay there, and every program and page on the machine could then drive agents with a shell. The cost of the check is one command for a browser and nothing for anything else.

## Consequences

- Good: a call from another user, another program's port or a web page can't drive the room, and every refusal says what to run.
- Good: a token copied once is useless after the next start or a rotation, and a sign-in link after a minute or one use.
- Bad: a script injected into the room's page could read the session from `localStorage`. The strict Content-Security-Policy of ADR-0007 (`default-src 'self'`, no inline script) is what stops injection; the sign-in page follows it, and the web app must too.
- Bad: a program running as you can read the token file. This ADR doesn't change that; the table names what does.
- Bad: behind a proxy that logs in with HTTP basic auth, the browser can't send the proxy's login and the room's session at once: both use the `Authorization` header, and a header the page sets takes the place of the one the browser keeps (Fetch standard, HTTP-network-or-cache fetch). The sign-in page sends no header of its own, so it signs in through such a proxy. The web app's calls will need a proxy login kept in the proxy's own cookie, or client certificates. [Behind a proxy](../guides/behind-a-proxy.md) says so.
- Watch: P4.14 brings named operators and remote login. Then a credential names a person, not just "the operator on this machine", and remote browsers sign in without a command on the server. That needs a new ADR, or one that supersedes this.

## Links

- [RFC 6750: Bearer Token Usage](https://www.rfc-editor.org/rfc/rfc6750.html): sections 2.1 (the header), 2.3 (no tokens in the query string) and 3 (`WWW-Authenticate`, `invalid_token`, `invalid_request`, `insufficient_scope`), checked 13 Dec 2026.
- [RFC 6265, section 8.5: weak confidentiality](https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5): cookies don't provide isolation by port, checked 13 Dec 2026.
- [HTML: Web storage](https://html.spec.whatwg.org/multipage/webstorage.html): `localStorage` is per origin, checked 13 Dec 2026.
- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [HTML5 Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html): the advice against session tokens in `localStorage`, weighed above, checked 13 Dec 2026.
- [Fetch: HTTP-network-or-cache fetch](https://fetch.spec.whatwg.org/#http-network-or-cache-fetch), steps 8.3 and 8.21: which credentials a request sends, checked 13 Dec 2026.
- [RFC 6455, section 7.4.2](https://www.rfc-editor.org/rfc/rfc6455.html#section-7.4.2): close codes 4000 to 4999 are for applications, checked 13 Dec 2026.
- [aiohttp: middlewares](https://docs.aiohttp.org/en/stable/web_advanced.html#middlewares), [WebSockets](https://docs.aiohttp.org/en/stable/web_reference.html#websocketresponse) and [the client](https://docs.aiohttp.org/en/stable/client_reference.html), checked 13 Dec 2026.
- Python's [secrets](https://docs.python.org/3/library/secrets.html), [hmac.compare_digest](https://docs.python.org/3/library/hmac.html#hmac.compare_digest) and [webbrowser](https://docs.python.org/3.13/library/webbrowser.html), checked 13 Dec 2026.
- The user's guide: [Signing in](../guides/signing-in.md). The server's model: [ADR-0007](0007-room-server-security-model.md).
