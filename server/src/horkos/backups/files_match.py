"""files-match: the check that a backup holds exactly the files its own ledger records.

verify builds the file book from the extracted ledger, as read_files did from the snapshot
(file_reader.recorded), and files_problem compares it with the archive: the file members must be
exactly the recorded files less those held_files says were left out, each named by its manifest
SHA-256, whose bytes the members check has already proved. held_files' count and bytes must be
the members'. A format 1 backup, made before backups held files, passes holding none. A problem
names the first file by its SHA-256 alone, never anything a person typed.
"""

from horkos.backups.contents import FILES
from horkos.backups.manifest import Manifest


def held_by_hash(manifest: Manifest) -> dict[str, int]:
    """The size of each file the backup holds, by the SHA-256 its member is named by."""
    return {e.path.rsplit("/", 1)[1]: e.size for e in manifest.files if e.path.startswith(FILES)}


def files_problem(manifest: Manifest, recorded: dict[str, int]) -> str | None:
    """What's wrong with the files `manifest` lists against the `recorded` sizes, or None."""
    held, info = held_by_hash(manifest), manifest.held_files
    if info is None:
        first = next(iter(sorted(held)), None)
        return None if first is None else f"a format 1 backup holds no files, and it holds {first}."
    left = info.left_out
    if strays := sorted(left - set(recorded)):
        return f"the manifest says {strays[0]} was left out, and the ledger doesn't record it."
    if lost := sorted(set(recorded) - left - set(held)):
        return f"the ledger records {lost[0]} and the archive doesn't hold it."
    if extra := sorted(set(held) - (set(recorded) - left)):
        return f"the archive holds {extra[0]}, and the ledger doesn't record it as held."
    for each in manifest.files:
        sha256 = each.path.rsplit("/", 1)[1]
        if each.path.startswith(FILES) and each.sha256 != sha256:
            return f"the member named {sha256} holds the bytes of {each.sha256}."
    if (info.count, info.bytes) != (len(held), sum(held.values())):
        return (
            f"held_files says {info.count} files, {info.bytes} bytes; the archive holds "
            f"{len(held)}, {sum(held.values())} bytes."
        )
    return None
