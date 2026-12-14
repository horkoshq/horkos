#!/usr/bin/env python3
"""Keep the repository settings and rulesets in .github/repo-settings/, as reviewed files.

    uv run --no-project python scripts/repo_settings.py MODE --repo OWNER/NAME

Modes:
- export: write the live settings into the files: repository.json, pages.json when GitHub Pages
  is on, and ruleset-<name>.json for each of the repository's own rulesets. Ids, timestamps and
  links are dropped, keys and lists sorted, so the files diff cleanly.
- check: print each difference between the live repository and the files, as a path, the live
  value and the file value. Exit 0 when they match, 1 on drift.
- guard: check that every required status check in the ruleset files ran, as a completed check
  run from the app the file names, on the head commit of the most recently merged pull request.
- apply: print the differences and the calls that fix them, run the guard, ask for "y" in a
  terminal, then change only what differs. A second run finds nothing to do.

It needs the GitHub CLI, gh, signed in as an account with admin rights on the repository. Request
bodies go to gh on standard input, never through a shell. Standard library only, so it runs the
same on Linux, macOS and Windows. Exit codes: 0 done or no drift, 1 drift, 2 error or refusal.
The logic that needs no network is in repo_settings_model.py. See "Repository settings" in
CONTRIBUTING.md.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from repo_settings_model import (
    ACTIONS,
    PAGES_FILE,
    REPOSITORY_FILE,
    TOGGLES,
    SettingsError,
    diff_all,
    dump,
    export_pages,
    export_repository,
    export_ruleset,
    format_diffs,
    guard,
    latest_merged_pull,
    load_files,
    plan,
    required_contexts,
    ruleset_file,
)

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_DIR = ROOT / ".github" / "repo-settings"
API_VERSION = "X-GitHub-Api-Version: 2022-11-28"
NETWORK_FIX = "Check that gh works (`gh auth status`) and that the network is up, then retry."


def parse_include(output: str) -> tuple[int, Any] | None:
    """The status and JSON body from `gh api --include` output, or None without a status line."""
    match = re.match(r"HTTP/\S+ (\d{3})", output)
    if match is None:
        return None
    # The status line ends in LF and each header in CRLF; a blank line ends the headers.
    ends = [
        index + len(separator)
        for separator in ("\r\n\r\n", "\n\n")
        if (index := output.find(separator)) >= 0
    ]
    text = output[min(ends) :].strip() if ends else ""
    return int(match.group(1)), json.loads(text) if text else None


class Gh:
    """The REST API through `gh api`: an argument list, and any body on standard input."""

    def __init__(self, repo: str, exe: str) -> None:
        self.repo = repo
        self.exe = exe

    def url(self, path: str) -> str:
        return f"repos/{self.repo}/{path}" if path else f"repos/{self.repo}"

    def _run(self, args: list[str], body: Any = None) -> subprocess.CompletedProcess[str]:
        # An argument list, no shell: values reach gh as arguments or on standard input.
        return subprocess.run(  # noqa: S603
            [self.exe, "api", "-H", API_VERSION, *args],
            input=json.dumps(body) if body is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def request(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        """The status and JSON body of one call. gh exits 1 on a 4xx, so read the status line."""
        args = ["--include", "--method", method, self.url(path)]
        if body is not None:
            args += ["--input", "-"]
        result = self._run(args, body)
        response = parse_include(result.stdout)
        if response is None:
            message = f"gh api {method} {self.url(path)} failed: {result.stderr.strip()}"
            raise SettingsError(message, NETWORK_FIX)
        return response

    def get(self, path: str) -> Any:
        status, data = self.request("GET", path)
        if not 200 <= status < 300:
            message = f"GET {self.url(path)} answered {status}: {data}"
            raise SettingsError(message, "Check the repository name and gh's access to it.")
        return data

    def paginate(self, path: str) -> list[Any]:
        """Every item of every page: the items of list pages, or the page objects themselves."""
        result = self._run(["--paginate", "--slurp", self.url(path)])
        if result.returncode != 0:
            message = f"GET {self.url(path)} failed: {result.stderr.strip()}"
            raise SettingsError(message, NETWORK_FIX)
        items: list[Any] = []
        for page in json.loads(result.stdout):
            items += page if isinstance(page, list) else [page]
        return items

    def optional(self, path: str) -> Any:
        """A resource that may not exist, such as the Pages site: its JSON, or None on 404."""
        status, data = self.request("GET", path)
        if status == 404:
            return None
        if not 200 <= status < 300:
            message = f"GET {self.url(path)} answered {status}: {data}"
            raise SettingsError(message, "Check gh's access to the repository.")
        return data

    def enabled(self, path: str) -> bool:
        """A toggle endpoint: on as 204 or {"enabled": true}, off as 404 or {"enabled": false}."""
        status, data = self.request("GET", path)
        if status == 404:
            return False
        if status == 204:
            return True
        if status == 200 and isinstance(data, dict) and "enabled" in data:
            return bool(data["enabled"])
        message = f"GET {self.url(path)} answered {status}: {data}"
        raise SettingsError(message, "Check gh's access to the repository.")


def preflight(repo: str) -> Gh:
    """Stop early, with a fix, unless gh is installed, signed in and an admin of the repository."""
    exe = shutil.which("gh")
    if exe is None:
        raise SettingsError(
            "The GitHub CLI, gh, is not installed or not on PATH.",
            "Install it from https://cli.github.com, then run `gh auth login`.",
        )
    auth = subprocess.run(  # noqa: S603 - a fixed argument list, no shell.
        [exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8", check=False
    )
    if auth.returncode != 0:
        raise SettingsError("gh is not signed in to GitHub.", "Run `gh auth login`.")
    gh = Gh(repo, exe)
    if not (gh.get("").get("permissions") or {}).get("admin"):
        raise SettingsError(
            f"The account gh is signed in as has no admin rights on {repo}.",
            "Ask a maintainer to run it, or run `gh auth login` as an account with admin rights.",
        )
    return gh


def read_live(gh: Gh) -> tuple[dict[str, Any], dict[str, int]]:
    """The live settings as the files would hold them, and each repository ruleset's id by name."""
    # The calls are independent, so they run at once, a few at a time, well under the rate limit.
    with ThreadPoolExecutor(max_workers=6) as pool:
        toggles = {key: pool.submit(gh.enabled, path) for key, path in TOGGLES.items()}
        actions = {key: pool.submit(gh.get, path) for key, (path, _) in ACTIONS.items()}
        repo = pool.submit(gh.get, "")
        # A repository without Pages answers 404: pages.json is then absent from the live side.
        pages = pool.submit(gh.optional, "pages")
        # includes_parents=false leaves out organization rulesets: they are not this repository's.
        summaries = gh.paginate("rulesets?includes_parents=false&per_page=100")
        rulesets = list(pool.map(gh.get, [f"rulesets/{item['id']}" for item in summaries]))
        states = {key: future.result() for key, future in toggles.items()}
        settings = {key: future.result()[ACTIONS[key][1]] for key, future in actions.items()}
        live = export_repository(repo.result(), states, settings)
        documents: dict[str, Any] = {REPOSITORY_FILE: live}
        if (site := pages.result()) is not None:
            documents[PAGES_FILE] = export_pages(site)
    ids: dict[str, int] = {}
    for raw in rulesets:
        documents[ruleset_file(raw["name"])] = export_ruleset(raw)
        ids[raw["name"]] = raw["id"]
    return documents, ids


