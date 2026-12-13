---
title: Behind a proxy
description: "Reach the room server from other machines through your own reverse proxy, which owns TLS and logins, with Caddy and nginx examples."
---

# Behind a proxy

The room server listens on this machine only: on a loopback address, or on a Unix socket. It refuses any other address. Its [access token](signing-in.md) proves a call comes from you on this machine; it isn't a login for the network. To reach the room from another machine, such as a laptop on the road or a teammate's browser, put it behind a reverse proxy that you run: the proxy faces the network, and the server faces only the proxy.

Direct network access, with Horkos's own logins for named people, waits for a decision on remote access. Until then, this guide is the way. The security model behind it is [ADR-0007](../adr/0007-room-server-security-model.md).

## The rule: the proxy must authenticate

Anyone who gets through the proxy can do what the room can do, and the room runs agents with a shell on your machine. So the proxy owns three things:

- **TLS**, so passwords and the room's traffic are encrypted on the network.
- **Logins**, such as basic auth, single sign-on or client certificates. A proxy without one opens the room to everyone who can reach it.
- **Rate limits**, if you want them.

## Set up the room server

On Linux and macOS, serve the room on a Unix socket that only your user can open, and run the proxy as the same user. In `horkos.yaml`, for a room that people reach at `https://room.example.org`:

```yaml
server:
  socket: ~/horkos-state/acme/room.sock
  allowed_hosts:
    - room.example.org
  allowed_origins:
    - https://room.example.org
  trust_socket_proxy: true
```

- `socket` makes the server listen on that socket instead of TCP. It creates the socket owner-only (0600).
- `allowed_hosts` lets the server answer to your proxy's public name. Any other `Host` gets 421.
- `allowed_origins` lets pages from that origin change state and open WebSockets. Any other origin gets 403.
- `trust_socket_proxy` makes the server believe the proxy's `X-Forwarded-For`, `-Proto` and `-Host`, so the logs show the real client. Only your user can connect to the socket, so only your proxy can send them.

Then start it: `horkos serve`. It prints `Horkos is listening on` and the socket's path.

Windows has no Unix socket for the server: keep the default `127.0.0.1`, point the proxy at `http://127.0.0.1:8787`, and set `trusted_proxies: [127.0.0.1]` instead of `trust_socket_proxy`. Any program on the machine can then connect to that port.

## Caddy

Caddy gets a certificate for `room.example.org` by itself, passes WebSocket upgrades through, keeps the `Host` header, and sets `X-Forwarded-For`, `-Proto` and `-Host`, ignoring any a client sent. Make the password hash with `caddy hash-password`, then use this `Caddyfile`, with your user name and hash:

```caddyfile
room.example.org {
	basic_auth {
		dana $2a$14$replace.this.with.the.hash.from.caddy.hash-password
	}
	reverse_proxy unix//home/dana/horkos-state/acme/room.sock
}
```

`basic_auth` needs Caddy 2.8 or later. The socket's path is absolute: Caddy doesn't expand `~`.

## nginx

nginx needs a few headers set by hand. It sends its own name as `Host` unless told to keep the client's, and it passes WebSocket upgrades only when asked. Make the password file with `htpasswd -c -B /etc/nginx/horkos.htpasswd dana`, then:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 443 ssl;
    server_name room.example.org;
    ssl_certificate     /etc/ssl/acme/room.example.org.crt;
    ssl_certificate_key /etc/ssl/acme/room.example.org.key;

    auth_basic           "Horkos";
    auth_basic_user_file /etc/nginx/horkos.htpasswd;

    location / {
        proxy_pass http://unix:/home/dana/horkos-state/acme/room.sock:;
        proxy_http_version 1.1;
        proxy_set_header Host              $host;
        proxy_set_header X-Forwarded-For   $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host  $host;
        proxy_set_header Upgrade           $http_upgrade;
        proxy_set_header Connection        $connection_upgrade;
    }
}
```

`X-Forwarded-For $remote_addr` replaces whatever the client sent, so no client can add an address of its own. nginx must run as your user to open the socket, or you can put both in a group and widen the socket folder to that group yourself.

## Check it

From another machine, a request with your password reaches the room:

```console
$ curl -i -u dana https://room.example.org/healthz
HTTP/2 200
content-type: application/json; charset=utf-8
x-request-id: 3f0c9a5e1d7b4c2a8e6f1b0d9c7a5e3f

{"status": "ok"}
```

Without it, the proxy refuses before the room sees anything:

```console
$ curl -i https://room.example.org/healthz
HTTP/2 401
```

And on the machine itself, a name the server doesn't answer to gets 421, even on the socket, before any token is looked at:

```console
$ curl -i --unix-socket ~/horkos-state/acme/room.sock -H 'Host: evil.example' http://localhost/healthz
HTTP/1.1 421 Misdirected Request
Content-Type: application/problem+json; charset=utf-8
```

The server's log shows each request with the client's real address, from the proxy's `X-Forwarded-For`.

## Sign in through the proxy

Past the proxy's login, the room still needs its own credential. On the machine that runs the server, make a sign-in link for the proxy's address, and open it in the other browser within a minute:

```console
$ horkos open --print --url https://room.example.org
Open this link to sign a browser in to the room:
  https://room.example.org/sign-in#code=horkos_code_…
```

`--url` must be in `server.allowed_hosts`, as above, or `horkos open` refuses it before it makes a code. The browser asks for the proxy's login first, then the sign-in page swaps the code for a session kept for `https://room.example.org` only. Scripts on the server's own machine skip the proxy and use the token, as [Signing in](signing-in.md#scripts-and-curl) shows.

The proxy's basic auth and the room's session both travel in the `Authorization` header, and a header the page sets takes the place of the one the browser keeps for the proxy. The sign-in page sends no header of its own, so it signs in through basic auth. For the room's web app, which sends its session in that header, use a proxy login that keeps its own cookie, such as single sign-on through Caddy's `forward_auth` or nginx's `auth_request`, or client certificates.

## Never do this

- **Never run the proxy without a login.** The room's access token was built for one machine, not the network: the proxy's login is what keeps the network out.
- **Never forward a public port straight to the server**, with a router, an SSH tunnel bound to all addresses or a container's port mapping. The server's checks assume a proxy that authenticates.
- **Never add the proxy's public name to `allowed_hosts` without the proxy in front.** It lets DNS rebinding through.
- **Never trust a range you don't control**, such as a whole cloud network, in `trusted_proxies`. Anyone in it could fake the client's address in the logs. The server refuses `0.0.0.0/0` and `::/0`.
- **Never give other users access to the socket**, with `chmod` or a shared folder, unless they are allowed to run the room.
