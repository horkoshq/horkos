"""event(): write one registered event, at its registered level, under its area's logger.

    event("ledger.migrated", "Migrated the ledger from version 1 to version 2.",
          from_version=1, to_version=2, backup=path)

The message is one plain sentence for a person, with the important values in it. The keyword
arguments are the event's `fields`: named and typed values that tools filter on, never secrets.
The level and the area come from the registry (horkos.logs.events), never from the call, so one
event always means the same thing at the same level.
"""

import logging

from horkos.logs.events import EVENTS, Event, strict

UNREGISTERED = "logs.unregistered_event"


def checked(name: str) -> Event | None:
    """The registered event `name`. An unregistered one raises under HORKOS_LOG_STRICT=1, and
    otherwise is logged after a logs.unregistered_event warning, so no record is lost."""
    found = EVENTS.get(name)
    if found is None:
        if strict():
            raise ValueError(f"The event {name} isn't registered in horkos.logs.events.")
        message = f"The event {name} isn't registered, so its name may change without notice."
        warning = record_extra(UNREGISTERED, {"name": name})
        logging.getLogger("horkos.logs").warning(message, extra=warning)
    return found


def event_logger(name: str) -> logging.Logger:
    """The logger for event `name`: its area's, or horkos's for an unregistered one."""
    found = checked(name)
    return logging.getLogger(found.area if found is not None else "horkos")


def record_extra(name: str, fields: dict[str, object]) -> dict[str, object]:
    """What a record carries for the formatters, as logging's `extra`."""
    return {"horkos_event": name, "horkos_fields": fields}


def one_line(text: str) -> str:
    """`text` with its line breaks escaped, for a value from outside, such as a request's path,
    where %0A decodes to a line break. The files' JSON and horkos logs escape them too: this
    keeps the value one line wherever it's read, a console capture included."""
    return text.replace("\r", "\\r").replace("\n", "\\n")


def event(name: str, message: str, /, **fields: object) -> None:
    """Log the event `name` with `message` and its `fields`, at its registered level."""
    found = checked(name)
    level = found.level if found is not None and found.level is not None else "info"
    logger = logging.getLogger(found.area if found is not None else "horkos")
    logger.log(
        logging.getLevelNamesMapping()[level.upper()], message, extra=record_extra(name, fields)
    )
