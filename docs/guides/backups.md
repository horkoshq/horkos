---
title: Backups
description: "What a Horkos backup holds, how to make, encrypt, verify and test one, how a restore keeps your room safe, how to undo it, and how to move a project to a new machine."
---

# Backups

`horkos backup` puts a project's room in one file: its ledger, the files its rooms hold, its `project.json` and a snapshot of its config. Each backup is checked before it gets its final name. `horkos restore` puts one back, all or nothing. A backup you haven't restored isn't a backup, so this guide also shows how to test one.

## What a backup holds

| Included | Why |
| --- | --- |
| `state/ledger.db` | The [ledger](../reference/ledger.md): everything that happened in the room. A consistent copy made through SQLite's online backup, from a read-only connection, so a running server keeps writing while it's taken. |
| `state/project.json` | Which project the state folder belongs to. |
| `state/files/sha256/…` | Every file the backup's ledger records, once each by its SHA-256: the room's uploads and attachments. |
| `config/` | A snapshot of `horkos.yaml` and every role file it names, for reference. A restore never writes them back: they usually live in git. Leave it out with `--no-config`. |
| `logs/` | Only with `--with-logs`. Logs are large, and a support request asks for them separately. |

Each backup also holds `manifest.json`, first: the format, the Horkos version, the project, the ledger's schema version, event count and last event, every file's size and SHA-256, and `held_files`: how many files it holds, their bytes, and the SHA-256 of each recorded file it left out. Its own SHA-256 is the last file, `manifest.sha256`, so a damaged manifest is caught too.

Never included:

- **Secrets.** They're never in the state folder: they live in your OS keychain or environment, as [Secrets](../reference/secrets.md) says. Set them again after moving machines.
- `server.lock` and `server.json`: they describe a running process.
- The room's access token, which belongs to this machine.
- The ledger's `-wal` and `-shm` files: the copy is one whole file without them.
- Migration backups (`ledger.db.v1.bak`), the `backups/` folder itself and restore leftovers.
- Uploads in progress, in `files/incoming/`: an upload that hasn't finished isn't a file yet; it's recorded only once it has.
- Stored files no record names: the bytes of a refused or unfinished upload. The server removes them at its next start.

### Files

A backup holds exactly the [files](../reference/files.md) its own ledger records, each once by its SHA-256, so a restore puts back a ledger and every file it names, together. Which files is decided from the ledger copy inside the backup, not the live one, so a backup taken while people upload still matches its ledger. Two rooms holding the same bytes is one file in the backup. Each file is read from `files/sha256/` where it is: nothing there is copied, moved or changed, and an upload in progress keeps going.

A recorded file that's missing from `files/sha256/`, or there with other bytes, is left out, and the backup is still made: one lost file never leaves the room with no backup at all. The manifest names each one left out by its SHA-256, never by its name, and the backup warns:

```text
Warning: 1 file the ledger records was left out: it's missing from files/sha256/. Its record stays; a restore can take it from this folder if it comes back.
```

The log has `backup.files_skipped` with the counts. A backup made by this Horkos is format 2, and an older Horkos refuses it with "update Horkos". Backups made before backups held files, format 1, still verify and restore.

## Making a backup

```console
$ horkos backup
Backup       /home/dana/.local/state/horkos/projects/acme-4efcd6/backups/acme-20261213T180142Z.horkos-backup
Size         3.8 KiB
Events       40, to seq 40
Last event   2026-12-13 18:01:42 UTC
Files        12 files (48.2 MiB)
Encrypted    no

Verified. Run horkos backup verify /home/dana/.local/state/horkos/projects/acme-4efcd6/backups/acme-20261213T180142Z.horkos-backup to check it again.
```

It works while the server runs, and never holds up its writes. The file is written as `.<name>.partial`, synced, then checked with every check `horkos backup verify` runs. Only then is it renamed to its final name, so a file with a final name is always a whole, checked backup. If anything fails, the partial file is removed and nothing else has changed. A small `backup.lock` in the state folder lets one backup run at a time.

