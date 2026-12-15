---
title: "Code map: backups"
description: "horkos.backups: Backups and restores of a project's state: horkos backup, and horkos restore. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# backups

Backups and restores of a project's state: horkos backup, and horkos restore.

**Depends on:** access, config, durable, files, horkos, ledger, logs, output, rooms, secrets, state.

**Used by:** cli, server, state.

**Tests:** [`server/tests/backups/`](https://github.com/horkoshq/horkos/tree/main/server/tests/backups/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`backups/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/__init__.py) | Backups and restores of a project's state: horkos backup, and horkos restore. | `CHECKS`, `EXCLUDED`, `INCLUDED`, `BackupError`, `Keys`, `Manifest`, `RecoveryFailed`, `Request` and 13 more | none |
| [`backups/age.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/age.py) | Running the age CLI: finding it, running it with a scrubbed environment, reading its errors. | `missing`, `age_tool`, `batchpass`, `kind`, `run`, `failure` | secrets |
| [`backups/apply.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/apply.py) | A restore's steps under the state lock, after the preview was confirmed: steps 3 to 9. | `run` | logs, state |
| [`backups/archive.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/archive.py) | A backup's bytes: its name, and the gzip tar archive written in one pass. | `automatic_prefix`, `automatic_name`, `kind_of`, `name_for`, `write_archive`, `send` | none |
| [`backups/check_commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/check_commands.py) | horkos backup verify and horkos backup list: check a backup, and list them. | `verify_command`, `list_command` | ledger, logs, output, secrets, state |
| [`backups/cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/cli.py) | Adds horkos backup, its verify, show and list, horkos backup auto, and horkos restore to the root app. | `register` | output |
| [`backups/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/commands.py) | horkos backup: make one verified backup. | `summary`, `backup_command` | ledger, output, state |
| [`backups/confirm.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/confirm.py) | horkos restore's preview, and the question after it. | `show`, `Asker` | output |
| [`backups/contents.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/contents.py) | What a backup holds, each with its reason, and the names its members may have. | `Member`, `Sources`, `Included`, `member_problem` | logs, state |
| [`backups/create.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/create.py) | Making a backup: snapshot, stream, hash, temporary file, verify, and only then the final name. | `Target`, `utc_now`, `create_backup` | files, ledger |
| [`backups/disk.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/disk.py) | Moved to horkos.durable. | `CHUNK`, `PAUSE`, `TRIES`, `new_private`, `private_folder`, `remove`, `remove_tree`, `replace` and 3 more | durable |
| [`backups/encrypt.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/encrypt.py) | age encryption: a backup any copy of the standard `age` tool can decrypt, even without Horkos. | `Keys`, `encrypt`, `decrypt` | secrets |
| [`backups/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/errors.py) | BackupError: every failure horkos backup and horkos restore show, with its fix and its code. | `BackupError`, `VerifyFailed`, `BackupCancelled`, `RestoreFailed`, `fail` | output |
| [`backups/excluded.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/excluded.py) | What a backup never holds, each with the names it has in the state folder and why. | `Excluded` | access, files, state |
| [`backups/extract.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/extract.py) | Reading a backup's archive safely, in one pass: every member is checked before a byte of it is written, and only into the folder the caller names. | `Counting`, `Walked`, `walk` | none |
| [`backups/file_reader.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/file_reader.py) | read_files: the files a backup holds, decided by the ledger snapshot inside it. | `Skipped`, `member_name`, `recorded`, `stored_path`, `check_stored`, `read_files` | files, ledger, rooms, state |
| [`backups/file_restore.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/file_restore.py) | A restore's files: staged from the backup, filled from this folder, and counted. | `FileCounts`, `fillable`, `count_files`, `target_in`, `fill` | none |
| [`backups/files_match.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/files_match.py) | files-match: the check that a backup holds exactly the files its own ledger records. | `held_by_hash`, `files_problem` | none |
| [`backups/journal.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/journal.py) | The restore journal: what makes a restore all or nothing, even when the machine dies halfway. | `Item`, `Journal`, `read_journal`, `swap`, `roll_back` | none |
| [`backups/keys.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/keys.py) | How a command gets the keys for a backup: never from an argument, a log or a file Horkos writes. | `refused`, `passphrase`, `for_encrypting`, `for_decrypting` | output, secrets |
| [`backups/listing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/listing.py) | The backups in some folders, newest first, read without decrypting anything. | `list_backups`, `check`, `peek`, `found_backups`, `from_name`, `row` | output |
| [`backups/lock.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/lock.py) | backup.lock: one backup of a project at a time, across processes and threads. | `holding`, `backup_lock` | output, state |
| [`backups/made.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/made.py) | What a made backup says about itself: its manifest, its log events, and the files left out. | `manifest_for`, `plural`, `files_words`, `held_counts`, `skipped_lines`, `log_created` | horkos, ledger, logs |
| [`backups/manifest.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/manifest.py) | The manifest: what a backup says about itself, written first in the archive, hashed last. | `ManifestError`, `LedgerFacts`, `ProjectFacts`, `FileEntry`, `HeldFiles`, `Manifest`, `digest_line` | none |
| [`backups/manifest_read.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/manifest_read.py) | Reading a manifest back: strict, and for every format this Horkos reads. | `parse` | none |
| [`backups/members.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/members.py) | The checks on one member of a backup's archive, and how its bytes are read or written. | `check_member`, `read_member`, `copy_member`, `inside` | none |
| [`backups/options.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/options.py) | The options horkos backup, its subcommands and horkos restore share. | `opt` | none |
| [`backups/prepare.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/prepare.py) | A restore's first step: refuse when it's unsafe, after the full verification, touching nothing. | `Request`, `Prepared`, `held`, `locked`, `prepare` | output, state |
| [`backups/preview.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/preview.py) | What horkos restore shows before it asks, and after it's done, in plain words. | `moment`, `span`, `difference`, `files_words`, `config_differs`, `after` | config, ledger, secrets |
| [`backups/readers.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/readers.py) | The readers: each gathers one INCLUDED entry's files, hashing them on the way, so the archive is built from those and nothing changes under it. | `copy_in`, `read_ledger`, `read_project`, `read_config`, `read_logs` | logs, state |
| [`backups/recovery.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/recovery.py) | Recovery after a crash: every restore the machine stopped part way is rolled back. | `RecoveryFailed`, `recover_restore` | ledger, logs, state |
| [`backups/restore.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/restore.py) | Restoring: horkos restore's whole path, and --undo's, in the safest order. | `Restored`, `restore`, `newest_pre_restore`, `undo_restore` | logs |
| [`backups/restore_command.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/restore_command.py) | horkos restore &lt;file>, and horkos restore --undo: put a verified backup in place, safely. | `restore_command`, `register` | output, state |
| [`backups/settings.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/settings.py) | The backups config section, resolved: where backups go, and the keys they're encrypted to. | `PRE_RESTORE` | config, state |
| [`backups/show.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/show.py) | horkos backup show: what a backup holds, in plain words, and its config snapshot to compare. | `show_backup`, `show_command`, `describe`, `held_words` | ledger, output, secrets |
| [`backups/snapshot.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/snapshot.py) | The ledger's consistent copy: what goes into a backup as state/ledger.db. | `take`, `integrity`, `read_facts`, `ledger_problems` | ledger |
| [`backups/staging.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/staging.py) | Staging and swapping a restore's files: the steps inside the state lock, between the pre-restore backup and the journal's done (horkos.backups.restore runs them in order). | `stage`, `checkpoint`, `drop_wal`, `final_check` | files, ledger, state |
| [`backups/verify.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/verify.py) | verify: every check a backup must pass before anything trusts it, by name. | `Verified`, `open_plain`, `verify_backup` | files, ledger |

## backups/automatic

Automatic backups: turn it on once, and Horkos keeps a rolling set of verified backups of your room, deleting only its own old ones, and tells you plainly if it ever can't.

**Depends on:** config, files, ledger, logs, output, secrets, state.

**Used by:** server.

**Tests:** [`server/tests/backups/automatic/`](https://github.com/horkoshq/horkos/tree/main/server/tests/backups/automatic/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`backups/automatic/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/__init__.py) | Automatic backups: turn it on once, and Horkos keeps a rolling set of verified backups of your room, deleting only its own old ones, and tells you plainly if it ever can't. | `AutoStatus`, `Job`, `Outcome`, `Scheduler`, `automatic_status`, `install`, `job_for`, `next_due` and 2 more | none |
| [`backups/automatic/checks.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/checks.py) | What an automatic run checks before it starts: the folder, the disk, and the keys. | `Place`, `place_for`, `same_disk`, `device`, `check_folder`, `needed_space`, `check_space`, `mode_of` and 2 more | config, secrets |
| [`backups/automatic/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/commands.py) | horkos backup auto: the one screen that answers "am I covered?", and its subcommands. | `auto_command`, `status_command`, `status_data` | output, state |
| [`backups/automatic/dry_run.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/dry_run.py) | What a run would do now, for horkos backup auto run --dry-run, writing nothing; and the state's size, which the free-space check needs before the first backup: the ledger with its -wal, and every… | `state_size`, `dry_run` | files |
| [`backups/automatic/enable.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/enable.py) | horkos backup auto enable and disable: turn automatic backups on or off in horkos.yaml. | `enable_command`, `disable_command` | config, output, state |
| [`backups/automatic/job.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/job.py) | Job: everything one automatic run needs, read from horkos.yaml and the state folder once; and Outcome, what a run did. | `Job`, `job_for`, `Outcome` | config |
| [`backups/automatic/leftovers.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/leftovers.py) | Leftovers: what a killed backup leaves, removed by the next automatic run. | `partial_name`, `leftovers`, `remove_leftovers` | logs |
| [`backups/automatic/rebuild.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/rebuild.py) | rebuilt(): a status from the folder alone, when the status file is missing or damaged. | `rebuilt` | none |
| [`backups/automatic/reporting.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/reporting.py) | What a run logs, and how it changes the status file: a skip, a failure, a success. | `skipped`, `failed`, `succeeded`, `when` | logs |
| [`backups/automatic/retention.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/retention.py) | Retention: deleting only what's safe to delete, and only this project's own automatic backups. | `Ours`, `Expired`, `ours`, `expired`, `prune` | logs |
| [`backups/automatic/run.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/run.py) | run_scheduled: one automatic backup, the one path the server's scheduler and `horkos backup auto run` both take, in this order: | `look`, `due`, `run_scheduled` | ledger, logs |
| [`backups/automatic/run_command.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/run_command.py) | horkos backup auto run: one scheduled backup now, in this process, through run_scheduled. | `run_command` | config, ledger, logs, output, state |
| [`backups/automatic/schedule.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/schedule.py) | When an automatic backup is due: next_due, the every and at settings, and the local time zone. | `parse_every`, `parse_at`, `next_due`, `due_time`, `exists`, `first_valid`, `local_zone` | none |
| [`backups/automatic/scheduler.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/scheduler.py) | The server's scheduler: a task that checks once a minute whether a backup is due, and makes it on a thread of its own so the room keeps answering. | `Scheduler` | logs |
| [`backups/automatic/screen.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/screen.py) | The screen of horkos backup auto, as lines: the warning first when there is one, then whether automatic backups are on, how often, where, how they're encrypted and kept, the last backup, the next,… | `every_words`, `keep_words`, `due_words`, `disk_words`, `screen` | ledger, state |
| [`backups/automatic/server_task.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/server_task.py) | install(): run the scheduler while the server runs, and say so in the log. | `install` | logs |
| [`backups/automatic/status.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/status.py) | automatic_status(): everything `horkos backup auto` shows, the one screen that answers "am I covered?". | `AutoStatus`, `automatic_status` | config, state |
| [`backups/automatic/status_file.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backups/automatic/status_file.py) | The status file, automatic-backups.json in the state folder: what the automatic runs did. | `Attempt`, `Success`, `Status`, `path_of`, `read_status`, `write_status` | state |
