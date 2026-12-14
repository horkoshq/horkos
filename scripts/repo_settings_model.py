"""The pure part of scripts/repo_settings.py: the files' stable form, the diff, the plan and guard.

Nothing here calls GitHub, so the tests run it on recorded JSON. Every value lives in the files in
.github/repo-settings/: this module only knows how each setting maps to the REST API.
Standard library only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPOSITORY_FILE = "repository.json"
PAGES_FILE = "pages.json"
RULESET_PREFIX = "ruleset-"

# The GitHub Pages settings pages.json keeps, from GET /repos/{repo}/pages. The rest of the
# response (url, status, html_url, source, public, custom_404, https_certificate) describes the
# published site, not how it is set up. With build_type "workflow" the Docs workflow publishes it.
PAGES_KEYS = ("build_type", "cname", "https_enforced")
PAGE_BUILD_TYPES = ("legacy", "workflow")
# What a new github.io site starts with: POST /pages takes only build_type, so the plan sends the
# other settings afterwards, and only when the file wants something else.
PAGES_CREATED = {"cname": None, "https_enforced": True}

# The fields a ruleset file keeps. The rest of a GET response (id, node_id, source, timestamps,
# _links, current_user_can_bypass) describes the copy on GitHub, not the rules.
RULESET_KEYS = ("bypass_actors", "conditions", "enforcement", "name", "rules", "target")

# How repository.json maps to the API. default_branch and the "features" and "merge" groups are
# fields of PATCH /repos/{repo}. In "security", two are security_and_analysis fields of the same
# PATCH, and the other three each have an endpoint of their own.
REPOSITORY_GROUPS: dict[str, tuple[str, ...]] = {
    "features": ("has_discussions", "has_issues", "has_projects", "has_wiki"),
    "merge": (
        "allow_auto_merge",
        "allow_merge_commit",
        "allow_rebase_merge",
        "allow_squash_merge",
        "allow_update_branch",
        "delete_branch_on_merge",
        "squash_merge_commit_message",
        "squash_merge_commit_title",
    ),
}
SECURITY_AND_ANALYSIS = ("secret_scanning", "secret_scanning_push_protection")
# Setting, then its endpoint under repos/{repo}/. Dependabot security updates need vulnerability
# alerts, so the plan enables them in this order and disables them in reverse.
TOGGLES = {
    "vulnerability_alerts": "vulnerability-alerts",
    "dependabot_security_updates": "automated-security-fixes",
    "private_vulnerability_reporting": "private-vulnerability-reporting",
}


# Actions settings, each with its endpoint under repos/{repo}/ and the field it reads and writes.
# fork_pr_contributor_approval decides which pull requests from forks wait for a maintainer to
# approve their workflow runs: all_external_contributors keeps a fork's edited workflow from
# running on this repository's runners, such as the Depot macOS runners, until someone has read it.
ACTIONS = {
    "fork_pr_contributor_approval": (
        "actions/permissions/fork-pr-contributor-approval",
        "approval_policy",
    ),
}


class SettingsError(Exception):
    """A problem the user must fix: what went wrong, and how to fix it."""

    def __init__(self, message: str, fix: str) -> None:
        super().__init__(message)
        self.fix = fix


class _Absent:
    def __repr__(self) -> str:
        return "(absent)"


ABSENT: Any = _Absent()


@dataclass(frozen=True)
class Diff:
    file: str
    path: tuple[str, ...]
    live: Any
    want: Any


@dataclass(frozen=True)
class Step:
    method: str
    path: str  # under repos/{repo}/, "" for the repository itself
    body: Any
    summary: str


# --- Stable form ---------------------------------------------------------------------------------


def _sort_key(item: Any) -> tuple[str, str]:
    # Rules sort by type, status checks by context and code scanning tools by tool.
    if isinstance(item, dict):
        for key in ("type", "context", "tool", "actor_type"):
            if key in item:
                return (str(item[key]), json.dumps(item, sort_keys=True))
    return ("", json.dumps(item, sort_keys=True))


def normalize(value: Any) -> Any:
    """Sort every key and every list, recursively: no list in these files has a meaningful order."""
    if isinstance(value, dict):
        return {key: normalize(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return sorted((normalize(item) for item in value), key=_sort_key)
    return value


def dump(document: Any) -> str:
    return json.dumps(normalize(document), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def export_ruleset(raw: dict[str, Any]) -> dict[str, Any]:
    return normalize({key: raw[key] for key in RULESET_KEYS if key in raw})


def ruleset_file(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"{RULESET_PREFIX}{slug or 'unnamed'}.json"


def export_repository(
    repo: dict[str, Any], toggles: dict[str, bool], actions: dict[str, Any]
) -> dict[str, Any]:
    """repository.json from GET /repos/{repo}, the three toggles and the Actions settings, each
    read from its own endpoint."""
    document: dict[str, Any] = {"default_branch": repo["default_branch"]}
    for group, keys in REPOSITORY_GROUPS.items():
        document[group] = {key: repo[key] for key in keys}
    analysis = repo.get("security_and_analysis") or {}
    security = {
        key: (analysis.get(key) or {}).get("status") == "enabled" for key in SECURITY_AND_ANALYSIS
    }
    document["security"] = {**security, **toggles}
    document["actions"] = dict(actions)
    return normalize(document)


def export_pages(raw: dict[str, Any]) -> dict[str, Any]:
    """pages.json from GET /repos/{repo}/pages."""
    return normalize({key: raw.get(key) for key in PAGES_KEYS})


def validate_pages(document: Any) -> None:
    """pages.json must hold exactly the Pages settings this script knows how to apply."""
    fix = "Run `just repo-settings-export` to see the expected layout."
    if not isinstance(document, dict) or set(document) != set(PAGES_KEYS):
        raise SettingsError(f"{PAGES_FILE} must have exactly: {', '.join(PAGES_KEYS)}.", fix)
    if document["build_type"] not in PAGE_BUILD_TYPES:
        message = f"{PAGES_FILE}: build_type must be one of: {', '.join(PAGE_BUILD_TYPES)}."
        raise SettingsError(message, fix)


def validate_repository(document: Any) -> None:
    """repository.json must hold exactly the settings this script knows how to apply."""
    groups: dict[str, tuple[str, ...]] = {
        **REPOSITORY_GROUPS,
        "security": (*SECURITY_AND_ANALYSIS, *TOGGLES),
        "actions": tuple(ACTIONS),
    }
    top = {"default_branch", *groups}
    fix = "Run `just repo-settings-export` to see the expected layout."
    if not isinstance(document, dict) or set(document) != top:
        raise SettingsError(f"{REPOSITORY_FILE} must have exactly: {', '.join(sorted(top))}.", fix)
    for group, keys in groups.items():
        value = document[group]
        if not isinstance(value, dict) or set(value) != set(keys):
            message = f"{REPOSITORY_FILE}: {group} must have exactly: {', '.join(sorted(keys))}."
            raise SettingsError(message, fix)


def load_files(directory: Path) -> dict[str, Any]:
    """Every JSON file in the settings directory, by file name, checked for its shape."""
    if not (directory / REPOSITORY_FILE).is_file():
        message = f"{(directory / REPOSITORY_FILE).as_posix()} is missing."
        raise SettingsError(message, "Run `just repo-settings-export`.")
    files: dict[str, Any] = {}
    for path in sorted(directory.glob("*.json")):
        try:
            files[path.name] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            message = f"{path.name} is not valid JSON: {error}."
            raise SettingsError(message, "Fix the file.") from error
    validate_repository(files[REPOSITORY_FILE])
    if PAGES_FILE in files:
        validate_pages(files[PAGES_FILE])
    for name, document in files.items():
        if name in (REPOSITORY_FILE, PAGES_FILE):
            continue
        if not name.startswith(RULESET_PREFIX) or not isinstance(document, dict):
            raise SettingsError(f"{name} is not a ruleset file.", "Name it ruleset-<name>.json.")
        if "name" not in document or set(document) - set(RULESET_KEYS):
            message = f"{name} must have a name and only these fields: {', '.join(RULESET_KEYS)}."
            raise SettingsError(message, "Fix the file.")
    return files


# --- Diff and plan -------------------------------------------------------------------------------


def _by_type(value: Any) -> dict[str, Any] | None:
    """Key a list of rules by type, so that a diff names the rule that changed."""
    if not isinstance(value, list):
        return None
    if not all(isinstance(item, dict) and "type" in item for item in value):
        return None
    keyed = {f"[{item['type']}]": item for item in value}
    return keyed if len(keyed) == len(value) else None


def diff(live: Any, want: Any, file: str, path: tuple[str, ...] = ()) -> list[Diff]:
    """Each difference between a live document and a file, at the deepest path that differs."""
    if isinstance(live, dict) and isinstance(want, dict):
        found: list[Diff] = []
        for key in sorted(set(live) | set(want)):
            found += diff(live.get(key, ABSENT), want.get(key, ABSENT), file, (*path, key))
        return found
    keyed_live, keyed_want = _by_type(live), _by_type(want)
    if keyed_live is not None and keyed_want is not None:
        return diff(keyed_live, keyed_want, file, path)
    if live is not ABSENT and want is not ABSENT and normalize(live) == normalize(want):
        return []
    return [Diff(file, path, live, want)]


def diff_all(live: dict[str, Any], files: dict[str, Any]) -> list[Diff]:
    found: list[Diff] = []
    for name in sorted(files):
        found += diff(live.get(name, ABSENT), files[name], name)
    return found


def format_path(path: tuple[str, ...]) -> str:
    text = ""
    for key in path:
        text += key if key.startswith("[") or not text else f".{key}"
    return text or "(whole file)"


def format_value(value: Any) -> str:
    if value is ABSENT:
        return "(absent)"
    text = json.dumps(normalize(value), sort_keys=True, ensure_ascii=False)
    if len(text) <= 80:
        return text
    pretty = json.dumps(normalize(value), indent=2, sort_keys=True, ensure_ascii=False)
    return "".join(f"\n      {line}" for line in pretty.splitlines())


def format_diffs(diffs: list[Diff]) -> str:
    lines: list[str] = []
    for item in diffs:
        lines.append(f"{item.file}: {format_path(item.path)}")
        for label, value in (("live", item.live), ("file", item.want)):
            text = format_value(value)
            lines.append(f"  {label}:{text}" if text.startswith("\n") else f"  {label}: {text}")
    return "\n".join(lines)


def plan(diffs: list[Diff], files: dict[str, Any], ruleset_ids: dict[str, int]) -> list[Step]:
    """The calls that make the live repository match the files, touching only what differs."""
    patch: dict[str, Any] = {}
    analysis: dict[str, Any] = {}
    toggles: dict[str, bool] = {}
    actions: dict[str, Any] = {}
    rulesets: set[str] = set()
    pages: dict[str, Any] = {}
    create_pages = False
    for item in diffs:
        key = item.path[-1] if item.path else ""
        if item.file == PAGES_FILE:
            create_pages = create_pages or item.live is ABSENT and not item.path
            if item.path:
                pages[key] = item.want
        elif item.file != REPOSITORY_FILE:
            rulesets.add(item.file)
        elif item.path == ("default_branch",) or item.path[0] in REPOSITORY_GROUPS:
            patch[key] = item.want
        elif item.path[0] == "actions":
            actions[key] = item.want
        elif key in SECURITY_AND_ANALYSIS:
            analysis[key] = {"status": "enabled" if item.want else "disabled"}
        else:
            toggles[key] = bool(item.want)
    if analysis:
        patch["security_and_analysis"] = analysis
    steps: list[Step] = []
    if patch:
        summary = f"update the repository settings: {', '.join(sorted(patch))}"
        steps.append(Step("PATCH", "", patch, summary))
    for key in reversed(TOGGLES):
        if toggles.get(key) is False:
            steps.append(Step("DELETE", TOGGLES[key], None, f"disable {key}"))
    for key in TOGGLES:
        if toggles.get(key) is True:
            steps.append(Step("PUT", TOGGLES[key], None, f"enable {key}"))
    for key, value in sorted(actions.items()):
        endpoint, field = ACTIONS[key]
        steps.append(Step("PUT", endpoint, {field: value}, f"set {key} to {value}"))
    steps += _pages_steps(files.get(PAGES_FILE), create_pages, pages)
    for name in sorted(rulesets):
        document = normalize(files[name])
        ruleset_id = ruleset_ids.get(document["name"])
        if ruleset_id is None:
            summary = f"create the ruleset {document['name']!r} from {name}"
            steps.append(Step("POST", "rulesets", document, summary))
        else:
            summary = f"replace the ruleset {document['name']!r} with {name}"
            steps.append(Step("PUT", f"rulesets/{ruleset_id}", document, summary))
    return steps


def _pages_steps(want: Any, create: bool, changed: dict[str, Any]) -> list[Step]:
    """Create the Pages site, then set what differs from a new site's defaults; or update it."""
    steps: list[Step] = []
    if create:
        body = {"build_type": want["build_type"]}
        summary = f"turn on GitHub Pages, built by {want['build_type']}"
        steps.append(Step("POST", "pages", body, summary))
        changed = {key: want[key] for key in PAGES_CREATED if want[key] != PAGES_CREATED[key]}
    if changed:
        summary = f"update the GitHub Pages settings: {', '.join(sorted(changed))}"
        steps.append(Step("PUT", "pages", changed, summary))
    return steps


