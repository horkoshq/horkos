---
title: Automatic backups
description: "Turn automatic backups on once, and Horkos keeps a rolling set of verified backups of your room, deletes only its own old ones, and tells you plainly when one fails."
---

# Automatic backups

Turn them on once, and Horkos keeps a rolling set of verified backups of your room, deletes only its own old ones, and tells you plainly if it ever can't.

Every automatic backup is made by the same code as `horkos backup`, with the same checks before it gets its name, so everything in [Backups](backups.md) holds for them too. They're off until you turn them on: where they go, whether they're encrypted and how much disk they may use are your decisions.

## Turning them on

```console
$ horkos backup auto enable --every 1d --at 03:30 --keep-last 7 --keep-days 30 --folder /media/dana/backup-disk/horkos
--- horkos.yaml (now)
+++ horkos.yaml (after)
@@ -9,3 +9,11 @@
 agents:
   - id: reviewer
     role: roles/reviewer.md
+backups:
+  automatic:
+    enabled: true
+    every: 1d
+    at: 03:30
+    folder: /media/dana/backup-disk/horkos
+    keep_last: 7
+    keep_days: 30
Backups go to /media/dana/backup-disk/horkos. Not encrypted.
Apply this change to horkos.yaml? [y/N] y
Turned on automatic backups in horkos.yaml. A running server uses it from its next start: horkos stop, then horkos serve.
```

It shows the change to `horkos.yaml` before writing it, and keeps your comments and layout. Before it asks, it runs the checks the server will: the folder must exist, and the encryption must have what it needs. `--yes` answers for a script. `horkos backup auto disable` turns them off again and deletes nothing.

The settings, all under `backups.automatic` in the [configuration reference](../reference/configuration.md):

| Key | Default | What it does |
| --- | --- | --- |
| `enabled` | `false` | Turns them on. |
| `every` | `1d` | How often: whole hours or days, from `1h` to `30d`. |
| `at` | none | A local time of day, `"HH:MM"` in quotes, when `every` is in days. |
| `folder` | `backups.destination`, else the state folder's `backups` | Where they go. Horkos never creates a folder you name. |
| `keep_last` | `7` | Keep the newest this many. |
| `keep_days` | none | Also keep every one younger than this many days. |
| `encrypt` | `keys` when `backups.encrypt_to` is set, else `none` | `keys`, `passphrase` or `none`. |
| `with_logs` | `false` | Include the log files. |

The server checks once a minute, starting two minutes after it starts, so a backup never slows its start. Without `at`, a backup is due `every` after the last one. With `at`, it's due at that local time, every `every` days. When the clocks change, a time that doesn't exist that day, such as 02:30 when spring skips that hour, runs at the first minute that does. A time that happens twice runs once, the first time.

## Put them on another disk

A backup on the same disk as your room doesn't survive that disk failing, being stolen or being wiped. Point `folder` at another disk: an external drive, a second internal disk, or a network share you trust. `horkos backup auto` says `(another disk)` or `(the same disk as the state folder)` after the folder, and warns you when it's the same.

Horkos never creates a folder you named. If your USB disk is unplugged, its mount point may still exist, empty, on your system disk. Writing there would fill the wrong disk with backups you think are safe elsewhere. So name a folder inside the disk, such as `/media/dana/backup-disk/horkos`, not the mount point itself.

## What's kept and what's deleted

After each new backup is made and verified, Horkos deletes the automatic backups that no rule keeps. A backup is kept if it's among the newest `keep_last`, or younger than `keep_days`. The newest is always kept.

With `every: 1d`, `keep_last: 7` and `keep_days: 30`, you keep the last 30 days of daily backups. If the laptop stays shut for six weeks, the 7 newest are still there when you come back, however old they are, and the next backup deletes only the oldest of them.

Horkos only ever deletes:

- files named exactly as this project's automatic backups, `<project>-auto-<time>.horkos-backup` (or `.age` when encrypted);
- that are regular files, not links, directly in the folder;
- and, for unencrypted ones, whose manifest names this project; for encrypted ones, whose name is on this project's record of the encrypted backups it made, in `automatic-backups.json` in its state folder.

It never deletes your manual backups, the `pre-restore-` backups a restore makes, another project's backups, a backup still being written, or any other file. It never deletes anything after a failed or skipped run, and never to make room. Each deletion is logged as `backup.auto_pruned`, with the name, its age and the rule.

Two projects with the same name, say a laptop's Acme and a desktop's, can share one backup disk: their backups start with the same name, so Horkos never trusts a name alone. An encrypted backup's manifest can't be read without its key, so it's deleted only when it's on the record. A half-written `.partial` file in your folder is removed only when the record says this project was writing it. If you delete `automatic-backups.json`, the encrypted backups made before are no longer on the record and are kept until you delete them yourself.

## Encryption with no one there to type

An automatic backup never asks for anything. Choose one of:

