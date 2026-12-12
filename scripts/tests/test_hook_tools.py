"""Tests for the hooks in scripts/hooks/ that run a tool: ruff.py, biome_check.py and
check_terms.py, and the run_tool.py they share. The tool itself is replaced, so these run in a
moment and need neither uv's server environment nor pnpm. Run them with `just hooks-test`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOKS = Path(__file__).resolve().parent.parent / "hooks"
sys.path.insert(0, str(HOOKS))

import biome_check
import cargo_fmt
import check_terms
import ruff
import run_tool

ROOT = HOOKS.parent.parent


class TestRunTool(unittest.TestCase):
    def test_strip_prefix_removes_only_a_leading_prefix(self) -> None:
        paths = ["server/src/a.py", "--fix", "web/server/b.ts", "server"]
        self.assertEqual(
            run_tool.strip_prefix(paths, "server/"),
            ["src/a.py", "--fix", "web/server/b.ts", "server"],
        )

    def test_root_is_the_repository_root(self) -> None:
        self.assertTrue((run_tool.ROOT / ".pre-commit-config.yaml").is_file())

    def test_a_program_not_on_path_exits_127(self) -> None:
        with mock.patch("sys.stderr") as stderr:
            self.assertEqual(run_tool.run("horkos-test-no-such-program", []), 127)
        printed = "".join(call.args[0] for call in stderr.write.call_args_list)
        self.assertIn("horkos-test-no-such-program is not installed or not on PATH.", printed)

    def test_the_exit_code_is_passed_on(self) -> None:
        code = run_tool.run(sys.executable, ["-c", "raise SystemExit(5)"])
        self.assertEqual(code, 5)

    def test_programs_are_found_with_which(self) -> None:
        # On Windows, which tries each PATHEXT extension, so pnpm finds pnpm.cmd.
        with (
            mock.patch.object(run_tool.shutil, "which", return_value="C:/bin/pnpm.CMD") as which,
            mock.patch.object(run_tool.subprocess, "run") as run,
        ):
            run.return_value = subprocess.CompletedProcess([], 0)
            run_tool.run("pnpm", ["--version"])
        which.assert_called_once_with("pnpm")
        self.assertEqual(run.call_args.args[0], ["C:/bin/pnpm.CMD", "--version"])


class Recorder:
    """Stands in for run_tool.run in the hook modules, and records each call."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.cwds: list[Path | None] = []

    def __call__(self, program: str, args: list[str], cwd: Path | None = None) -> int:
        self.calls.append((program, list(args)))
        self.cwds.append(cwd)
        return 0


class TestCargoFmt(unittest.TestCase):
    def test_runs_in_desktop_so_rustup_uses_the_pinned_toolchain(self) -> None:
        recorder = Recorder()
        with mock.patch.object(cargo_fmt, "run", recorder):
            cargo_fmt.main()
        self.assertEqual(
            recorder.calls,
            [("cargo", ["fmt", "--manifest-path", "src-tauri/Cargo.toml", "--check"])],
        )
        self.assertEqual(recorder.cwds, [ROOT / "desktop"])
        self.assertTrue((ROOT / "desktop" / "rust-toolchain.toml").is_file())


class TestRuff(unittest.TestCase):
    def test_runs_the_locked_ruff_in_server_on_paths_relative_to_it(self) -> None:
        recorder = Recorder()
        with mock.patch.object(ruff, "run", recorder):
            ruff.main(["check", "--fix", "--force-exclude", "server/src/horkos/cli.py"])
        self.assertEqual(
            recorder.calls,
            [
                (
                    "uv",
                    ["--directory", str(ROOT / "server"), "run", "--locked", "ruff", "check",
                     "--fix", "--force-exclude", "src/horkos/cli.py"],
                )
            ],
        )


class TestBiome(unittest.TestCase):
    def test_no_files_runs_nothing(self) -> None:
        recorder = Recorder()
        with mock.patch.object(biome_check, "run", recorder):
            self.assertEqual(biome_check.main([]), 0)
        self.assertEqual(recorder.calls, [])

    def test_runs_biome_from_web_on_paths_relative_to_it(self) -> None:
        recorder = Recorder()
        with mock.patch.object(biome_check, "run", recorder):
            biome_check.main(["web/src/App.tsx", "web/index.html"])
        self.assertEqual(
            recorder.calls,
            [
                (
                    "pnpm",
                    ["--dir", str(ROOT / "web"), "exec", "biome", "check", "--write",
                     "--files-ignore-unknown=true", "--no-errors-on-unmatched", "src/App.tsx",
                     "index.html"],
                )
            ],
        )