Backups go in the `backups` folder of the [state folder](../reference/state-folder.md), readable by you alone, unless `backups.destination` in the config or `--output` says otherwise. `--output` takes a folder, a file name or `-` for standard output. Each backup file is readable by you alone. On Windows, a file's permissions follow its folder's, so keep backups in your user profile or a folder only you can read.

**Keep copies somewhere else.** A backup on the same disk doesn't survive that disk. Copy backups to another disk, and now and then to another place, such as an external drive kept elsewhere.

## Automatic backups

`horkos backup auto enable` makes backups on a schedule, keeps the newest, deletes only its own old ones, and says plainly when one fails. Off until you turn it on. [Automatic backups](automatic-backups.md) covers turning them on, what's kept, running them without the server, and what to do when one fails.

## Encrypting

Backups can be encrypted in the open [age](https://age-encryption.org) format, so any age tool can decrypt them, even without Horkos. Encryption needs the `age` command, version 1.3 or later, on your `PATH`: [install it](https://github.com/FiloSottile/age#installation) from your package manager or a release. The whole archive is encrypted, and the file name ends in `.horkos-backup.age`.

**With a passphrase:** `horkos backup --encrypt` asks for it twice, hidden. Scripts can pass one line on standard input with `--passphrase-stdin`, or store it as the `backup-passphrase` secret: `horkos secret set backup-passphrase`. A passphrase is never an argument, never logged and never stored by Horkos.

**With age keys,** best for unattended backups: making one needs nothing secret, and the private key can stay offline. Make a key pair once:

```console
$ age-keygen -o backup-key.txt
Public key: age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p
```

Copy `backup-key.txt` somewhere safe and offline, such as a password manager or a USB drive in a drawer, and delete it from this machine. Then encrypt to the public key, with `--to` (repeat it for more keys) or in the config:

```yaml
backups:
  encrypt_to:
    - age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p
```

To read or restore such a backup, bring the private key back and name it with `--identity backup-key.txt`. `age-keygen -pq` makes a post-quantum key, which works the same way.

## Verifying

`horkos backup verify <file>` runs every check and names each one. A backup passes only if all pass:

```text
✓ archive            The file is a whole gzip tar archive, not truncated or something else.
✓ manifest           manifest.json comes first and reads as a backup's manifest.
✓ format             The backup's format is one this Horkos reads.
✓ member-names       Every member is a name a backup holds: no absolute path, no .., no stranger.
✓ member-types       Every member is a regular file: no link, device or folder, as tarfile's data filter also checks.
✓ size-caps          No member, header or total is larger than a backup writes: no zip bomb.
✓ members            Every file the manifest lists is there once, with its size and SHA-256, and no other.
✓ manifest-hash      manifest.sha256, the last member, matches manifest.json.
✓ ledger-integrity   SQLite's integrity_check finds the ledger sound.
✓ schema-version     The ledger's schema is one this Horkos reads or migrates.
✓ ledger-checks      The ledger passes horkos ledger check's full check.
✓ ledger-matches     The ledger's schema version, event count, first and last seq and last time are the manifest's.
✓ files-match        The archive holds exactly the files its ledger records, less those the manifest says were left out, each under its own SHA-256.
```

An encrypted backup is decrypted first, into a temporary file only you can read, deleted afterwards. That adds a `decrypt` check.

`horkos backup show <file>` says what a backup holds in plain words. `--config DIR` writes its config snapshot into an empty folder, to compare with `diff -r DIR .`. `horkos backup list [DIR]` lists backups, newest first, without decrypting any. `--verify` checks each one.

## Testing a restore

Restore into a scratch state folder now and then, so you know your backups work before you need them. `HORKOS_STATE_HOME` points Horkos at another state root, and nothing in your real one is touched:

```console
$ export HORKOS_STATE_HOME="$(mktemp -d)"
$ horkos restore --other-project --yes /path/to/acme-20261213T180142Z.horkos-backup
$ horkos ledger stats
$ horkos ledger check
$ unset HORKOS_STATE_HOME
```

On Windows PowerShell, set `$env:HORKOS_STATE_HOME = (New-Item -ItemType Directory (Join-Path $env:TEMP "horkos-test")).FullName` and `Remove-Item Env:HORKOS_STATE_HOME` afterwards. `--other-project` is needed because the scratch folder is a new project. Delete the scratch folder when you're done.

## Restoring

Stop the server first with `horkos stop`: a restore is refused while one runs. Then:

```console
$ horkos restore acme-20261213T180142Z.horkos-backup
Backup     acme-20261213T180142Z.horkos-backup, made 2026-12-13 18:01 UTC
           40 events, the last at 2026-12-13 18:01 UTC
Current    52 events, the last at 2026-12-13 18:20 UTC
           This backup is 19 minutes older than your ledger: 12 events made since it will be replaced.
Files      12 in the backup, 0 taken from this folder, 0 missing from both
Replaces   ledger.db, project.json and files/ in /home/dana/.local/state/horkos/projects/acme-4efcd6
First      a pre-restore backup, in /home/dana/.local/state/horkos/projects/acme-4efcd6/backups
Type Acme to replace this ledger with the backup, or press Enter to cancel:
```

When the backup is older than your ledger, you type the project's name; otherwise it's yes or no. `--yes` skips the question, and without a terminal a restore needs it.

Before anything changes, Horkos:

1. refuses a backup of another project (unless `--other-project`), or one made by a newer Horkos;
2. runs every verify check on the backup;
3. takes the state folder's lock, so no server can start during the restore;
4. makes a backup of the current state, `pre-restore-<time>.horkos-backup` in the backups folder, and verifies it. It's encrypted only when `backups.encrypt_to` is set: then undoing needs your private key, which is safer but less handy.

Then it extracts the backup into `.restore-<id>/staged/` in the state folder, checks the staged ledger again, and swaps `ledger.db`, `project.json` and the `files/` folder one at a time, moving each current one into `.restore-<id>/previous/`. A journal, `.restore-<id>/journal.json`, is written and synced before each step. A final check opens the restored ledger, then the folder is removed. If any step fails, every file moved is put back, the state is exactly as it was, and the error says what happened. The pre-restore backup is still there as a second safety net.

The files go into `staged/files/`. For each file the backup's ledger records that the backup doesn't hold, because it was left out or because the backup was made before backups held files, Horkos takes it from this state folder's `files/sha256/` when it's there with the right bytes: a file is named by its bytes, so the same hash is the same file. The preview counts them: "Files: 12 in the backup, 2 taken from this folder, 1 missing from both: its record stays, and downloading it will fail." A file in neither place doesn't stop the restore: its record comes back, downloading it answers `files.content-missing`, and the server logs `files.missing` when it starts.

The config is never restored: the output says whether the backup's config snapshot differs from your files. A ledger with an older schema is upgraded by the server's usual migration on its next start. Secrets aren't in backups: the output lists the project's secrets that aren't set here.

### Undoing

`horkos restore --undo` restores the newest pre-restore backup, through the same steps. It makes its own pre-restore backup first, so an undo can be undone too.

### A crash during a restore

If the machine loses power or Horkos is killed mid-restore, the journal says how far it got. The next command that takes the state folder's lock (`horkos serve`, `horkos ledger migrate` or `horkos restore`) puts every file back from `.restore-<id>/previous/` before doing anything else, and logs `restore.recovered`, which `horkos logs` shows. The state is then exactly what it was before the restore, never a mix of the two: run the restore again.

## Moving to a new machine

1. On the old machine: `horkos backup --output /media/usb/` (add `--encrypt` or `--to` for a drive that might be lost).
2. Copy the backup to the new machine, and clone the project's repository, which holds `horkos.yaml` and the roles.
3. In the project's folder on the new machine: `horkos restore --other-project /path/to/backup`. The new machine's project folder is a new project, so `--other-project` says that's intended.
4. Set the secrets again, with `horkos secret set`. `horkos secret list` shows which the project uses.
5. Start the server with `horkos serve`.
