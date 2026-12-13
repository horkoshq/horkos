"""The conformance cases for the backups section: each key's valid values and each rule broken.

CASES in cases.py takes these in place, so the corpus stays one list."""

from tests.config.schema.case_kit import Case, bad, ok, setting

KEY = "age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p"
"""The public key from age's own README."""
POST_QUANTUM = "age1pq1" + "q" * 1950
"""A post-quantum key's shape, as age-keygen makes by default since age 1.4."""
PRIVATE = "AGE-SECRET-KEY-1" + "Q" * 58


def to(*keys: object) -> Case:
    return ok(f"backups encrypt_to {len(keys)} keys", "backups.encrypt_to",
              setting("backups.encrypt_to", list(keys)))  # fmt: skip


def refused(name: str, key: str, value: object) -> Case:
    return bad(f"backups {name} refused", f"backups.{key}", setting(f"backups.{key}", value))


BACKUPS_CASES: list[Case] = [
    ok("backups empty", "backups", setting("backups", {})),
    bad("backups is a list", "backups", setting("backups", ["age1"])),
    bad("unknown backups key", "backups", setting("backups.passphrase", "hunter2")),
    ok("backups destination", "backups.destination", setting("backups.destination", "~/b")),
    ok("backups destination null", "backups.destination", setting("backups.destination", None)),
    refused("empty destination", "destination", ""),
    refused("destination a number", "destination", 7),
    to(),
    to(KEY),
    to(KEY, POST_QUANTUM),
    refused("a private key", "encrypt_to", [PRIVATE]),
    refused("an uppercase key", "encrypt_to", [KEY.upper()]),
    refused("a short key", "encrypt_to", [KEY[:-1]]),
    refused("a key with b in it", "encrypt_to", [KEY[:-1] + "b"]),
    refused("an ssh key", "encrypt_to", ["ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI"]),
    refused("encrypt_to a string", "encrypt_to", KEY),
]
