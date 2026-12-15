---
name: add-a-cli-command
description: Add a horkos command that prints through the output kit, with JSON output, exit codes and safe printing of outside text. Use when people or scripts need a new horkos command or subcommand, or a command gains options, prompts or a home screen entry.
---

# Add a CLI command

Every `horkos` command prints through one output kit, so all of them look, read and exit
alike, and a script gets the same facts as JSON. A command reads the ledger itself, and changes
things only through the running server, which stays the one writer.

## Read first

- [Adding a command](../../../CONTRIBUTING.md#adding-a-command).
- [A CLI command, in How the code fits](../../../docs/contributing/how-it-fits.md#a-cli-command).
- Commands to copy: `server/src/horkos/threads/cli.py`, which registers them, with
  `server/src/horkos/threads/commands.py` for reads and `server/src/horkos/threads/changes.py`
  for changes.

## Steps

1. **A read** opens the ledger read-only and rebuilds the book with the same loader the server
   uses, so it works with the server stopped, as `server/src/horkos/threads/commands.py` does.
2. **A change** goes through `horkos.client` to the running server, with the access token, as
   `server/src/horkos/threads/changes.py` and `server/src/horkos/threads/remote.py` do; the route
   it calls is the add-an-api-route skill.
3. **Write the command** with Typer: its first parameter is the `Console` the kit passes, then
   ordinary options and arguments. Print only with the writers, and fail with `out.fail` and a
   fix.
4. **Exit** with an `ExitCode` from `server/src/horkos/output/exit_codes.py`, and give `--json`
   one document, through `out.finish` or `out.json`.
5. **Ask** only through `server/src/horkos/output/confirm.py`, `confirm_typed` or `ask_line`,
   which refuse without a terminal.
6. **Text from the ledger or outside** goes through the writers as it is. Text people typed is
   printed the way `server/src/horkos/threads/printing.py` prints messages, every refused
   character shown as its code point, such as `[U+001B]`.
7. **Register it** in the package's `cli.py` with `command(...)` from `horkos.output`, its group,
   its description and its `usage`, or a sub-app with `add_home_command`; then call that
   `register` from `server/src/horkos/cli.py`.
8. **The home screen**: a command with a group joins the lists in
   `server/tests/output/test_commands.py` and `server/tests/output/test_home.py`, and its
   snapshots in `server/tests/output/snapshots/home/` are rewritten by running
   `server/tests/output/test_home.py` with `HORKOS_UPDATE_SNAPSHOTS=1`. Read their diff.
9. **Test it** with `typer.testing.CliRunner`: its output, its `--json` document and its exit
   codes; reads with no server and changes against a live test server; and a hand-made event
   holding an ESC printed safely, as `server/tests/threads/test_cli_reads.py`,
   `server/tests/threads/test_cli_changes.py` and `server/tests/threads/test_cli_prompts.py` do.
10. **Docs**: the command in the feature's reference page, as "A short tour" in
    `docs/reference/threads.md` shows it; then `just code-map`.

## Done when

- `just server-test` passes, snapshots included.
- `horkos --help` and the bare `horkos` home screen show it where its group says.
- `horkos <command> --json` prints one document, and each exit code is tested.