# --- Guard ---------------------------------------------------------------------------------------


def required_contexts(files: dict[str, Any]) -> list[tuple[str, int | None]]:
    """Every required status check in the ruleset files, with the app it must come from."""
    contexts: set[tuple[str, int | None]] = set()
    for name, document in files.items():
        if not name.startswith(RULESET_PREFIX):
            continue
        for rule in document.get("rules", []):
            if rule.get("type") != "required_status_checks":
                continue
            for check in rule.get("parameters", {}).get("required_status_checks", []):
                contexts.add((check["context"], check.get("integration_id")))
    return sorted(contexts, key=lambda item: (item[0], item[1] or 0))


def latest_merged_pull(pulls: list[dict[str, Any]]) -> dict[str, Any] | None:
    merged = [pull for pull in pulls if pull.get("merged_at")]
    return max(merged, key=lambda pull: pull["merged_at"]) if merged else None


def _ran(context: str, app_id: int | None, run: dict[str, Any]) -> bool:
    app = run.get("app") or {}
    return (
        run.get("name") == context
        and run.get("status") == "completed"
        and (app_id is None or app.get("id") == app_id)
    )


def guard(
    contexts: Sequence[tuple[str, int | None]], check_runs: Sequence[dict[str, Any]]
) -> tuple[list[str], list[str]]:
    """Split the required contexts into those found as completed check runs and those missing."""
    found: list[str] = []
    missing: list[str] = []
    for context, app_id in contexts:
        label = f"{context} (app {app_id})" if app_id is not None else f"{context} (any app)"
        if any(_ran(context, app_id, run) for run in check_runs):
            found.append(label)
        else:
            missing.append(label)
    return found, missing
