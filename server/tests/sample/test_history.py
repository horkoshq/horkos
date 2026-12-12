"""The story: each situation really shows what its name says, in the built repo."""

from horkos.sample import SampleRepo, Situation
from horkos.sample.clock import START
from horkos.sample.content import EXECUTABLE
from tests.sample.fixtures import Sample

NAMES = [
    "clean",
    "shifted",
    "content-changed",
    "amended",
    "sensitive-diff-changed",
    "binaries",
    "signed",
    "first-build",
]


def refs(sample: Sample, name: str) -> tuple[str, str]:
    """The situation's before and after refs; a situation must have both to call this."""
    situation: Situation = sample.manifest.situation(name)
    assert situation.before is not None
    return situation.before, situation.after


def commits(repo: SampleRepo, ref: str) -> list[str]:
    """The commits `ref` adds to main, oldest first."""
    return repo.git.output("rev-list", "--reverse", f"main..{ref}").split()


def patches(repo: SampleRepo, ref: str) -> list[str]:
    """The patch of each commit `ref` adds to main, without the commits' headers."""
    return [repo.git.output("show", "--format=", commit) for commit in commits(repo, ref)]


def show(repo: SampleRepo, revision: str, format: str) -> str:
    return repo.git.output("log", "-1", f"--format={format}", revision)


def test_the_story_shows_every_situation_in_order(sample_repo: Sample) -> None:
    assert [situation.name for situation in sample_repo.manifest.situations] == NAMES


def test_clean_compares_a_branch_with_itself(sample_repo: Sample) -> None:
    before, after = refs(sample_repo, "clean")
    assert before == after == "refs/heads/feature/clean"


def test_shifted_has_the_same_patches_on_new_commits(sample_repo: Sample) -> None:
    repo, (before, after) = sample_repo.repo, refs(sample_repo, "shifted")
    assert patches(repo, after) == patches(repo, before)
    old, new = repo.git.output("rev-list", "-2", before), repo.git.output("rev-list", "-2", after)
    assert set(old.split()).isdisjoint(new.split())
    assert repo.sha(f"{after}~2") == repo.sha("main")
    assert show(repo, after, "%an %at") == show(repo, before, "%an %at")
    assert show(repo, after, "%ct") != show(repo, before, "%ct")


def test_content_changed_has_a_different_patch(sample_repo: Sample) -> None:
    repo, (before, after) = sample_repo.repo, refs(sample_repo, "content-changed")
    assert patches(repo, after) != patches(repo, before)
    assert '"version": "0.2.0", "region": "eu-west-1"' in repo.git.output(
        "show", f"{after}:api/routes.py"
    )


def test_amended_changes_the_message_and_nothing_else(sample_repo: Sample) -> None:
    repo, (before, after) = sample_repo.repo, refs(sample_repo, "amended")
    same = "%T %P %an %ae %at"
    assert show(repo, after, same) == show(repo, before, same)
    assert show(repo, after, "%s") != show(repo, before, "%s")
    assert int(show(repo, after, "%ct")) > int(show(repo, before, "%ct"))


def test_sensitive_diff_changed_differs_under_migrations_only(sample_repo: Sample) -> None:
    repo, (before, after) = sample_repo.repo, refs(sample_repo, "sensitive-diff-changed")
    changed = repo.git.output("diff", "--name-only", before, after)
    assert changed == "migrations/0002_add_account_email.sql"
    assert show(repo, after, "%P %s") == show(repo, before, "%P %s")


def test_binaries_differ_in_bytes_a_text_diff_doesn_t_show(sample_repo: Sample) -> None:
    repo, (before, after) = sample_repo.repo, refs(sample_repo, "binaries")
    assert repo.git.output("diff", "--name-only", before, after) == "assets/logo.png"
    # Without --binary, a patch names the two blobs on its index line and says no more.
    text_patches = [
        [line for line in repo.git.output("show", "--format=", ref).splitlines()
         if not line.startswith("index ")]
        for ref in (before, after)
    ]  # fmt: skip
    assert text_patches[0] == text_patches[1]
    assert text_patches[0][-1] == "Binary files a/assets/logo.png and b/assets/logo.png differ"


def test_signed_commits_verify_in_the_sample_repo(sample_repo: Sample) -> None:
    repo, situation = sample_repo.repo, sample_repo.manifest.situation("signed")
    signed = commits(repo, situation.after)
    assert len(signed) == 2
    for commit in signed:
        assert "gpgsig -----BEGIN SSH SIGNATURE-----" in repo.git.output("cat-file", "-p", commit)
        verified = repo.git.run("verify-commit", commit)
        assert 'Good "git" signature for sam@acme.example' in verified.stderr


def test_first_build_has_no_earlier_review(sample_repo: Sample) -> None:
    situation = sample_repo.manifest.situation("first-build")
    assert situation.before is None
    assert len(commits(sample_repo.repo, situation.after)) == 1


def test_every_commit_is_by_dana_or_sam_on_the_fake_clock(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    people = set(repo.git.output("log", "--all", "--format=%an <%ae>%n%cn <%ce>").splitlines())
    assert people == {"Dana Reyes <dana@acme.example>", "Sam Okafor <sam@acme.example>"}
    first = repo.git.output("rev-list", "--max-parents=0", "main")
    assert show(repo, first, "%at %ct") == f"{int(START.timestamp())} {int(START.timestamp())}"


def test_the_tag_is_annotated_and_the_script_executable(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    assert repo.git.output("cat-file", "-t", "v0.1.0") == "tag"
    for branch in sample_repo.manifest.branches:
        for path in EXECUTABLE:
            mode = repo.git.output("ls-tree", branch, "--", path).split()[0]
            assert mode == "100755", (branch, path)


def test_the_work_tree_is_left_clean_on_main(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    assert repo.git.output("symbolic-ref", "HEAD") == "refs/heads/main"
    assert repo.git.output("status", "--porcelain") == ""
