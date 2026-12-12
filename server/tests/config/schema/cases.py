"""The schema conformance corpus: small configs, valid and invalid, for every key and rule.

test_conformance.py loads each one with load_config and checks it against build_schema(), and
the two must agree. A case tagged with a CANT_EXPRESS name shows a rule JSON Schema can't say,
and there they must disagree. Every key in config_facts() needs at least one case: add cases
with every new field.
"""

from dataclasses import dataclass, field
from typing import Any

from tests.config.examples import Data, full, minimal

ROLE = "roles/reviewer.md"
REMOVE = object()
"""Set as a value, removes the key."""


@dataclass(frozen=True)
class Case:
    name: str
    data: Data
    valid: bool
    keys: tuple[str, ...]
    """The keys it exercises, as config_facts() names them, such as agents[].role."""
    cant_express: str = ""
    """The CANT_EXPRESS rule it shows, when the loader and the schema disagree on it."""
    files: tuple[str, ...] = field(default=(ROLE,))
    """The role files to create beside horkos.yaml."""


def setting(path: str, value: Any, data: Data | None = None) -> Data:
    """`data`, or the minimal config, with `path`, such as agents[0].id, set to `value`, or
    removed when `value` is REMOVE."""
    data = minimal() if data is None else data
    *outer, last = path.replace("[0]", ".0").split(".")
    node: Any = data
    for step in outer:
        node = node[int(step)] if step.isdigit() else node.setdefault(step, {})
    if value is REMOVE:
        del node[last]
    else:
        node[last] = value
    return data


def ok(name: str, keys: str, data: Data, **extra: Any) -> Case:
    return Case(name, data, True, tuple(keys.split()), **extra)


def bad(name: str, keys: str, data: Data, **extra: Any) -> Case:
    return Case(name, data, False, tuple(keys.split()), **extra)


def agents(*items: dict[str, Any]) -> Data:
    return setting("agents", list(items))


def agent(agent_id: str, **extra: Any) -> dict[str, Any]:
    return {"id": agent_id, "role": ROLE, **extra}


TEXT_64 = "A" * 64
ID_32 = "a" * 32

