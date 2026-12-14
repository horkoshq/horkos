"""Tests for scripts/repo_settings_model.py: the stable export, the diff, the plan and the guard.

They run on JSON recorded from the GitHub API in fixtures/, never on live calls. Run them with
`just scripts-test`.
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from repo_settings_model import (
    ABSENT,
    PAGES_FILE,
    REPOSITORY_FILE,
    SettingsError,
    diff,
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

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TOGGLES_ON = {
    "dependabot_security_updates": True,
    "private_vulnerability_reporting": True,
    "vulnerability_alerts": True,
}
ACTIONS_SET = {"fork_pr_contributor_approval": "all_external_contributors"}
STATUS_CHECKS = {
    "type": "required_status_checks",
    "parameters": {
        "do_not_enforce_on_create": False,
        "strict_required_status_checks_policy": True,
        "required_status_checks": [
            {"context": "CI passed", "integration_id": 15368},
            {"context": "DCO sign-off", "integration_id": 15368},
        ],
    },
}


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def live_documents() -> dict[str, Any]:
    return {
        REPOSITORY_FILE: export_repository(fixture("repository.json"), TOGGLES_ON, ACTIONS_SET),
        "ruleset-main.json": export_ruleset(fixture("ruleset-29294254.json")),
    }


def check_runs() -> list[dict[str, Any]]:
    return [run for page in fixture("check-runs.json") for run in page["check_runs"]]


class StableExportTest(unittest.TestCase):
    def test_ruleset_drops_ids_timestamps_and_links(self) -> None:
        exported = export_ruleset(fixture("ruleset-29294254.json"))
        kept = ["bypass_actors", "conditions", "enforcement", "name", "rules", "target"]
        self.assertEqual(sorted(exported), kept)
        for dropped in ("id", "node_id", "created_at", "updated_at", "_links", "source"):
            self.assertNotIn(f'"{dropped}"', dump(exported))

    def test_keys_and_lists_are_sorted(self) -> None:
        raw = fixture("ruleset-29294254.json")
        shuffled = copy.deepcopy(raw)
        shuffled["rules"].reverse()
        shuffled["conditions"]["ref_name"]["include"] = ["refs/heads/b", "~DEFAULT_BRANCH"]
        raw["conditions"]["ref_name"]["include"] = ["~DEFAULT_BRANCH", "refs/heads/b"]
        self.assertEqual(dump(export_ruleset(raw)), dump(export_ruleset(shuffled)))
        exported = export_ruleset(raw)
        types = [rule["type"] for rule in exported["rules"]]
        self.assertEqual(types, sorted(types))
        self.assertEqual(list(exported), sorted(exported))

    def test_dump_is_stable_and_ends_with_a_newline(self) -> None:
        exported = export_ruleset(fixture("ruleset-29294254.json"))
        text = dump(exported)
        self.assertTrue(text.endswith("}\n"))
        self.assertEqual(dump(json.loads(text)), text)

    def test_repository_settings(self) -> None:
        document = export_repository(fixture("repository.json"), TOGGLES_ON, ACTIONS_SET)
        self.assertEqual(document["default_branch"], "main")
        self.assertEqual(document["merge"]["squash_merge_commit_title"], "PR_TITLE")
        self.assertIs(document["merge"]["allow_merge_commit"], False)
        self.assertEqual(
            document["security"],
            {**TOGGLES_ON, "secret_scanning": True, "secret_scanning_push_protection": True},
        )
        self.assertEqual(document["actions"], ACTIONS_SET)
        for dropped in ("id", "node_id", "permissions", "merge_commit_title", "created_at"):
            self.assertNotIn(f'"{dropped}"', dump(document))

    def test_ruleset_file_name(self) -> None:
        self.assertEqual(ruleset_file("main"), "ruleset-main.json")
        self.assertEqual(ruleset_file("Release tags!"), "ruleset-release-tags.json")


class DiffTest(unittest.TestCase):
    def test_no_drift_when_files_match(self) -> None:
        live = live_documents()
        self.assertEqual(diff_all(live, copy.deepcopy(live)), [])

    def test_list_order_is_not_drift(self) -> None:
        live = live_documents()
        files = copy.deepcopy(live)
        files["ruleset-main.json"]["rules"].reverse()
        self.assertEqual(diff_all(live, files), [])

    def test_changed_setting(self) -> None:
        live = live_documents()
        files = copy.deepcopy(live)
        files[REPOSITORY_FILE]["merge"]["allow_auto_merge"] = False
        [item] = diff_all(live, files)
        self.assertEqual(item.path, ("merge", "allow_auto_merge"))
        self.assertEqual((item.live, item.want), (True, False))

    def test_added_rule_is_named_by_type(self) -> None:
        live = live_documents()
        files = copy.deepcopy(live)
        files["ruleset-main.json"]["rules"].append(STATUS_CHECKS)
        [item] = diff_all(live, files)
        self.assertEqual(item.path, ("rules", "[required_status_checks]"))
        self.assertIs(item.live, ABSENT)
        output = format_diffs([item])
        self.assertIn("ruleset-main.json: rules[required_status_checks]", output)
        self.assertIn("  live: (absent)", output)
        self.assertIn('"context": "CI passed"', output)
        self.assertNotIn(" \n", output)

    def test_changed_rule_parameter(self) -> None:
        live = live_documents()
        files = copy.deepcopy(live)
        rules = files["ruleset-main.json"]["rules"]
        [pull_request] = [rule for rule in rules if rule["type"] == "pull_request"]
        pull_request["parameters"]["required_approving_review_count"] = 1
        [item] = diff_all(live, files)
        self.assertEqual(
            item.path, ("rules", "[pull_request]", "parameters", "required_approving_review_count")
        )
        self.assertIn(
            "rules[pull_request].parameters.required_approving_review_count", format_diffs([item])
        )

    def test_missing_live_ruleset_is_the_whole_file(self) -> None:
        [item] = diff(ABSENT, {"name": "tags"}, "ruleset-tags.json")
        self.assertEqual(item.path, ())
        self.assertIn("ruleset-tags.json: (whole file)", format_diffs([item]))


class PlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.live = live_documents()
        self.files = copy.deepcopy(self.live)

    def plan_steps(self) -> list[tuple[str, str, Any]]:
        steps = plan(diff_all(self.live, self.files), self.files, {"main": 29294254})
        return [(step.method, step.path, step.body) for step in steps]

    def test_nothing_to_do_when_there_is_no_drift(self) -> None:
        self.assertEqual(self.plan_steps(), [])

    def test_patch_holds_only_what_differs(self) -> None:
        self.files[REPOSITORY_FILE]["merge"]["delete_branch_on_merge"] = False
        self.files[REPOSITORY_FILE]["features"]["has_wiki"] = True
        self.files[REPOSITORY_FILE]["security"]["secret_scanning_push_protection"] = False
        body = {
            "delete_branch_on_merge": False,
            "has_wiki": True,
            "security_and_analysis": {"secret_scanning_push_protection": {"status": "disabled"}},
        }
        self.assertEqual(self.plan_steps(), [("PATCH", "", body)])

    def test_toggles_use_their_endpoints_in_dependency_order(self) -> None:
        self.files[REPOSITORY_FILE]["security"]["vulnerability_alerts"] = False
        self.files[REPOSITORY_FILE]["security"]["dependabot_security_updates"] = False
        self.assertEqual(
            self.plan_steps(),
            [
                ("DELETE", "automated-security-fixes", None),
                ("DELETE", "vulnerability-alerts", None),
            ],
        )
        self.live, self.files = self.files, self.live
        self.assertEqual(
            self.plan_steps(),
            [("PUT", "vulnerability-alerts", None), ("PUT", "automated-security-fixes", None)],
        )

    def test_fork_approval_uses_its_endpoint(self) -> None:
        self.files[REPOSITORY_FILE]["actions"]["fork_pr_contributor_approval"] = (
            "first_time_contributors"
        )
        self.assertEqual(
            self.plan_steps(),
            [
                (
                    "PUT",
                    "actions/permissions/fork-pr-contributor-approval",
                    {"approval_policy": "first_time_contributors"},
                )
            ],
        )

    def test_changed_ruleset_is_replaced_whole(self) -> None:
        self.files["ruleset-main.json"]["rules"].append(STATUS_CHECKS)
        [(method, path, body)] = self.plan_steps()
        self.assertEqual((method, path), ("PUT", "rulesets/29294254"))
        self.assertEqual(body, json.loads(dump(self.files["ruleset-main.json"])))
        self.assertNotIn("id", body)

    def test_new_ruleset_is_created(self) -> None:
        self.files["ruleset-tags.json"] = {"name": "tags", "target": "tag", "rules": []}
        [(method, path, body)] = self.plan_steps()
        self.assertEqual((method, path, body["name"]), ("POST", "rulesets", "tags"))

    def test_plan_is_empty_once_applied(self) -> None:
        self.files["ruleset-main.json"]["rules"].append(STATUS_CHECKS)
        self.files[REPOSITORY_FILE]["merge"]["allow_auto_merge"] = False
        self.assertEqual(len(self.plan_steps()), 2)
        self.live = copy.deepcopy(self.files)
        self.assertEqual(self.plan_steps(), [])


class PagesTest(unittest.TestCase):
    """GitHub Pages, from a GET /pages response recorded on a site built by a workflow."""

    def setUp(self) -> None:
        self.live = live_documents()
        self.files = copy.deepcopy(self.live)
        self.files[PAGES_FILE] = {"build_type": "workflow", "cname": None, "https_enforced": True}

    def plan_steps(self) -> list[tuple[str, str, Any]]:
        steps = plan(diff_all(self.live, self.files), self.files, {"main": 29294254})
        return [(step.method, step.path, step.body) for step in steps]

    def test_export_keeps_only_the_settings(self) -> None:
        self.assertEqual(export_pages(fixture("pages.json")), self.files[PAGES_FILE])

    def test_pages_off_is_the_whole_file_and_is_created(self) -> None:
        diffs = diff_all(self.live, self.files)
        found = [(item.file, item.path, item.live) for item in diffs]
        self.assertEqual(found, [(PAGES_FILE, (), ABSENT)])
        self.assertIn("pages.json: (whole file)", format_diffs(diffs))
        self.assertEqual(self.plan_steps(), [("POST", "pages", {"build_type": "workflow"})])

    def test_create_then_sets_what_a_new_site_lacks(self) -> None:
        self.files[PAGES_FILE]["cname"] = "docs.example.org"
        self.assertEqual(
            self.plan_steps(),
            [
                ("POST", "pages", {"build_type": "workflow"}),
                ("PUT", "pages", {"cname": "docs.example.org"}),
            ],
        )

    def test_changed_setting_is_updated(self) -> None:
        self.live[PAGES_FILE] = export_pages(fixture("pages.json"))
        self.live[PAGES_FILE]["build_type"] = "legacy"
        self.assertEqual(self.plan_steps(), [("PUT", "pages", {"build_type": "workflow"})])
        self.live[PAGES_FILE]["build_type"] = "workflow"
        self.assertEqual(self.plan_steps(), [])

    def test_pages_file_is_not_a_ruleset(self) -> None:
        self.files["ruleset-main.json"]["rules"].append(STATUS_CHECKS)
        self.files[PAGES_FILE]["rules"] = [STATUS_CHECKS]
        contexts = [("CI passed", 15368), ("DCO sign-off", 15368)]
        self.assertEqual(required_contexts(self.files), contexts)

    def test_unknown_or_wrong_settings_are_refused(self) -> None:
        for change, message in (
            ({"source": {"branch": "main"}}, "must have exactly"),
            ({"build_type": "jekyll"}, "build_type must be one of"),
        ):
            documents = copy.deepcopy(self.files)
            documents[PAGES_FILE].update(change)
            with tempfile.TemporaryDirectory() as temp:
                for name, document in documents.items():
                    (Path(temp) / name).write_text(dump(document), encoding="utf-8")
                with self.assertRaisesRegex(SettingsError, message):
                    load_files(Path(temp))


class GuardTest(unittest.TestCase):
    def test_all_contexts_present_are_accepted(self) -> None:
        files = {"ruleset-main.json": {"name": "main", "rules": [STATUS_CHECKS]}}
        found, missing = guard(required_contexts(files), check_runs())
        self.assertEqual(found, ["CI passed (app 15368)", "DCO sign-off (app 15368)"])
        self.assertEqual(missing, [])

    def test_missing_context_is_refused(self) -> None:
        contexts = [("CI passed", 15368), ("CI pased", 15368)]
        found, missing = guard(contexts, check_runs())
        self.assertEqual((found, missing), (["CI passed (app 15368)"], ["CI pased (app 15368)"]))

    def test_run_from_another_app_does_not_count(self) -> None:
        # "CodeQL" is a check run from the GitHub Advanced Security app, not GitHub Actions.
        self.assertEqual(guard([("CodeQL", 15368)], check_runs())[1], ["CodeQL (app 15368)"])
        self.assertEqual(guard([("CodeQL", None)], check_runs())[1], [])

    def test_run_still_in_progress_does_not_count(self) -> None:
        runs = [{"name": "CI passed", "status": "in_progress", "app": {"id": 15368}}]
        self.assertEqual(guard([("CI passed", 15368)], runs)[1], ["CI passed (app 15368)"])

    def test_latest_merged_pull(self) -> None:
        pulls = fixture("pulls.json")
        unmerged = {"number": 99, "merged_at": None, "head": {"sha": "0" * 40}}
        self.assertEqual(latest_merged_pull([unmerged, *pulls])["number"], 19)  # type: ignore[index]
        self.assertIsNone(latest_merged_pull([unmerged]))


class LoadFilesTest(unittest.TestCase):
    def write(self, directory: Path, documents: dict[str, Any]) -> None:
        for name, document in documents.items():
            (directory / name).write_text(dump(document), encoding="utf-8")

    def test_loads_a_valid_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            self.write(Path(temp), live_documents())
            self.assertEqual(load_files(Path(temp)), live_documents())

    def test_unknown_setting_is_refused(self) -> None:
        documents = live_documents()
        documents[REPOSITORY_FILE]["merge"]["allow_forking"] = True
        with tempfile.TemporaryDirectory() as temp:
            self.write(Path(temp), documents)
            with self.assertRaisesRegex(SettingsError, "merge must have exactly"):
                load_files(Path(temp))

    def test_ruleset_with_an_id_is_refused(self) -> None:
        documents = live_documents()
        documents["ruleset-main.json"]["id"] = 29294254
        with tempfile.TemporaryDirectory() as temp:
            self.write(Path(temp), documents)
            with self.assertRaisesRegex(SettingsError, "only these fields"):
                load_files(Path(temp))

    def test_missing_repository_file_is_refused(self) -> None:
        with (
            tempfile.TemporaryDirectory() as temp,
            self.assertRaisesRegex(SettingsError, "is missing"),
        ):
            load_files(Path(temp))


if __name__ == "__main__":
    unittest.main()
