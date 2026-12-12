"""Backup names, shared by horkos config migrate and the ledger: the first free name, and the
newest backup of a file."""

import os
from pathlib import Path

from horkos.backup_names import backup_path, newest_backup


def test_the_first_free_name(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.db"
    assert backup_path(ledger, 1) == tmp_path / "ledger.db.v1.bak"
    (tmp_path / "ledger.db.v1.bak").touch()
    (tmp_path / "ledger.db.v1-2.bak").touch()
    assert backup_path(ledger, 1) == tmp_path / "ledger.db.v1-3.bak"
    assert backup_path(ledger, 2) == tmp_path / "ledger.db.v2.bak"


def test_the_newest_backup_by_time(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger [Acme].db"
    assert newest_backup(ledger) is None
    names = ["ledger [Acme].db.v2.bak", "ledger [Acme].db.v1-2.bak", "ledger [Acme].db.v1.bak"]
    for age, name in enumerate(names):
        (tmp_path / name).touch()
        os.utime(tmp_path / name, ns=(age * 10**9, age * 10**9))
    for other in ("ledger [Acme].db.v1.bak.tmp", "ledger [Acme].db.vx.bak", "other.db.v9.bak"):
        (tmp_path / other).touch()
    assert newest_backup(ledger) == tmp_path / "ledger [Acme].db.v1.bak"
