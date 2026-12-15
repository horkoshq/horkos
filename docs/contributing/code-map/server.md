---
title: "Code map: server"
description: "horkos.server: The room server: the HTTP server that the web app, the desktop app and the CLI talk to. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# server

The room server: the HTTP server that the web app, the desktop app and the CLI talk to.

**Depends on:** access, backups, config, files, horkos, json_data, ledger, logs, output, repos, rooms, state, threads.

**Used by:** access, cli.

**Tests:** [`server/tests/server/`](https://github.com/horkoshq/horkos/tree/main/server/tests/server/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`server/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/__init__.py) | The room server: the HTTP server that the web app, the desktop app and the CLI talk to. | `ServeError`, `ServeOptions`, `ServerContext`, `create_app`, `run_server` | none |
| [`server/access_token.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/access_token.py) | make_token(): the access token a starting server writes before it listens. | `make_token` | access, config, logs, output |
| [`server/app.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/app.py) | create_app(): the room server's app, built and nothing else: no I/O, no listening. | `create_app` | access, backups, repos |
| [`server/auth_routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/auth_routes.py) | The /api/auth routes and the sign-in page: how the CLI makes sign-in codes, how a browser turns one into a session, signs out, and how the token is rotated. | `page`, `make_code`, `start_session`, `who`, `sign_out`, `rotate`, `add_auth_routes` | access |
| [`server/books.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/books.py) | start_books: the room server's three books, started in order from the ledger; and ServeError, why the server can't start. | `ServeError`, `Books`, `start_books` | config, files, json_data, ledger, output, rooms, state, threads |
| [`server/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/commands.py) | horkos serve: start the room server on this machine. | `LogLevel`, `LogFormatChoice`, `serve_command`, `register` | config, logs, output, state |
| [`server/context.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/context.py) | ServerContext, what every route needs, and the typed keys that hold it on the app and requests. | `ServerContext`, `open_context`, `RequestFacts`, `WebSockets` | access, config, files, horkos, ledger, logs, output, rooms, threads |
| [`server/file_routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/file_routes.py) | The file routes: list a room's files, read one record, download its bytes, and add_file_routes, which adds them with the upload (horkos.server.file_upload). | `list_files`, `get_file`, `file_content`, `add_file_routes` | files, logs, rooms |
| [`server/file_upload.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/file_upload.py) | POST /api/rooms/{room}/files?name=&lt;name>: upload one file to a room. | `service`, `upload_file` | files, logs, rooms |
| [`server/lifecycle.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/lifecycle.py) | run_server(): lock the state folder, open the ledger, write the access token, listen, wait for a stop request, stop. | `ServeOptions`, `listen_plan`, `serve`, `run_server`, `starting` | access, config, logs, repos |
| [`server/listeners.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/listeners.py) | Where the server listens: TCP on loopback, a Unix socket, TLS, and the checks on their files. | `ListenPlan`, `check_loopback`, `tls_context`, `prepare_socket`, `remove_socket`, `start_listeners` | config |
| [`server/logs.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/logs.py) | The access log: one request.completed record per response, chosen field by field. | `AccessLogger` | logs |
| [`server/macos_process.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/macos_process.py) | On macOS, whether a process is the server holding a state folder's lock, through libproc, as horkos.server.server_process explains. | `ProcFdInfo`, `ProcFileInfo`, `VinfoStat`, `VnodeFdInfoWithPath`, `ProcBsdInfo`, `macos_problem` | none |
| [`server/message_routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/message_routes.py) | The message routes: read a thread's messages a page at a time, post one, and read one by id. | `list_messages`, `post_message`, `get_message`, `add_message_routes` | logs, threads |
| [`server/problems.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/problems.py) | Problem details (RFC 9457): the one shape of every error response. | `problem` | none |
| [`server/repo_routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/repo_routes.py) | GET /api/repos, and the repos' report at the server's start. | `list_repos`, `add_repo_routes`, `report_repos` | logs, repos |
| [`server/request_bodies.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/request_bodies.py) | Reading a request's JSON body, and BadRequestError: shared by the rooms' and the threads' bodies. | `BadRequestError`, `json_object` | none |
| [`server/room_bodies.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/room_bodies.py) | The rooms API's requests as frozen models, and how each part of a request is read. | `BadRequestError`, `json_object` | rooms |
| [`server/room_routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/room_routes.py) | The /api/rooms routes: list, open, read, rename, pause, resume and end rooms, and read one's history. | `answered`, `list_rooms`, `create_room`, `get_room`, `history`, `add_room_routes` | files, logs, rooms |
| [`server/routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/routes.py) | The route table: every route the room server serves, added in one place. | `healthz`, `add_routes` | none |
| [`server/server_process.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/server_process.py) | Before `horkos stop` sends SIGTERM on Linux and macOS: proof that the process is the room server holding this state folder's lock. | `CantAsk`, `private_problem`, `linux_problem`, `holds`, `send_stop` | state |
| [`server/state_folder.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/state_folder.py) | The server's state folder: where it is, and the lock the server holds on it for its whole life. | `locate`, `claim_state`, `recording`, `record` | config, logs, output, state |
| [`server/stop_command.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/stop_command.py) | horkos stop: ask this project's room server to stop, the way its system expects, and wait. | `StopResult`, `ask`, `ask_to_stop`, `stop_command`, `register` | output, state |
| [`server/stop_event.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/stop_event.py) | The named stop event: how `horkos stop` asks a server on Windows to stop in order. | `event_name`, `StopEvent`, `set_stop_event` | none |
| [`server/stopping.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/stopping.py) | StopRequest: every way of asking the room server to stop ends in the same orderly shutdown. | `force_exit`, `StopRequest`, `stops_installed` | logs, output |
| [`server/thread_bodies.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/thread_bodies.py) | The threads and messages API's requests: each body, and each part of a request, as it's read. | `BadRequestError` | threads |
| [`server/thread_lookup.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/thread_lookup.py) | What the thread and message routes share: the service, who asks, the thread a path names, and one thread as a response. | `service`, `who`, `found`, `one` | rooms, threads |
| [`server/thread_routes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/thread_routes.py) | The /api/rooms/{room}/threads routes: list, open, read, rename, tag, complete and reopen a room's threads, and read one's lifecycle history. | `list_threads`, `open_thread`, `get_thread`, `history`, `add_thread_routes` | ledger, logs, rooms, threads |
| [`server/websocket_auth.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/websocket_auth.py) | authenticate_websocket(): how a browser's WebSocket signs in, since it can't send a header. | `websocket_route`, `is_websocket_route`, `authenticate_websocket` | access |
| [`server/windows_stops.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/windows_stops.py) | The ways in to StopRequest on Windows: Ctrl+C and Ctrl+Break through signal.signal, the console control handler for closing the window, logging off and shutting down, and the named stop event that… | `windows_stops` | none |

## server/middleware

The middleware chain, one step per module, in the order create_app runs them.

**Depends on:** access, config, logs.

**Used by:** access.

**Tests:** [`server/tests/server/middleware/`](https://github.com/horkoshq/horkos/tree/main/server/tests/server/middleware/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`server/middleware/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/__init__.py) | The middleware chain, one step per module, in the order create_app runs them. | nothing | none |
| [`server/middleware/access.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/access.py) | Step 5, access: every request but four proves it comes from the operator. | `route_key`, `browser_websocket`, `access` | access, config |
| [`server/middleware/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/errors.py) | Step 8, errors: every error is a problem detail, and nothing internal leaves the server. | `errors` | logs |
| [`server/middleware/host_check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/host_check.py) | Step 3, host_check: the Host must be one of the server's own names, or an allowed one. | `split_host`, `host_check` | config |
| [`server/middleware/limits.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/limits.py) | Step 6, limits: no request body larger than server.max_request_bytes, 1 MiB by default, except on a route given a limit of its own. | `limits` | config |
| [`server/middleware/origin_check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/origin_check.py) | Step 4, origin_check: state changes and WebSockets only from the server's own pages. | `same_origin`, `guarded`, `origin_check` | config |
| [`server/middleware/proxy.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/proxy.py) | Step 2, proxy: who the client is, and over which scheme and host it came. | `on_socket`, `peer`, `Trust`, `proxy` | config |
| [`server/middleware/request_id.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/request_id.py) | Step 1, request_id: a random id for each request, in its log context and its X-Request-Id header. | `new_request_id`, `request_id`, `add_request_id` | config, logs |
| [`server/middleware/security_headers.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/server/middleware/security_headers.py) | Step 7, security_headers: the headers that tell a browser to lock the room's pages down. | `extend_csp`, `content_security_policy`, `add_security_headers` | none |