CASES: list[Case] = [
    # The whole file.
    ok("minimal", "project operator paths agents", minimal()),
    ok("full", "server engine", full(), files=("roles/lead.md", "roles/builder.md", ROLE)),
    bad("empty file", "project operator paths agents", {}),
    bad("unknown section", "project", setting("projects", {"name": "Acme"})),
    # version
    ok("version 1", "version", setting("version", 1)),
    bad("no version", "version", setting("version", REMOVE)),
    bad("version 0", "version", setting("version", 0)),
    bad("version 2, from a newer Horkos", "version", setting("version", 2)),
    bad("version as text", "version", setting("version", "1")),
    bad("version true", "version", setting("version", True)),
    bad("version 1.5", "version", setting("version", 1.5)),
    bad(
        "version with a point",
        "version",
        setting("version", 1.0),
        cant_express="whole-number-with-point",
    ),
    # project
    bad("no project", "project", setting("project", REMOVE)),
    bad("project is text", "project", setting("project", "Acme")),
    ok("name of 64 characters", "project.name", setting("project.name", TEXT_64)),
    bad("name of 65 characters", "project.name", setting("project.name", TEXT_64 + "A")),
    bad("empty name", "project.name", setting("project.name", "")),
    bad("name with a tab", "project.name", setting("project.name", "Ac\tme")),
    bad("name with U+0085", "project.name", setting("project.name", "Ac\u0085me")),
    ok("name with accents", "project.name", setting("project.name", "Écoles Acme")),
    bad("name is a number", "project.name", setting("project.name", 3.10)),
    bad("unknown project key", "project", setting("project.nmae", "Acme")),
    # operator
    ok("operator name of 64 characters", "operator.name", setting("operator.name", TEXT_64)),
    bad("no operator name", "operator.name", setting("operator.name", REMOVE)),
    bad("operator name with a line break", "operator.name", setting("operator.name", "Da\nna")),
    ok("handle with digits and hyphens", "operator.handle", setting("operator.handle", "dana-2")),
    ok("handle of 32 characters", "operator.handle", setting("operator.handle", ID_32)),
    bad("handle of 33 characters", "operator.handle", setting("operator.handle", ID_32 + "a")),
    bad("handle in capitals", "operator.handle", setting("operator.handle", "Dana")),
    bad("handle starts with a digit", "operator.handle", setting("operator.handle", "2dana")),
    bad("handle with a double hyphen", "operator.handle", setting("operator.handle", "da--na")),
    bad("handle ends with a hyphen", "operator.handle", setting("operator.handle", "dana-")),
    bad("empty handle", "operator.handle", setting("operator.handle", "")),
    # paths
    bad("no checkout", "paths.checkout", setting("paths.checkout", REMOVE)),
    bad("empty checkout", "paths.checkout", setting("paths.checkout", "")),
    ok("absolute checkout", "paths.checkout", setting("paths.checkout", "/srv/acme")),
    ok("state set", "paths.state", setting("paths.state", "~/state/acme")),
    ok("state null", "paths.state", setting("paths.state", None)),
    bad("empty state", "paths.state", setting("paths.state", "")),
    bad("state is a number", "paths.state", setting("paths.state", 3)),
    # server
    bad("server is a number", "server", setting("server", 8787)),
    bad("unknown server key", "server", setting("server.address", "::1")),
    ok("host 127.0.0.1", "server.host", setting("server.host", "127.0.0.1")),
    ok("host ::1", "server.host", setting("server.host", "::1")),
    ok("host localhost", "server.host", setting("server.host", "localhost")),
    bad("host 0.0.0.0", "server.host", setting("server.host", "0.0.0.0")),  # noqa: S104
    bad("host in capitals", "server.host", setting("server.host", "LOCALHOST")),
    ok("port 1", "server.port", setting("server.port", 1)),
    ok("port 65535", "server.port", setting("server.port", 65535)),
    bad("port 0", "server.port", setting("server.port", 0)),
    bad("port 65536", "server.port", setting("server.port", 65536)),
    bad("port as text", "server.port", setting("server.port", "8787")),
    bad("port true", "server.port", setting("server.port", True)),
    bad("port 87.5", "server.port", setting("server.port", 87.5)),
    bad(
        "port with a point",
        "server.port",
        setting("server.port", 8787.0),
        cant_express="whole-number-with-point",
    ),
    # agents
    bad("no agents", "agents", setting("agents", REMOVE)),
    bad("empty agents", "agents", agents()),
    bad("agents is a mapping", "agents", setting("agents", agent("reviewer"))),
    ok("two agents", "agents agents[].id", agents(agent("reviewer"), agent("builder"))),
    bad("unknown agent key", "agents", agents(agent("reviewer", model="x"))),
    bad("no agent id", "agents[].id", agents({"role": ROLE})),
    bad("agent id room", "agents[].id", agents(agent("room"))),
    bad("agent id operator", "agents[].id", agents(agent("operator"))),
    bad("agent id all", "agents[].id", agents(agent("reviewer"), agent("all"))),
    bad("agent id everyone", "agents[].id", agents(agent("everyone"))),
    bad("agent id in capitals", "agents[].id", agents(agent("Reviewer"))),
    bad(
        "two agents with one id",
        "agents[].id",
        agents(agent("reviewer"), agent("reviewer")),
        cant_express="unique-agent-ids",
    ),
    bad(
        "handle is an agent id",
        "operator.handle agents[].id",
        setting("operator.handle", "reviewer"),
        cant_express="handle-not-agent-id",
    ),
    ok(
        "id with spaces around it",
        "agents[].id",
        agents(agent(" reviewer ")),
        cant_express="text-trimmed",
    ),
    ok("agent name", "agents[].name", agents(agent("reviewer", name="Dana's reviewer"))),
    bad("empty agent name", "agents[].name", agents(agent("reviewer", name=""))),
    bad("agent name with a tab", "agents[].name", agents(agent("reviewer", name="a\tb"))),
    bad("no role", "agents[].role", agents({"id": "reviewer"})),
    bad("empty role", "agents[].role", agents(agent("reviewer", role=""))),
    ok(
        "role in a deeper folder",
        "agents[].role",
        agents(agent("reviewer", role="team/roles/reviewer.md")),
        files=("team/roles/reviewer.md",),
    ),
    ok(
        "role name starting with two dots",
        "agents[].role",
        agents(agent("reviewer", role="roles/..reviewer.md")),
        files=("roles/..reviewer.md",),
    ),
    bad("role with backslashes", "agents[].role", agents(agent("r", role="roles\\r.md"))),
    bad("role from the root", "agents[].role", agents(agent("r", role="/roles/r.md"))),
    bad("role from home", "agents[].role", agents(agent("r", role="~/roles/r.md"))),
    bad("role on a drive", "agents[].role", agents(agent("r", role="C:/roles/r.md"))),
    bad("role up a folder", "agents[].role", agents(agent("r", role="../r.md"))),
    bad("role through ..", "agents[].role", agents(agent("r", role="roles/../r.md"))),
    bad("role ends in ..", "agents[].role", agents(agent("r", role="roles/.."))),
    bad("role not Markdown", "agents[].role", agents(agent("r", role="roles/r.txt"))),
    bad("role is a number", "agents[].role", agents(agent("r", role=3))),
    bad(
        "role file missing",
        "agents[].role",
        minimal(),
        cant_express="role-files-exist",
        files=(),
    ),
    ok("one coordinator", "agents[].coordinator", agents(agent("reviewer", coordinator=True))),
    ok(
        "coordinator false twice",
        "agents[].coordinator",
        agents(agent("a", coordinator=False), agent("b", coordinator=False)),
    ),
    bad(
        "two coordinators",
        "agents agents[].coordinator",
        agents(agent("a", coordinator=True), agent("b", coordinator=True)),
    ),
    bad("coordinator yes", "agents[].coordinator", agents(agent("r", coordinator="yes"))),
    bad("coordinator 1", "agents[].coordinator", agents(agent("r", coordinator=1))),
    # engine
    ok("engine left empty", "engine engine.kind", setting("engine", {})),
    ok("engine kind fake", "engine.kind", setting("engine", {"kind": "fake"})),
    ok("engine kind managed-agents", "engine.kind", setting("engine.kind", "managed-agents")),
    ok("engine kind claude-code", "engine.kind", setting("engine.kind", "claude-code")),
    bad("unknown engine kind", "engine.kind", setting("engine.kind", "codex")),
    bad("engine kind null", "engine.kind", setting("engine", {"kind": None})),
    bad("engine is text", "engine", setting("engine", "claude-code")),
    bad("unknown engine key", "engine", setting("engine.model", "x")),
    ok("auth with no kind", "engine.auth", setting("engine.auth", "api-key")),
    ok("auth subscription", "engine.auth", setting("engine.auth", "subscription")),
    bad("auth on fake", "engine.auth", setting("engine", {"kind": "fake", "auth": "api-key"})),
    bad("unknown auth", "engine.auth", setting("engine.auth", "token")),
    ok("runtime docker", "engine.runtime", setting("engine.runtime", "docker")),
    ok(
        "runtime host",
        "engine.runtime",
        setting("engine", {"kind": "claude-code", "runtime": "host"}),
    ),
    bad("unknown runtime", "engine.runtime", setting("engine.runtime", "vm")),
    bad(
        "runtime on managed-agents",
        "engine.runtime",
        setting("engine", {"kind": "managed-agents", "runtime": "host"}),
    ),
]
