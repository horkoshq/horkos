"""The state folder: where a room keeps its state, and the lock that gives it one server.

The state folder holds the ledger file: the folder of `--ledger PATH`, or `paths.state`, or else
the project's standard state folder under the standard root for this system, found by the
config's folder (horkos.state.location). Exactly one room server may use it at a time. Two would
both be the ledger's single writer, hand out the same IDs, and start the same agents to do the
same work twice. So whoever writes takes the folder's lock first, before anything in it is opened,
and holds it until it's done:

    <state>/
      ledger.db          the ledger, with ledger.db-wal and ledger.db-shm beside it while open
      ledger.db.v1.bak   a backup that a migration made
      server.lock        the lock: held by the OS for one process, never deleted
      server.json        who holds the lock, and where the server listens: owner-only, no secrets
      project.json       in a standard state folder, the config folder it belongs to

    horkos serve ──► StateLock.acquire(folder, "server") ──► LedgerStore.create ──► listen
                      │ held elsewhere                                   │
                      └──► StateLocked ──► "error: Another Horkos        └──► server.json gains
                           server is already using this state folder."        the addresses

The OS releases the lock when its process dies, however it dies, so a crash never leaves the
folder locked, and only the lock decides whether a server runs. `horkos ledger migrate` and
`horkos state attach` take the same lock; the commands that only read take none. Later writers
take it through this same API: `horkos restore` (P1.1-6) and the config writer's live apply
(P4.13-1). Every name made in the folder is checked to work on every system (horkos.state.paths).
See docs/reference/state-folder.md. Import from this package, never from its modules.
"""

from horkos.state.filesystems import network_warning
from horkos.state.holder import SERVER, Holder, read_holder
from horkos.state.location import LEDGER_NAME, StateLocation, project_id, state_folder_for
from horkos.state.lock import StateLock, running_server
from horkos.state.paths import BadName, PathTooLong, state_path
from horkos.state.refusal import StateLocked

__all__ = [
    "LEDGER_NAME",
    "SERVER",
    "BadName",
    "Holder",
    "PathTooLong",
    "StateLocation",
    "StateLock",
    "StateLocked",
    "network_warning",
    "project_id",
    "read_holder",
    "running_server",
    "state_folder_for",
    "state_path",
]
