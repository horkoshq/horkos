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


def auto(name: str, key: str, value: object, valid: bool = True) -> Case:
    keys = f"backups.automatic.{key}"
    data = setting(keys, value)
    return (ok if valid else bad)(f"automatic {name}", keys, data)


def with_keys(encrypt: object, recipients: list[str]) -> dict[str, object]:
    data = setting("backups.automatic.encrypt", encrypt)
    return setting("backups.encrypt_to", recipients, data) if recipients else data


AUTOMATIC_CASES: list[Case] = [
    ok("automatic empty", "backups.automatic", setting("backups.automatic", {})),
    bad("automatic a list", "backups.automatic", setting("backups.automatic", [True])),
    bad("unknown automatic key", "backups.automatic", setting("backups.automatic.when", "1d")),
    auto("enabled", "enabled", True),
    auto("enabled a word", "enabled", "yes", valid=False),
    auto("every 1h", "every", "1h"),
    auto("every 720h", "every", "720h"),
    auto("every 30d", "every", "30d"),
    auto("every 0h", "every", "0h", valid=False),
    auto("every 721h", "every", "721h", valid=False),
    auto("every 31d", "every", "31d", valid=False),
    auto("every in minutes", "every", "90m", valid=False),
    auto("every a number", "every", 1, valid=False),
    ok(
        "automatic at with days",
        "backups.automatic.at backups.automatic.every",
        setting("backups.automatic.at", "03:30", setting("backups.automatic.every", "7d")),
    ),
    auto("at with the default every", "at", "23:59"),
    auto("at null", "at", None),
    auto("at 24:00", "at", "24:00", valid=False),
    auto("at 3:30", "at", "3:30", valid=False),
    bad(
        "automatic at with hours",
        "backups.automatic.at backups.automatic.every",
        setting("backups.automatic.at", "03:30", setting("backups.automatic.every", "24h")),
    ),
    auto("folder", "folder", "/mnt/backup-disk/horkos"),
    auto("folder empty", "folder", "", valid=False),
    auto("keep_last 1", "keep_last", 1),
    auto("keep_last 1000", "keep_last", 1000),
    auto("keep_last 0", "keep_last", 0, valid=False),
    auto("keep_last 1001", "keep_last", 1001, valid=False),
    auto("keep_days 30", "keep_days", 30),
    auto("keep_days null", "keep_days", None),
    auto("keep_days 3651", "keep_days", 3651, valid=False),
    auto("keep_days 0", "keep_days", 0, valid=False),
    auto("encrypt passphrase", "encrypt", "passphrase"),
    auto("encrypt none", "encrypt", "none"),
    auto("encrypt null", "encrypt", None),
    auto("encrypt yes", "encrypt", "yes", valid=False),
    ok("automatic encrypt keys with a key", "backups.automatic.encrypt", with_keys("keys", [KEY])),
    bad("automatic encrypt keys without a key", "backups.automatic.encrypt", with_keys("keys", [])),
    auto("with_logs", "with_logs", True),
    auto("with_logs a word", "with_logs", "no", valid=False),
]
"""backups.automatic: each key's valid values and each rule broken, the two across keys
included: at needs every in days, and encrypt: keys needs backups.encrypt_to."""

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
    *AUTOMATIC_CASES,
]
