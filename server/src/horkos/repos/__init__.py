"""horkos.repos: the repositories the room works in, read from horkos.yaml's repos.

repos lists every repository the room works in, what each is called, where it lives, where
finished work is pushed, and how strictly its work is reviewed, and Horkos works out which one
any piece of work belongs to, or says plainly when it can't.

    RepoRegistry.from_config(loaded)   the repos, in order; the first is the default
    inspect / inspect_all              every check on each, read-only and offline: RepoFacts
    resolve(registry, ...)             a piece of work's repo, and how it was found
    locate / named_in / owning         the evidence resolve weighs: a commit, a prompt, a path

Everything here only reads git, through the allowlist in horkos.repos.git: no fetch, no
network, no writes to your repositories, no git hooks and no fsmonitor. See
docs/reference/repositories.md.
"""

from horkos.repos.checks import Finding
from horkos.repos.errors import (
    AmbiguousRepo,
    ConflictingRepo,
    DubiousOwnership,
    GitNotAllowed,
    GitReadError,
    RepoError,
    UnknownRepo,
)
from horkos.repos.inspect import RepoFacts, inspect, inspect_all
from horkos.repos.location import refresh
from horkos.repos.registry import Repo, RepoRegistry, shown_path
from horkos.repos.resolve import Resolution, locate, named_in, owning, resolve
from horkos.repos.urls import RemoteAddress, parse_remote_url, strip_credentials

__all__ = [
    "AmbiguousRepo",
    "ConflictingRepo",
    "DubiousOwnership",
    "Finding",
    "GitNotAllowed",
    "GitReadError",
    "RemoteAddress",
    "Repo",
    "RepoError",
    "RepoFacts",
    "RepoRegistry",
    "Resolution",
    "UnknownRepo",
    "inspect",
    "inspect_all",
    "locate",
    "named_in",
    "owning",
    "parse_remote_url",
    "refresh",
    "resolve",
    "shown_path",
    "strip_credentials",
]