class TestTerms(unittest.TestCase):
    def test_an_update_scans_the_range_and_both_names(self) -> None:
        env = {
            "PRE_COMMIT_FROM_REF": "aaa",
            "PRE_COMMIT_TO_REF": "bbb",
            "PRE_COMMIT_LOCAL_BRANCH": "refs/heads/topic",
            "PRE_COMMIT_REMOTE_BRANCH": "refs/heads/topic",
        }
        self.assertEqual(
            check_terms.terms_args(env),
            ["--range", "aaa..bbb", "--name", "refs/heads/topic", "--name", "refs/heads/topic"],
        )

    def test_a_first_push_scans_the_whole_branch(self) -> None:
        env = {"PRE_COMMIT_LOCAL_BRANCH": "refs/heads/new", "PRE_COMMIT_REMOTE_BRANCH": "new"}
        self.assertEqual(
            check_terms.terms_args(env),
            ["--range", "refs/heads/new", "--name", "refs/heads/new", "--name", "new"],
        )

    def test_a_from_ref_alone_is_not_a_range(self) -> None:
        env = {"PRE_COMMIT_FROM_REF": "aaa", "PRE_COMMIT_LOCAL_BRANCH": "b"}
        self.assertEqual(check_terms.terms_args(env), ["--range", "b", "--name", "b"])

    def test_by_hand_it_scans_the_working_tree(self) -> None:
        self.assertEqual(check_terms.terms_args({}), [])
        self.assertEqual(check_terms.terms_args({"PRE_COMMIT_TO_REF": ""}), [])

    def test_runs_the_locked_horkos_in_server(self) -> None:
        recorder = Recorder()
        env = {"PRE_COMMIT_LOCAL_BRANCH": "b"}
        with mock.patch.object(check_terms, "run", recorder), mock.patch.dict(
            check_terms.os.environ, env, clear=True
        ):
            check_terms.main()
        self.assertEqual(
            recorder.calls,
            [
                (
                    "uv",
                    ["--directory", str(ROOT / "server"), "run", "--locked", "horkos", "check",
                     "terms", "--range", "b", "--name", "b"],
                )
            ],
        )


if __name__ == "__main__":
    unittest.main()


class TestTermsHookProcess(unittest.TestCase):
    """check_terms.py run as pre-commit runs it, with a fake uv first on PATH that prints the
    arguments it gets. On Windows the fake is a .bat, which shutil.which finds through PATHEXT.
    The scratch-repository demo in the pull request runs it through pre-commit and real pushes.
    """

    def run_hook(self, **refs: str) -> list[str]:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        fake = Path(work.name)
        printer = fake / "print_args.py"
        printer.write_text("import sys\nprint('\\n'.join(sys.argv[1:]))\n", encoding="utf-8")
        if os.name == "nt":
            (fake / "uv.bat").write_text(f'@"{sys.executable}" "{printer}" %*\n', encoding="utf-8")
        else:
            uv = fake / "uv"
            uv.write_text(f"#!{sys.executable}\n" + printer.read_text(), encoding="utf-8")
            uv.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PRE_COMMIT_")}
        env["PATH"] = f"{fake}{os.pathsep}{env.get('PATH', '')}"
        env |= {f"PRE_COMMIT_{name.upper()}": value for name, value in refs.items()}
        completed = subprocess.run(  # noqa: S603
            [sys.executable, str(HOOKS / "check_terms.py")],
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        return completed.stdout.splitlines()

    def test_an_update_or_a_new_branch_scans_from_ref_to_ref(self) -> None:
        # A new branch looks the same: pre-commit sets FROM_REF to the parent of the first new
        # commit.
        args = self.run_hook(
            from_ref="aaa111",
            to_ref="bbb222",
            local_branch="refs/heads/feat/x",
            remote_branch="refs/heads/feat/x",
        )
        self.assertEqual(args[-6:], ["--range", "aaa111..bbb222", "--name", "refs/heads/feat/x",
                                     "--name", "refs/heads/feat/x"])
        self.assertEqual(args[:2], ["--directory", str(ROOT / "server")])

    def test_with_no_refs_it_scans_the_working_tree(self) -> None:
        self.assertEqual(self.run_hook()[-3:], ["horkos", "check", "terms"])

    def test_the_hook_is_installed_at_pre_push(self) -> None:
        config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        self.assertIn("default_install_hook_types: [pre-commit, commit-msg, pre-push]", config)
        block = config[config.index("- id: check-terms") :]
        for line in (
            "entry: uv run --no-project python scripts/hooks/check_terms.py",
            "language: unsupported",
            "stages: [pre-push]",
            "always_run: true",
            "pass_filenames: false",
            "verbose: true",
        ):
            self.assertIn(line, block)

    def test_no_local_hook_runs_through_a_shell_or_a_shebang(self) -> None:
        config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        self.assertNotIn("unsupported_script", config)
        self.assertNotIn("bash", config)
        self.assertNotIn(".sh", config)