def run_guard(gh: Gh, files: dict[str, Any]) -> list[str]:
    """Print each required context, found or missing, and return the missing ones."""
    contexts = required_contexts(files)
    if not contexts:
        print("guard: the files require no status checks.")
        return []
    pulls = gh.paginate("pulls?state=closed&sort=updated&direction=desc&per_page=100")
    pull = latest_merged_pull(pulls)
    if pull is None:
        raise SettingsError(
            "No merged pull request to check the required status checks against.",
            "Merge a pull request that runs every required check, then run it again.",
        )
    sha = pull["head"]["sha"]
    runs: list[dict[str, Any]] = []
    for page in gh.paginate(f"commits/{sha}/check-runs?per_page=100"):
        runs += page.get("check_runs", [])
    found, missing = guard(contexts, runs)
    print(f"guard: check runs on {sha}, the head commit of pull request #{pull['number']}")
    for label in found:
        print(f"  found    {label}")
    for label in missing:
        print(f"  MISSING  {label}")
    return missing


def mode_export(gh: Gh, directory: Path) -> int:
    documents, _ = read_live(gh)
    directory.mkdir(parents=True, exist_ok=True)
    for name, document in sorted(documents.items()):
        (directory / name).write_text(dump(document), encoding="utf-8", newline="\n")
        path = directory / name
        print(f"wrote {path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path}")
    return 0


