"""The schema conformance corpus: small configs, valid and invalid, for every key and rule.

test_conformance.py loads each one with load_config and checks it against build_schema(), and
the two must agree. A case tagged with a CANT_EXPRESS name shows a rule JSON Schema can't say,
and there they must disagree. Every key in config_facts() needs at least one case: add cases
with every new field.
"""

from typing import Any

from tests.config.examples import Data, fake_engine, full, minimal
from tests.config.schema.case_kit import REMOVE, ROLE, Case, agent, agents, bad, ok, setting
from tests.config.schema.cases_backups import BACKUPS_CASES
from tests.config.schema.cases_logging import LOGGING_CASES
from tests.config.schema.cases_repos import REPOS_CASES
from tests.config.schema.cases_rooms import ROOMS_CASES
from tests.config.schema.cases_server import SERVER_CASES
from tests.config.schema.cases_threads import THREADS_CASES

__all__ = ["CASES", "Case"]

TEXT_64 = "A" * 64
ID_32 = "a" * 32
FAKE = {"kind": "fake"}
NEW = "claude-new-1"
"""A model this Horkos doesn't know, for models.extra_models."""


def models(data: Data | None = None, **parts: Any) -> Data:
    """`data`, or the minimal config, with each of `parts` set under models."""
    data = minimal() if data is None else data
    for name, value in parts.items():
        data = setting(f"models.{name}", value, data)
    return data


def fake(**settings: Any) -> Data:
    """The minimal config on the fake engine, with `settings`."""
    return setting("engine", {"kind": "fake", **settings})


def script(name: object) -> Data:
    """The minimal config on the fake engine, with the script `name`."""
    return fake(script=name)


def default(**choice: Any) -> Data:
    return models(default=choice)


def presets(**named: Any) -> Data:
    return models(presets=named, default={"preset": next(iter(named), "balanced")})


def roles(**named: Any) -> Data:
    return models(roles=named)


def extra(*items: dict[str, Any], **choice: Any) -> Data:
    return models(extra_models=list(items), default=choice or {"preset": "balanced"})


def files(name: str, key: str, value: object, valid: bool = True) -> Case:
    keys = f"files.{key}"
    return (ok if valid else bad)(f"files {name}", keys, setting(keys, value))


FILES_CASES: list[Case] = [
    ok("files empty", "files", setting("files", {})),
    bad("files a list", "files", setting("files", ["text"])),
    bad("unknown files key", "files", setting("files.quota", 10)),
    files("max_bytes 1024", "max_bytes", 1024),
    files("max_bytes 1 GiB", "max_bytes", 1_073_741_824),
    files("max_bytes 1023", "max_bytes", 1023, valid=False),
    files("max_bytes past 1 GiB", "max_bytes", 1_073_741_825, valid=False),
    files("max_bytes text", "max_bytes", "1024", valid=False),
    files("kinds one", "kinds", ["text"]),
    files("kinds all", "kinds", ["image", "pdf", "text"]),
    files("kinds none", "kinds", [], valid=False),
    files("kinds twice", "kinds", ["pdf", "pdf"], valid=False),
    files("kinds html", "kinds", ["html"], valid=False),
    files("kinds a word", "kinds", "text", valid=False),
    files("name_max_chars 16", "name_max_chars", 16),
    files("name_max_chars 255", "name_max_chars", 255),
    files("name_max_chars 15", "name_max_chars", 15, valid=False),
    files("name_max_chars 256", "name_max_chars", 256, valid=False),
]
"""files: each key's valid values and each rule broken."""


