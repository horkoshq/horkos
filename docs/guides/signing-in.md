---
title: Signing in
description: "How the room knows a call comes from you: the access token the CLI uses, horkos open for a browser, scripts and curl, proxies and SSH, what each refusal means, and what this protects against."
---

# Signing in

The room server makes a new password, the access token, each time it starts, keeps it in a file only you can read, and answers only calls that carry it or a browser session made from it.

## Why a server on your own machine needs a password

**Other people share your machine.** A server, a lab computer or a family laptop can have other accounts. Every one of them can connect to a port on `127.0.0.1`. Without a password, any of them could drive your room, and the room starts agents that have a shell.

**Web pages can reach your machine too.** Any page you visit can make your browser send requests to `127.0.0.1`. The room already refuses names and origins it doesn't know, but a password means a page that slips past those checks still gets nothing.

**Loopback isn't private.** `127.0.0.1` keeps the network out, nothing more. Everything running on the machine, as any user, can reach it. The password is what tells your calls apart from theirs.

## Day to day

- **The CLI and the desktop app:** nothing to do. They read the token from the state folder and send it with every call.
- **A browser:** run `horkos open`. It opens the room's sign-in page, signed in, and prints the link if no browser opens.

You never type the token, and it changes at every start, so there is nothing to remember.

## What happens when you run horkos open

1. `horkos open` finds the running server through its [state folder](../reference/state-folder.md), reads the access token, and asks the server for a sign-in code.
2. The server makes a one-time code that works once, within 60 seconds.
3. `horkos open` opens `http://127.0.0.1:<port>/sign-in#code=horkos_code_…` in your browser. The code is after `#`, in the part of an address that browsers never send to a server, so it doesn't reach any log.
4. The sign-in page removes the code from the address bar before it does anything else, so your history doesn't keep it.
5. The page sends the code to the server, which spends it and answers with a browser session.
6. The page keeps the session in the browser's storage for that exact address and port, and says "Signed in to this room. You can close this tab."

A session lasts until it goes unused for `server.session_idle_hours` (12 by default), you sign out, the token is rotated or the server stops. The room never uses cookies, so no other program on another port receives your session.

## Scripts and curl

Send the token in an `Authorization` header, read fresh from its file each time, since it changes at every start:

```console
$ curl -H "Authorization: Bearer $(cat "$(horkos token path)")" http://127.0.0.1:8787/api/auth/session
{"via": "token", "sessions": 0}
```

On a Unix socket, add `--unix-socket <path>` and use `http://localhost/...`. Never put the token in the address: `?access_token=` is refused with 400, because logs and shell history keep addresses. In Python, the same header goes on each request:

```python
from pathlib import Path
import urllib.request

token = Path("<state folder>/access-token").read_text().strip()
request = urllib.request.Request(
    "http://127.0.0.1:8787/api/auth/session",
    headers={"Authorization": f"Bearer {token}"},
)
```

`horkos token check` tests the whole path: that a server runs, that the token file is safe, and that the server takes the token.

## Through a proxy or SSH

A sign-in code works in any browser that can reach the room. On the machine that runs the server, print a link for the address the other browser uses, and open it there within a minute:

```console
$ horkos open --print --url https://room.example.org
Open this link to sign a browser in to the room:
  https://room.example.org/sign-in#code=horkos_code_…

It works once, within 60 seconds. Open it on the machine whose browser should be signed in. It's safe to paste into your own browser, and nowhere else.
```

`--url` must be the server's own address or a name in `server.allowed_hosts`; any other is refused before a code is made. Over SSH, forward the same port number, `ssh -L 8787:127.0.0.1:8787 <server>`, run `horkos open --print` there, and open the link on your own machine. A different local port is another address, which the server refuses. [Behind a proxy](behind-a-proxy.md) covers the proxy's side.

## "It says unauthorized"

| You see | Why | Fix |
| --- | --- | --- |
| `This request needs the room's access token.` (401, `auth.missing`) | The call carried no token or session. | From a browser, run `horkos open`. From a script, send the header above. |
| `The access token or session isn't this server's.` (401, `auth.invalid`) | The server restarted, or the token was rotated, since the token was read. | Run the command again; in a browser, `horkos open`. |
| `This browser session ended after 12 hours unused.` (401, `auth.session-expired`) | The tab went unused for `server.session_idle_hours`. | Run `horkos open`. |
| `A credential goes in the Authorization header, never in the address` (400, `auth.in-url`) | The token was in a query string or path. | Send it as a header, and run `horkos token rotate` if the address was shared. |
| `This sign-in link was already used or is more than a minute old.` | The link was opened twice, or late. | Run `horkos open` again. |
| `No server runs for this project.` (`client.no-server`) | The CLI found no server holding the state folder. | Start one with `horkos serve`. |
| `The access token at <path> isn't safe to use` (`client.token-unsafe`) | Others can read the file, it's a link, or another user owns it. | Stop the server, check who else could have read it, and start it again: it writes a new token. |

Every error ends with its code; [Errors](../reference/errors.md) lists them all.

## Rotating a leaked token

If the token was pasted somewhere, or you think another program read it, run:

```console
$ horkos token rotate
Make a new access token and sign out 1 browser session(s)? [y/N] y
Made a new access token and signed out 1 browser session(s). The CLI and desktop app read the new one themselves. Run horkos open to sign a browser in again.
```

The old token and every browser session stop working at once. Restarting the server does the same. In a script, add `--yes`.

## What this protects against, and what it doesn't

| Who | Can they drive the room? |
| --- | --- |
| Another machine on the network | No: the server listens on this machine only. |
| A web page in your browser | No: it can't read the token file. A rebound host gets 421, a cross-site change gets 403, and every other call needs a credential it doesn't have. |
| Another user on this machine | No: the token file and the state folder are readable by you alone. |
| A program of another user listening on another port | It can't get a session: sessions aren't cookies, so nothing is sent to it. |
| Someone with a sign-in link you pasted somewhere | Only within 60 seconds, and only if you haven't used it. |
| **A program running as your own user, including the agents Horkos starts** | **Yes: it could read the file, as it could read your SSH keys.** Horkos limits this in other ways: agents get a scrubbed environment, the guard keeps them out of the state folder, and the Docker runtime isolates them. The full threat model is coming. |

On Linux and macOS, the file is owner-only (0600). On Windows, it takes the protection of the state folder in your profile, so the server writes it only in the standard state folder or one you made.

A script injected into the room's own page could read the browser session. The room's strict Content-Security-Policy, which allows no inline script and nothing from other sites, is what stops that.

## Why there's no way to turn it off

No setting turns the token off, makes it outlive a start, or lets it go in an address. A switch like that gets copied from a forum post into a config and stays there, and then every program and page on the machine can start agents with a shell. Keeping it costs one command for a browser and nothing for anything else. [ADR-0009](../adr/0009-local-access-token.md) records the decision.