- **Age keys** (`encrypt: keys`, the default when `backups.encrypt_to` is set). Best: making a backup needs nothing secret, and the private key can stay offline. See [Encrypting](backups.md#encrypting).
- **A passphrase** (`encrypt: passphrase`), read from the `backup-passphrase` secret. Set it once with `horkos secret set backup-passphrase`, or in the `HORKOS_SECRET_BACKUP_PASSPHRASE` variable for a service. When it's missing, the backup fails with a clear error and never prompts. The passphrase is never in a log, the status file or any output.
- **None** (`encrypt: none`), when the disk itself is encrypted and stays with you.

## Reading `horkos backup auto`

```console
$ horkos backup auto
Automatic backups: on, every day at 03:30, in /media/dana/backup-disk/horkos (another disk)
Not encrypted. Keeping the newest 7, and every one from the last 30 days.

Last backup:   9 hours ago, 2,040 events, 1.2 MiB, verified
Next backup:   tomorrow at 03:30
Kept:          30 automatic backups, 31.4 MiB in all
Scheduler:     running in the server
```

- **The first line** says whether they're on, how often, where, and whether that's another disk. When something's wrong, a line starting with `!` comes before it, with the latest error and its id.
- **The second** says how they're encrypted and kept.
- **Last backup** is the newest verified one: when, how many events, its size.
- **Next backup** is when the next is due, in local time.
- **Kept** counts this project's automatic backups in the folder.
- **Scheduler** says whether a server is making them: `running in the server`, a server that started before `horkos.yaml` changed and needs a restart, or no server, so none is made until one runs or your OS scheduler runs `horkos backup auto run --if-due`.

`horkos backup auto --json` gives the same facts for a script, and `horkos backup list` has a `kind` column: manual, automatic or pre-restore.

## Sleep, an unplugged disk, a full disk

- **The laptop sleeps.** The scheduler compares the wall clock with the due time each minute, so it notices on waking. A machine asleep for ten hours makes one backup when it wakes, not ten.
- **The disk is unplugged.** The folder isn't there, so the run fails with `backup.auto-folder-missing`, creates nothing, and tries again every 15 minutes. Plug it back in and the next check makes the backup.
- **The disk is nearly full.** Each run first checks there's room for twice the last backup's size, or the ledger's when there's none yet, plus 100 MiB. If there isn't, it fails with `backup.auto-low-disk` and deletes nothing to make room.
- **Nothing changed.** When no event was added since the last backup, no new one is made: an idle room doesn't fill the disk with copies.

A failure is retried after 15 minutes, then an hour, then at the next due time. A missing folder is looked for every 15 minutes.

## When it fails

Every failure is logged as `backup.auto_failed` with an error id, shown first by `horkos backup auto`, and makes `horkos backup auto run` exit 1. After three in a row, `backup.auto_failing` is logged once. When one succeeds again, `backup.auto_recovered` is logged.

```console
$ horkos logs --error e60f2435
```

shows the failure and its cause. The messages:

| Message | What to do |
| --- | --- |
| The backup folder … isn't there. Is the disk plugged in and mounted? Horkos will try again in 15 minutes. | Plug in and mount the disk, or correct `backups.automatic.folder`. |
| The disk holding … has … free, and an automatic backup needs …. | Free some space there. |
| Automatic backups are encrypted with a passphrase, and the secret backup-passphrase isn't set. | Run `horkos secret set backup-passphrase`. |
| Another backup of this project has held backup.lock for … s. | Wait for the other backup to finish; the next check tries again. |
| Anything else | Run `horkos logs --error <id>`: the error names its own fix. |

The [error catalogue](../reference/errors.md) explains each code, and [Log events](../reference/log-events.md) each event.

## Without the server

On a machine where the server isn't always running, let your operating system run `horkos backup auto run --if-due` every hour. It does nothing until a backup is due, and shares the same rules, lock and status as the server, so the two never run at once. Its exit code is 0 when it made one or had nothing to do, 1 when it failed, 3 when `horkos.yaml` has a problem, and 4 when another backup held the lock for two minutes. `--dry-run` says what it would do and writes nothing.

**Linux, with cron** (`crontab -e`). Cron mails a job's output to `MAILTO`, and with `--quiet` a run prints only a failure, so only failures reach you:

```text
MAILTO=dana@example.com
7 * * * * /home/dana/.local/bin/horkos backup auto run --if-due --quiet --config /home/dana/code/acme/horkos.yaml
```

**macOS, with launchd.** Save this as `~/Library/LaunchAgents/local.horkos.backup.acme.plist`, then run `launchctl load ~/Library/LaunchAgents/local.horkos.backup.acme.plist`. A run missed while the Mac slept happens when it wakes:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>local.horkos.backup.acme</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/dana/.local/bin/horkos</string>
    <string>backup</string><string>auto</string><string>run</string><string>--if-due</string>
    <string>--config</string><string>/Users/dana/code/acme/horkos.yaml</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict><key>Minute</key><integer>7</integer></dict>
  <key>StandardErrorPath</key><string>/Users/dana/Library/Logs/horkos-backup.log</string>
</dict>
</plist>
```

**Windows, with Task Scheduler.** In a terminal; Task Scheduler keeps each run's exit code as its Last Run Result:

```text
schtasks /create /sc hourly /st 00:07 /tn "Horkos backup acme" /tr "C:\Users\dana\.local\bin\horkos.exe backup auto run --if-due --config C:\Users\dana\code\acme\horkos.yaml"
```

Use the full path to `horkos` (`command -v horkos`, or `where.exe horkos` on Windows): these schedulers don't read your shell's `PATH`.

## A backup you haven't restored isn't a backup

Now and then, restore the newest automatic backup into a scratch state folder and check it, as [Testing a restore](backups.md#testing-a-restore) says:

```console
$ ls /media/dana/backup-disk/horkos
acme-auto-20261211T083000Z.horkos-backup  acme-auto-20261212T083000Z.horkos-backup  acme-auto-20261213T083000Z.horkos-backup
$ horkos ledger stats
$ export HORKOS_STATE_HOME="$(mktemp -d)"
$ horkos restore --other-project --yes /media/dana/backup-disk/horkos/acme-auto-20261213T083000Z.horkos-backup
$ horkos ledger stats
$ unset HORKOS_STATE_HOME
```

The second `horkos ledger stats` should show the events the backup holds, the same as your ledger had when it was made. Nothing in your real state folder is touched. Delete the scratch folder when you're done.

`HORKOS_TEST_AUTO_BACKUP_DELAY`, in seconds, shortens the server's two-minute wait before its first check. It's for tests and for trying the schedule by hand, never a setting.
