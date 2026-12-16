---
title: "Code map: client"
description: "horkos.client: how a command talks to the room server, with the access token. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# client

How a command talks to the room server, with the access token.

**Depends on:** access, errors, state.

**Used by:** access, rooms.

**Tests:** [`server/tests/client/`](https://github.com/horkoshq/horkos/tree/main/server/tests/client/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`client/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/client/__init__.py) | horkos.client: how a command talks to the room server, with the access token. | `Address`, `ClientError`, `Located`, `Reply`, `RoomClient`, `connect`, `find_server` | access |
| [`client/http.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/client/http.py) | RoomClient: requests to the room over TCP or the Unix socket, with the token and short timeouts. | `Reply`, `RoomClient`, `upload_timeout` | errors |
| [`client/locate.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/client/locate.py) | Finding the live server and its exact address, before the token goes anywhere. | `ClientError`, `Address`, `Located`, `is_url`, `loopback_url`, `pick`, `find_server` | access, state |
