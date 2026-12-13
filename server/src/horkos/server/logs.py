"""The server's logs: JSON lines or readable text on stderr, and the access log.

What is logged is chosen field by field, never copied from a request. The access log holds the
method, the path without its query string, the status, the duration, the client address as the
proxy middleware worked it out, and the request id. Headers, bodies, query strings, cookies and
tokens are never logged: a query string or a header can carry a token, and a log file outlives the
request. A traceback goes to the log only, never to a response. The standard library writes the
JSON, so the logs need no other package.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Literal, TextIO, cast

from aiohttp import web
from aiohttp.abc import AbstractAccessLogger

from horkos.server.context import REQUEST

type LogFormat = Literal["json", "text"]

LOGGERS = ("horkos", "aiohttp")
"""The loggers the server configures: its own, and aiohttp's errors."""

ACCESS = logging.getLogger("horkos.access")
REQUEST_ID: ContextVar[str] = ContextVar("horkos_request_id", default="")
"""The id of the request being handled, for every log line written while it runs."""


def fields(**values: object) -> dict[str, object]:
    """Fields for a log line, passed as `extra`: `log.info("Started", extra=fields(port=8787))`."""
    return {"fields": values}


def _record(record: logging.LogRecord) -> dict[str, object]:
    """The parts of a log line, in order, with any traceback last."""
    line: dict[str, object] = {
        "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
        "level": record.levelname.lower(),
        "logger": record.name,
        "message": record.getMessage(),
    }
    if request_id := REQUEST_ID.get():
        line["request_id"] = request_id
    line.update(cast(dict[str, object], getattr(record, "fields", {})))
    if record.exc_info:
        line["traceback"] = logging.Formatter().formatException(record.exc_info)
    return line


class JsonFormatter(logging.Formatter):
    """One JSON object per line, for log collectors."""

    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(_record(record), ensure_ascii=True, default=str)


class TextFormatter(logging.Formatter):
    """One readable line per record, for a terminal: time, level, message, then key=value pairs.
    A value with spaces or control characters is quoted, so no value can fake a second line."""

    def format(self, record: logging.LogRecord) -> str:
        line = _record(record)
        time = str(line.pop("time"))[11:23]
        head = f"{time} {line.pop('level')!s:<7} {line.pop('message')}"
        line.pop("logger")
        traceback = line.pop("traceback", None)
        pairs = " ".join(f"{key}={_shown(value)}" for key, value in line.items())
        text = f"{head}  {pairs}" if pairs else head
        return f"{text}\n{traceback}" if traceback else text


def _shown(value: object) -> str:
    text = str(value)
    plain = text and all(c.isprintable() and not c.isspace() and c != '"' for c in text)
    return text if plain else json.dumps(text)


def configure_logging(
    level: str = "info", log_format: LogFormat | None = None, stream: TextIO | None = None
) -> logging.Handler:
    """Send the server's logs to `stream`, stderr by default, at `level`. With no format, text
    when the stream is a terminal and JSON otherwise. Returns the handler, to flush or remove."""
    stream = sys.stderr if stream is None else stream
    chosen = log_format or ("text" if stream is not None and stream.isatty() else "json")
    handler = logging.StreamHandler(stream)
    handler.setFormatter(TextFormatter() if chosen == "text" else JsonFormatter())
    for name in LOGGERS:
        logger = logging.getLogger(name)
        logger.handlers = [handler]
        logger.setLevel(level.upper())
        logger.propagate = False
    # aiohttp's own access log writes the query string and the User-Agent: it never writes.
    logging.getLogger("aiohttp.access").disabled = True
    return handler


def flush_logs() -> None:
    """Flush every handler of the server's loggers."""
    for name in LOGGERS:
        for handler in logging.getLogger(name).handlers:
            handler.flush()


class AccessLogger(AbstractAccessLogger):
    """One line per request, with the fields above and nothing else. aiohttp calls it once the
    response is sent, with the request as it arrived."""

    def log(self, request: web.BaseRequest, response: web.StreamResponse, time: float) -> None:
        facts = request.get(REQUEST)
        values = {
            "method": request.method,
            "path": request.rel_url.path,
            "status": response.status,
            "duration_ms": round(time * 1000, 1),
            "client": facts.client if facts else "",
            "request_id": facts.request_id if facts else "",
        }
        self.logger.info("Request", extra=fields(**values))