CASES: list[Case] = [
    # The whole file.
    ok("minimal", "project operator repos agents", minimal()),
    ok("full", "server engine", full(), files=("roles/lead.md", "roles/builder.md", ROLE)),
    bad("empty file", "project operator repos agents", {}),
    bad("unknown section", "project", setting("projects", {"name": "Acme"})),
    # version
    ok("version 2", "version", setting("version", 2)),
    bad("version 1, from an older Horkos", "version", setting("version", 1)),
    bad("no version", "version", setting("version", REMOVE)),
    bad("version 0", "version", setting("version", 0)),
    bad("version 3, from a newer Horkos", "version", setting("version", 3)),
    bad("version as text", "version", setting("version", "2")),
    bad("version true", "version", setting("version", True)),
    bad("version 2.5", "version", setting("version", 2.5)),
    bad(
        "version with a point",
        "version",
        setting("version", 2.0),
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
    *REPOS_CASES,
    *SERVER_CASES,
    *LOGGING_CASES,
    *BACKUPS_CASES,
    *ROOMS_CASES,
    *THREADS_CASES,
    *FILES_CASES,
    # agents
    bad("no agents", "agents", setting("agents", REMOVE)),
    bad("empty agents", "agents", agents()),
    bad("agents is a mapping", "agents", setting("agents", agent("reviewer"))),
    ok("two agents", "agents agents[].id", agents(agent("reviewer"), agent("builder"))),
    bad("unknown agent key", "agents", agents(agent("reviewer", modle="x"))),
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
    ok(
        "every fake engine key",
        "engine.kind engine.script engine.time_scale engine.effort_cap",
        fake_engine(),
        files=(ROLE, "fake.yaml"),
    ),
    ok("fake script", "engine.script", script("fake.yaml"), files=(ROLE, "fake.yaml")),
    ok(
        "fake script in a folder", "engine.script", script("demo/a.yml"), files=(ROLE, "demo/a.yml")
    ),
    bad("fake script not YAML", "engine.script", script("fake.json")),
    bad("fake script up a folder", "engine.script", script("../fake.yaml")),
    bad("fake script from the root", "engine.script", script("/srv/fake.yaml")),
    bad("fake script is a number", "engine.script", script(3)),
    bad(
        "script on claude-code",
        "engine.script",
        setting("engine", {"kind": "claude-code", "script": "fake.yaml"}),
    ),
    bad(
        "fake script missing",
        "engine.script",
        script("fake.yaml"),
        cant_express="fake-script-valid",
    ),
    bad(
        "fake script invalid",
        "engine.script",
        script("fake.yaml"),
        cant_express="fake-script-valid",
        files=(ROLE, "fake.yaml"),
        contents={"fake.yaml": "rules: [shout]\n"},
    ),
    ok("time scale 0", "engine.time_scale", fake(time_scale=0)),
    ok("time scale 2.5", "engine.time_scale", fake(time_scale=2.5)),
    bad("time scale below 0", "engine.time_scale", fake(time_scale=-0.5)),
    bad("time scale as text", "engine.time_scale", fake(time_scale="1")),
    bad("time scale true", "engine.time_scale", fake(time_scale=True)),
    ok("effort cap low", "engine.effort_cap", fake(effort_cap="low")),
    ok("effort cap high", "engine.effort_cap", fake(effort_cap="high")),
    bad("effort cap max", "engine.effort_cap", fake(effort_cap="max")),
    bad(
        "effort cap on managed-agents",
        "engine.effort_cap",
        setting("engine", {"kind": "managed-agents", "effort_cap": "low"}),
    ),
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
    # models
    ok("models left empty", "models models.default", setting("models", {})),
    bad("models is a list", "models", setting("models", [])),
    bad("unknown models key", "models", setting("models.defaults", {})),
    # models.default
    ok("default model only", "models.default models.default.model", default(model="opus")),
    bad("default with no model", "models.default models.default.effort", default(effort="high")),
    bad("default preset null", "models.default", default(preset=None)),
    ok("default preset fast", "models.default.preset", default(preset="fast")),
    bad("default preset in capitals", "models.default.preset", default(preset="Fast")),
    bad(
        "default preset unknown",
        "models.default.preset",
        default(preset="quick"),
        cant_express="preset-exists",
    ),
    ok("effort beside a preset", "models.default.effort", default(preset="deep", effort="max")),
    bad("effort in capitals", "models.default.effort", default(preset="deep", effort="High")),
    bad(
        "effort the model lacks",
        "models.default.effort",
        default(model="claude-opus-4-6", effort="xhigh"),
        cant_express="engine-accepts-choice",
    ),
    bad(
        "effort no model has",
        "models.default.effort",
        default(preset="deep", effort="extreme"),
        cant_express="engine-accepts-choice",
    ),
    bad("model with a space", "models.default.model", default(model="claude opus")),
    bad("empty model", "models.default.model", default(model="")),
    ok(
        "model of 100 characters on fake",
        "models.default.model",
        setting("engine", FAKE, default(model="m" * 100)),
    ),
    bad(
        "model of 101 characters on fake",
        "models.default.model",
        setting("engine", FAKE, default(model="m" * 101)),
    ),
    bad(
        "unknown model",
        "models.default.model",
        default(model="gpt-x"),
        cant_express="engine-accepts-choice",
    ),
    ok(
        "any model and effort on fake",
        "models.default.model models.default.effort",
        setting("engine", FAKE, default(model="anything", effort="extreme")),
    ),
    # models.presets
    ok(
        "a preset of yours",
        "models.presets models.presets.<name>.model models.presets.<name>.effort",
        presets(careful={"model": "opus", "effort": "xhigh"}),
    ),
    ok(
        "a preset replacing fast",
        "models.presets",
        presets(fast={"model": "sonnet", "effort": "low"}),
    ),
    bad("presets is a list", "models.presets", models(presets=[])),
    bad(
        "preset name in capitals",
        "models.presets",
        presets(Careful={"model": "opus", "effort": "low"}),
    ),
    bad(
        "unknown preset key",
        "models.presets",
        presets(careful={"model": "opus", "effort": "low", "speed": "fast"}),
    ),
    bad("preset with no model", "models.presets.<name>.model", presets(careful={"effort": "low"})),
    bad(
        "preset model with a space",
        "models.presets.<name>.model",
        presets(careful={"model": "an opus", "effort": "low"}),
    ),
    bad(
        "preset model unknown",
        "models.presets.<name>.model",
        presets(careful={"model": "gpt-x", "effort": "low"}),
        cant_express="engine-accepts-choice",
    ),
    bad(
        "preset with no effort",
        "models.presets.<name>.effort",
        presets(careful={"model": "opus"}),
        cant_express="engine-accepts-choice",
    ),
    ok(
        "preset with no effort on fake",
        "models.presets.<name>.effort",
        setting("engine", FAKE, presets(careful={"model": "anything"})),
    ),
    bad(
        "preset effort in capitals",
        "models.presets.<name>.effort",
        presets(careful={"model": "opus", "effort": "LOW"}),
    ),
    # models.roles
    ok(
        "a role's preset",
        "models.roles models.roles.<name>.preset",
        roles(reviewer={"preset": "deep"}),
    ),
    ok(
        "a role's model and effort",
        "models.roles.<name>.model models.roles.<name>.effort",
        roles(reviewer={"model": "opus", "effort": "low"}),
    ),
    bad("role name with an underscore", "models.roles", roles(api_reviewer={"preset": "deep"})),
    bad("roles is text", "models.roles", models(roles="reviewer")),
    bad(
        "role no agent follows",
        "models.roles",
        roles(builder={"preset": "deep"}),
        cant_express="role-in-use",
    ),
    bad(
        "two role files with one name",
        "models.roles agents[].role",
        models(
            agents(agent("reviewer"), agent("builder", role="team/reviewer.md")),
            roles={"reviewer": {"preset": "deep"}},
        ),
        cant_express="role-in-use",
        files=(ROLE, "team/reviewer.md"),
    ),
    bad("role preset in capitals", "models.roles.<name>.preset", roles(reviewer={"preset": "D"})),
    bad(
        "role preset unknown",
        "models.roles.<name>.preset",
        roles(reviewer={"preset": "turbo"}),
        cant_express="preset-exists",
    ),
    bad("role model with a tab", "models.roles.<name>.model", roles(reviewer={"model": "a\tb"})),
    bad("role effort with a digit", "models.roles.<name>.effort", roles(reviewer={"effort": "h2"})),
    # models.extra_models
    ok(
        "a model from extra_models",
        "models.extra_models models.extra_models[].name models.extra_models[].efforts",
        extra({"name": NEW, "efforts": ["low", "high"]}, model=NEW, effort="high"),
    ),
    bad("extra_models is a mapping", "models.extra_models", models(extra_models={})),
    ok(
        "extra model with no efforts",
        "models.extra_models[].efforts",
        extra({"name": NEW, "efforts": []}),
    ),
    bad("extra model with no efforts key", "models.extra_models[].efforts", extra({"name": NEW})),
    bad(
        "extra model effort in capitals",
        "models.extra_models[].efforts",
        extra({"name": NEW, "efforts": ["Low"]}),
    ),
    bad(
        "effort the extra model lacks",
        "models.extra_models[].efforts",
        extra({"name": NEW, "efforts": ["low"]}, model=NEW, effort="high"),
        cant_express="engine-accepts-choice",
    ),
    bad("extra model with no name", "models.extra_models[].name", extra({"efforts": []})),
    bad(
        "extra model name with a space",
        "models.extra_models[].name",
        extra({"name": "new model", "efforts": []}),
    ),
    bad(
        "extra model already known",
        "models.extra_models[].name",
        extra({"name": "opus", "efforts": ["low"]}),
        cant_express="engine-accepts-choice",
    ),
    # an agent's model and effort
    ok("agent preset", "agents[].preset", agents(agent("reviewer", preset="fast"))),
    bad("agent preset in capitals", "agents[].preset", agents(agent("reviewer", preset="Fast"))),
    bad(
        "agent preset unknown",
        "agents[].preset",
        agents(agent("reviewer", preset="turbo")),
        cant_express="preset-exists",
    ),
    ok("agent model", "agents[].model", agents(agent("reviewer", model="opus"))),
    bad("agent model with a space", "agents[].model", agents(agent("reviewer", model="o pus"))),
    ok("agent effort only", "agents[].effort", agents(agent("reviewer", effort="high"))),
    bad(
        "agent effort with a hyphen", "agents[].effort", agents(agent("reviewer", effort="x-high"))
    ),
    bad(
        "agent effort its model lacks",
        "agents[].effort",
        agents(agent("reviewer", model="claude-sonnet-4-6", effort="xhigh")),
        cant_express="engine-accepts-choice",
    ),
]
