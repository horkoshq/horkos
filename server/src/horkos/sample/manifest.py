"""The Manifest: what a built sample repo holds, so tests name situations instead of SHAs.

After the story is told, the manifest lists every ref with its full SHA, the tree of each branch
tip, and every situation: a name, a one-line description, and the refs it compares. Tests ask
for `manifest.situation("shifted")` and read its refs; they never hardcode a SHA, so changing the
story on purpose moves hashes in one place only, the golden file, where a reviewer sees them.

`--json` prints `Manifest.to_json()`, and server/tests/data/sample_repo_manifest.json is that
document as committed.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from horkos.output import JsonValue
from horkos.sample.git import Git

FORMAT = 1
"""The manifest document's format. Raise it when a field changes meaning."""

BRANCHES = "refs/heads/"


@dataclass(frozen=True, slots=True)
class Situation:
    """A situation the protocol must handle, as the sample repo shows it.

    `before` is the ref a review was given on, or None for a first build, which has nothing to
    compare against. `after` is the ref as it stands now. Both are full ref names.
    """

    name: str
    description: str
    before: str | None
    after: str

    def to_json(self) -> dict[str, JsonValue]:
        return {
            "name": self.name,
            "description": self.description,
            "before": self.before,
            "after": self.after,
        }


@dataclass(frozen=True, slots=True)
class Manifest:
    """Every ref of a sample repo and its SHA, each branch tip's tree, and the situations."""

    refs: Mapping[str, str]
    trees: Mapping[str, str]
    situations: tuple[Situation, ...]

    def situation(self, name: str) -> Situation:
        """The situation called `name`. Raises KeyError naming the ones there are."""
        for situation in self.situations:
            if situation.name == name:
                return situation
        names = ", ".join(each.name for each in self.situations)
        raise KeyError(f"no situation called {name!r}: there are {names}")

    def sha(self, ref: str) -> str:
        """The SHA of `ref`, a full ref name such as refs/heads/main."""
        return self.refs[ref]

    @property
    def branches(self) -> tuple[str, ...]:
        """The branch names, without refs/heads/, in ref order."""
        return tuple(ref.removeprefix(BRANCHES) for ref in self.refs if ref.startswith(BRANCHES))

    def to_json(self) -> dict[str, JsonValue]:
        """The manifest as --json prints it and the golden file holds it."""
        return {
            "format": FORMAT,
            "refs": dict(self.refs),
            "trees": dict(self.trees),
            "situations": [situation.to_json() for situation in self.situations],
        }


def read_manifest(git: Git, situations: Sequence[Situation]) -> Manifest:
    """Read every ref of the repository `git` runs in, with one for-each-ref, sorted by name."""
    refs: dict[str, str] = {}
    trees: dict[str, str] = {}
    lines = git.output("for-each-ref", "--format=%(refname) %(objectname) %(tree)").splitlines()
    for ref, sha, *tree in (line.split(" ") for line in lines):
        refs[ref] = sha
        if ref.startswith(BRANCHES):
            trees[ref] = tree[0]
    return Manifest(refs, trees, tuple(situations))
