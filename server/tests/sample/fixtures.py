"""The sample repo fixtures, registered for every test in tests/conftest.py.

`sample_build` builds Acme Platform once per test session, in a temporary folder. No test changes
it: `sample_repo` gives each test its own fresh copy, opened as a SampleRepo, with the manifest of
the build. A test that extends the repo does it on its copy, through the builder:

    def test_something(sample_repo: Sample) -> None:
        shifted = sample_repo.manifest.situation("shifted")
        sample_repo.repo.switch("main")
"""

import shutil
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

import pytest

from horkos.sample import Manifest, SampleRepo, build_sample_repo


@dataclass(frozen=True, slots=True)
class SampleBuild:
    """The session's one build: where it is, and its manifest. Never change the folder."""

    folder: Path
    manifest: Manifest


@dataclass(frozen=True, slots=True)
class Sample:
    """A test's own copy of the sample repo, opened for building on, and the build's manifest."""

    repo: SampleRepo
    manifest: Manifest


@pytest.fixture(scope="session")
def sample_build(tmp_path_factory: pytest.TempPathFactory) -> SampleBuild:
    folder = tmp_path_factory.mktemp("sample-build") / "acme"
    return SampleBuild(folder, build_sample_repo(folder))


@pytest.fixture
def sample_repo(sample_build: SampleBuild, tmp_path: Path) -> Generator[Sample]:
    # A folder copy, not a clone: a clone leaves .git/config and .git/allowed_signers behind, so
    # verify-commit would fail, and it turns every branch but one into a remote-tracking ref.
    # copytree keeps the modes on disk too.
    copy = tmp_path / "acme"
    shutil.copytree(sample_build.folder, copy, symlinks=True)
    with SampleRepo.open(copy) as repo:
        yield Sample(repo, sample_build.manifest)
