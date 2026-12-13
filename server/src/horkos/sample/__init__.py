"""The sample repo: Acme Platform, a made-up project whose every commit hash is known in advance.

Review by Hash decides whether a review still holds by fingerprinting git history: patches,
rebases, sensitive paths, binary files, signed commits. Testing it needs real repositories, and
`build_sample_repo` makes one:

    main             o---o---o (v0.1.0)---o---o
                               \\               \\
    feature/clean               o---o           o'---o'  feature/clean-shifted
    feature/conflict            o               o''      feature/conflict-resolved
    ...and the reworded, migration, binary, signed and first branches, cut from main.

It returns a Manifest: every ref and its SHA, each branch tip's tree, and the situations the
story shows, by name. Tests refer to a situation by its name, never to a SHA.

The guarantee: the repository is the same byte for byte on every run, on Linux, macOS and
Windows: the same files, modes, commits, tags, signatures and SHAs. Every input to a hash is
fixed in code: the content (content.py), the modes (`git update-index --chmod`), the people
(people.py), the dates (clock.py), the line endings and config (git.py) and the signing key
(signing.py). tests/sample/test_reproducible.py proves it on every system in CI, against the
golden file server/tests/data/sample_repo_manifest.json.

Needs git 2.34 or later, and ssh-keygen, both checked at run time. See
docs/reference/sample-repo.md.
"""

from pathlib import Path

from horkos.sample.builder import SampleRepo
from horkos.sample.errors import SampleError
from horkos.sample.history import tell_story
from horkos.sample.manifest import Manifest, Situation


def build_sample_repo(folder: Path) -> Manifest:
    """Build Acme Platform into `folder`, which must not exist or be empty, and return its
    manifest. Raises SampleError when the folder is not empty or git or ssh-keygen is missing."""
    with SampleRepo.create(folder) as repo:
        return repo.manifest(tell_story(repo))


__all__ = ["Manifest", "SampleError", "SampleRepo", "Situation", "build_sample_repo"]
