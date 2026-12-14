"""The repositories' error codes, repos.*: horkos repos, its checks, and finding a piece of
work's repo. See docs/reference/repositories.md, whose problems section matches these.
"""

from horkos.errors.entry import ErrorCode, entry

CHECK = "run horkos repos check, which names each problem and its fix."

# fmt: off
REPO_ENTRIES: tuple[tuple[str, ErrorCode], ...] = (
    entry("repos.failed", "A repository can't be used", "Horkos can't use a repository in "
          "repos as it is configured.", ("A path, remote or branch that doesn't match the clone.",),
          (CHECK,)),
    entry("repos.unknown", "No repo has that id", "An id, or a prompt's Repo: line, names no "
          "repository in repos. Horkos never falls back to the default for it.",
          ("A typo in the id.", "A repo renamed in horkos.yaml after work recorded its old id."),
          ("use an id that horkos repos lists.", "add the repository with horkos repos add.")),
    entry("repos.ambiguous", "The repo can't be told", "A commit is in more than one repository, "
          "as a fork and its upstream share history, and nothing else says which one the work "
          "is in.", ("Two repos are a fork and its upstream.",),
          ("name the repo: add a Repo: line to the prompt, such as Repo: shop.",)),
    entry("repos.conflicting", "The evidence names two repos", "Two pieces of evidence about "
          "a piece of work's repo, such as the prompt's Repo: line and its commit, name "
          "different repositories. Horkos never picks one.",
          ("The prompt names the wrong repo.", "The work runs in another repo's folder."),
          ("correct the one that's wrong, as the message names them.",)),
    entry("repos.git-failed", "git can't read a repository", "Reading a repository with git "
          "failed, so its checks can't be trusted.",
          ("git took more than 10 seconds, as on a disk that doesn't answer.",
           "git isn't installed, or is older than 2.34."),
          ("check the disk, or install git 2.34 or later, then run horkos repos check.",)),
    entry("repos.dubious-ownership", "git refuses another user's repository", "git won't read a "
          "repository that belongs to another user unless safe.directory lists it. Horkos never "
          "changes that setting.", ("The clone was made by another user, or with sudo.",),
          ("if you trust it, run git config --global --add safe.directory <path>.",
           "or make the clone yours, such as with chown.")),
    entry("repos.bad-commit", "That isn't a commit SHA", "A commit given to find a piece of "
          "work's repo isn't 7 to 40 hex digits, so it's never passed to git.",
          ("A branch name or an option where a SHA goes.",), ("give the commit's SHA.",)),
    entry("repos.cant-add", "The folder can't be added as a repo", "horkos repos add takes the "
          "top folder of a git working tree that repos doesn't list yet.",
          ("A folder inside a clone, a bare repository, or one listed already.",),
          ("pass the clone's top folder.", "or keep the entry that lists it already.")),
    entry("repos.last-repo", "The last repo can't be removed", "A room needs at least one "
          "repository under repos, so horkos repos remove keeps the last.",
          ("It's the only entry under repos.",),
          ("add the repository that replaces it first, with horkos repos add.",)),
)
# fmt: on
