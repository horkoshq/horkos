"""The server section: where the room server listens."""

from typing import Annotated

from pydantic import AfterValidator, Field, Strict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
"""The addresses the server may listen on. Each one reaches this machine only."""


def _check_loopback(value: str) -> str:
    if value not in LOOPBACK_HOSTS:
        raise PydanticCustomError(
            "loopback_host",
            "{host} isn't a loopback address. Use 127.0.0.1, ::1 or localhost: "
            "remote access would need an ADR first.",
            {"host": value},
        )
    return value


LoopbackHost = Annotated[
    str, AfterValidator(_check_loopback), Field(json_schema_extra={"enum": list(LOOPBACK_HOSTS)})
]
"""One of LOOPBACK_HOSTS."""

Port = Annotated[int, Strict(), Field(ge=1, le=65535)]
"""A TCP port, from 1 to 65535. Strict, so a quoted number or true is an error, not a port."""


class ServerSection(ConfigModel):
    """Where the room server listens. It serves this machine only."""

    host: LoopbackHost = Field(default="127.0.0.1", examples=["127.0.0.1", "::1", "localhost"])
    """The address the server listens on: 127.0.0.1, ::1 or localhost."""

    port: Port = Field(default=8787, examples=[8787])
    """The port the server listens on, from 1 to 65535."""
