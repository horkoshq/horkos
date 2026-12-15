---
title: Logs
description: "Where Horkos writes its logs, how to read a record, the horkos logs commands that find what went wrong, and what to send with a bug report."
---

# Logs

When something goes wrong, the logs say what happened, where, why, what it touched, what Horkos did about it and what to do next. Every error Horkos shows you ends with its code and an id, such as `code: state.locked · id: 4f76fd84`, and the same id is in the logs: `horkos logs --error 4f76fd84` shows that error in full, with what led up to it.

## Where they are

Each project's logs are in the `logs` folder of its [state folder](../reference/state-folder.md), on this machine only. `horkos logs --path` prints the folder.

`horkos serve` writes a log for as long as it runs. So do the commands that change a project's state, such as `horkos ledger migrate`, `horkos config set` and `horkos secret set`, when the project has a state folder. Each process writes files of its own, named after the time it started them and its process id, such as `horkos-2026-12-13T09-30-00.000000Z-48213.jsonl`. A file is closed when it reaches `logging.max_file_mb`, and the next one starts. Only the server deletes old files: those older than `logging.keep_days`, then the oldest, until the folder is under `logging.max_total_mb`. The folder is readable by you alone.

`horkos serve` also prints its records on standard error, as text in a terminal and as JSON lines otherwise: `--log-format text` or `json` chooses.

## Reading a record

Each line of a file is one record, a JSON object. `horkos logs` prints them as text:

```text
2026-12-13 09:30:12.418 error   Another Horkos server is already using this state folder.  event=server.start_failed
  fix: stop that server (horkos stop, or Ctrl+C in its terminal), or point this one at another state folder with paths.state or --ledger.
  code: state.locked · id: 4f76fd84 · https://horkoshq.github.io/horkos/reference/errors/#state-locked
```

A record holds these, in this order:

| Key | What it says |
| --- | --- |
| `time` | When, in UTC, to the microsecond. `horkos logs` shows your local time, or UTC with `--utc`. |
| `level` | `debug`, `info`, `warning`, `error` or `critical`. [Log events](../reference/log-events.md#levels) says what each means. |
| `event` | What kind of thing happened, such as `server.started` or `request.failed`. Names are stable, and [Log events](../reference/log-events.md) lists every one. |
| `message` | One plain sentence, with the values that matter in it. |
| `context` | What the work was about: `request_id`, `room`, `thread`, `agent`, `unit`, `turn`, `session`, `command`. Only those that apply. |
| `fields` | The record's own values, such as `port` or `duration_ms`. |
| `process` | The process id, and the part of Horkos that wrote it. |
| `error` | On an error only: its `code`, its `id`, its `type`, the `cause_chain` from the outermost cause to the root, what it `affected`, the `action` Horkos took, the `fix`, the `docs` link and the `traceback`. |

When `horkos serve` starts, its first record is `server.starting`: the Horkos and Python versions, the system, the config and state folder it chose, the engine, the addresses and the log levels. Most questions about a setup are answered there.

## Five commands for debugging

```console
$ horkos logs --error 4f76fd84
```

One error in full: the record with its traceback, its cause chain, what it affected and what Horkos did; then the records from the two minutes before it about the same request, turn, agent or unit, or, when none is, the last records of the process that logged it.

```console
$ horkos logs --since 10m --level warning
```

Everything that went wrong lately. `--since` and `--until` take `10m`, `2h`, `1d` or a time. The summary under the records names the last error's id.

```console
$ horkos logs --event server.
```

One kind of event, or every event that starts with a prefix ending in a dot. Also `--agent`, `--unit`, `--room`, `--request` and `--grep <text>`, which you can combine.

```console
$ horkos logs --follow --level warning
```

Keep printing records as they're written, across new files, until you press Ctrl+C.

```console
$ horkos logs --event request.failed --json | jq -c '{time, code: .error.code, id: .error.id}'
```

The records as JSON lines, one per record, for `jq` or a script.

## Debugging one part

To see one part of Horkos at debug level without the rest, give it a level of its own under `logging.levels` in `horkos.yaml`:

```yaml
logging:
  levels:
    horkos.engines: debug
```

An area is a part of Horkos, such as `horkos.engines`, `horkos.ledger` or `horkos.server`, or a library such as `aiohttp`. Area levels apply to the files. For everything at once, run `horkos serve --log-level debug`, or set `HORKOS_LOG_LEVEL=debug`: either sets the files' and the console's level together, for that one run. The [logging section](../reference/configuration.md) lists every setting, and [Configuration](../get-started/configuration.md#logs) says which wins.

## Error codes

Every error has a code, such as `state.locked`: its area, a dot, then a short name. Codes never change meaning. [Errors](../reference/errors.md) lists each one: what it means, its usual causes and what to do. The link in an error record leads to its entry.

An error that Horkos didn't expect has the code `internal.unexpected`. It's a bug: please report it.

## Sending logs with a bug report

When you [report a bug](https://github.com/horkoshq/horkos/issues/new?template=bug_report.yml), give the error's code and id, and attach the log files from around the time it happened: each file's name starts with the time it was started, in UTC, and `horkos logs --path` shows the folder.

Horkos never writes a secret to its logs: no API key or token, no request body, header, query string or cookie. A value it has read from the secrets store, or one in a known token format, is written as `[secret]` wherever it appears. The logs do hold paths, such as your home folder and your project's folder, and names: yours in those paths, your project's and your agents'. Read the files before you attach them, and replace what you'd rather not share.