def mode_check(gh: Gh, directory: Path) -> int:
    files = load_files(directory)
    diffs = diff_all(read_live(gh)[0], files)
    if not diffs:
        print(f"No drift: {gh.repo} matches the files.")
        return 0
    print(format_diffs(diffs))
    print(f"\nDrift: {len(diffs)} difference(s) between {gh.repo} and the files.")
    return 1


def mode_guard(gh: Gh, directory: Path) -> int:
    return 2 if run_guard(gh, load_files(directory)) else 0


def mode_apply(gh: Gh, directory: Path) -> int:
    files = load_files(directory)
    live, ids = read_live(gh)
    diffs = diff_all(live, files)
    if not diffs:
        print(f"No drift: {gh.repo} already matches the files. Nothing to apply.")
        return 0
    print(format_diffs(diffs))
    steps = plan(diffs, files, ids)
    print("\nPlan:")
    for step in steps:
        print(f"  {step.method} {gh.url(step.path)}: {step.summary}")
    print()
    missing = run_guard(gh, files)
    if missing:
        raise SettingsError(
            f"Refusing to apply: {', '.join(missing)} never ran on the last merged pull request, "
            "so requiring it could block every merge.",
            "Fix the check's name or app in the ruleset file, or first merge a pull request that "
            "runs it.",
        )
    if not sys.stdin.isatty():
        raise SettingsError(
            "apply asks for confirmation, and standard input is not a terminal.",
            "Run `just repo-settings-apply` in a terminal.",
        )
    if input(f"\nApply these changes to {gh.repo}? Type y to apply: ").strip() != "y":
        print("Nothing applied.")
        return 1
    for step in steps:
        status, data = gh.request(step.method, step.path, step.body)
        if not 200 <= status < 300:
            raise SettingsError(
                f"{step.method} {gh.url(step.path)} answered {status}: {data}",
                "Fix the file, then run apply again: it redoes only what still differs.",
            )
        print(f"  done: {step.summary}")
    remaining = diff_all(read_live(gh)[0], files)
    if remaining:
        print("\nStill different after applying:\n" + format_diffs(remaining))
        return 1
    print(f"\nApplied: {gh.repo} matches the files.")
    return 0


MODES = {"export": mode_export, "check": mode_check, "guard": mode_guard, "apply": mode_apply}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export, check and apply the repository settings in .github/repo-settings/."
    )
    parser.add_argument("mode", choices=list(MODES))
    parser.add_argument("--repo", required=True, help="the repository, as OWNER/NAME")
    parser.add_argument("--dir", type=Path, default=SETTINGS_DIR, help="the settings directory")
    args = parser.parse_args(argv)
    try:
        return MODES[args.mode](preflight(args.repo), args.dir.resolve())
    except SettingsError as error:
        print(f"error: {error}", file=sys.stderr)
        print(f"fix: {error.fix}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
