---
title: Configuration
description: "horkos.yaml: what it holds, how Horkos finds it, how to override it, and how to check it."
---

# Configuration

A project's room is set up in one file, `horkos.yaml`, at the top of the project's folder. It names the project, you as the operator, the repositories the room works in, the agents in the room and what runs them. Each agent follows a role file: a Markdown file inside the same folder that tells the agent what it does.

The `horkos config` and `horkos repos` commands read `horkos.yaml`, and so does the room server when it starts.

## A minimal file

```yaml
# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json
version: 2
project:
  name: Acme
operator:
  name: Dana Ortiz
  handle: dana
repos:
  - id: acme
    path: ~/code/acme
agents:
  - id: reviewer
    role: roles/reviewer.md
```

These are the keys you must set. Every other key has a default. `version` is the version of the file's format: see [Versions and upgrades](#versions-and-upgrades). `repos` lists the clones of your code that the room works in, with an id for each: see [Repositories](../reference/repositories.md). With this file, `roles/reviewer.md` must exist beside `horkos.yaml`. The first line is a comment for your editor: see [Editor setup](#editor-setup). The [configuration reference](../reference/configuration.md) lists every key, its type, its default and its rules.

Horkos reads the file as YAML 1.2. `yes`, `no`, `on` and `off` are text, not true or false. Write `true` and `false`.

## How Horkos finds the file

The first of these wins:

1. The path you pass with `--config`.
2. The path in the `HORKOS_CONFIG` environment variable.
3. `horkos.yaml` in the current folder, then in each folder above it.

A relative path is read from the current folder. Role files are always read from the folder that holds `horkos.yaml`.

## Layers

Each value comes from one of four layers. Each layer overrides the one before it:

1. The default, from the models.
2. `horkos.yaml`.
3. An environment variable.
4. A command-line flag, for the commands that take one.

`horkos config explain` shows which layer set each value.

## Environment variables

Every key that holds one value has a variable that overrides it. The name is `HORKOS_`, the section, two underscores, then the key, in capitals: `HORKOS_SERVER__PORT` sets `server.port`.

```sh
HORKOS_SERVER__PORT=8800 horkos config explain server.port
```

The value reads like an unquoted YAML value: `8800` is a number and `true` is true. Put quotes inside the value to keep it text: `HORKOS_PROJECT__NAME="'3.10'"`.

Lists, such as `agents` and `repos`, can't be set from the environment, and neither can the keys inside them. A variable can only name an item by its place in the list, so adding or removing an agent would quietly change which agent it sets. Edit lists in `horkos.yaml`.

A variable that names no key is an error, not something to ignore, so a typo can't go unnoticed. Variables with no double underscore, such as `HORKOS_CONFIG`, are settings of the tool, not overrides. No API key or token goes in `horkos.yaml` or an override: Horkos refuses a value shaped like a documented token, and a key named like a secret, such as `api_key`, at its line. Store secrets with `horkos secret set`, or in `HORKOS_SECRET_<NAME>` variables on a server, as [Secrets](../reference/secrets.md) explains.

## Editor setup

Horkos publishes a JSON Schema for `horkos.yaml`. With it, your editor completes keys, shows each key's description, and marks mistakes as you type. The schema checks every rule the loader checks, except the few it can't express, such as whether a role file exists.

**VS Code.** Install the YAML extension by Red Hat. It reads the comment on the first line of the file:

```yaml
# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json
```

To use the schema without that comment, add this to your settings:

```json
{
  "yaml.schemas": {
    "https://horkoshq.github.io/horkos/schema/horkos.schema.json": "horkos.yaml"
  }
}
```

The same comment works in any editor that uses the YAML language server, such as Neovim, Helix or Zed.

**JetBrains IDEs.** Open **Settings**, then **Languages & Frameworks**, **Schemas and DTDs**, **JSON Schema Mappings**. Add a mapping, set its URL to `https://horkoshq.github.io/horkos/schema/horkos.schema.json`, and add the file pattern `horkos.yaml`.

The schema is to be listed on SchemaStore with the first release. Editors that read SchemaStore then find it for `horkos.yaml` with no comment and no setting. Until it's listed there, use the comment or the settings above.

`horkos config schema` prints the schema, and `--output` writes it to a file, for an editor that works offline.

## Check the file

`horkos config validate` loads `horkos.yaml` with the environment's overrides and reports every problem it finds, not only the first:

```text
$ horkos config validate
✓ horkos.yaml   1 agent, engine claude-code

horkos.yaml is valid.
```

```text
$ HORKOS_SERVER__PORT=80000 horkos config validate
✗ horkos.yaml:7:11      operator.handle
    Dana isn't a valid id. Use lowercase letters, digits and single hyphens,
    starting with a letter, such as dana or reviewer-2.
✗ horkos.yaml:13:11     agents[0].role
    roles\reviewer.md uses backslashes. Use forward slashes, such as
    roles/reviewer.md, so the config works on every system.
✗ HORKOS_SERVER__PORT   server.port
    Must be at most 65535, got 80000.
error: 3 problems in horkos.yaml.
fix: correct each problem, then run horkos config validate again.
```

Each problem gives its place and its key, then what's wrong and, when the message doesn't say, what to do. It exits with 0 when the file is valid and 3 when it isn't. Add `--json` for a machine-readable report.

`horkos config explain` tells you what a key means, its value, and where the value was set:

```text
$ HORKOS_SERVER__PORT=8800 horkos config explain server.port
Key           server.port
Meaning       The port the server listens on, from 1 to 65535, or 0 to pick a
              free one.
Type          whole number, 0 to 65535
Default       8787
Value         8800
Source        HORKOS_SERVER__PORT
Environment   HORKOS_SERVER__PORT
```

Without a key, it lists every key with its value and source. With `--defaults`, it explains keys from the schema alone, with no `horkos.yaml`.

## Change a setting from the command line

`horkos config set` changes one setting in `horkos.yaml`, and `horkos config unset` removes one, so its default applies. Both keep your comments, blank lines and layout. Each shows the change, checks the whole file as it would be, and asks `Apply this change to horkos.yaml? [y/N]` before writing; `--yes` answers for a script. Here the file ends with a `server` section:

```text
$ horkos config set server.port 8800 --yes
--- horkos.yaml (now)
+++ horkos.yaml (after)
@@ -13,4 +13,4 @@
     role: roles/reviewer.md
 server:
   # Another app uses 8787.
-  port: 8790  # Free on Dana's machine.
+  port: 8800  # Free on Dana's machine.

Set server.port to 8800 in horkos.yaml.
```

The value is read as YAML reads it: `8800` is a number, and `'"8800"'` is text. A missing section, such as `models.roles.reviewer` for `models.roles.reviewer.preset`, is added. Edit the file for a list or a whole section. `unset` takes the key's own comments with it, and a section it leaves empty:

```text
$ horkos config unset server.port --yes
--- horkos.yaml (now)
+++ horkos.yaml (after)
@@ -11,6 +11,3 @@
 agents:
   - id: reviewer
     role: roles/reviewer.md
-server:
-  # Another app uses 8787.
-  port: 8790  # Free on Dana's machine.

Unset server.port in horkos.yaml.
```

Nothing is written when the result fails its checks, which leave out the environment's overrides, or when `horkos.yaml` changed while you were asked. `--json` reports the change for a machine.

## Models and effort

Each agent runs on a model, at an effort level where the engine has them. Engines start using these settings in a later release; today, `horkos config` checks and shows them.

Each part, the model and the effort, is chosen in layers. A later layer beats the ones before, and a layer that leaves a part out passes it on:

1. `models.default`: the project's choice. Left out, it's the preset `balanced`.
2. `models.roles`: a choice for every agent that follows a role, by the role file's name without `.md`. The role in `roles/reviewer.md` is `reviewer`.
3. The agent's own `preset`, `model` and `effort`.

```yaml
models:
  default: { preset: balanced }
  presets:
    careful: { model: opus, effort: xhigh }
  roles:
    reviewer: { preset: careful }
agents:
  - id: api
    role: roles/api.md
    effort: high
```

A preset brings a model and an effort. The built-in ones are `fast`, `balanced` and `deep`; add your own under `models.presets`, and one with a built-in name replaces it. A model or effort written beside a preset beats the preset's. Here, `api` keeps the default's model and runs at `high`.

Some engines have no effort levels. For those, every `effort` is refused, and a preset needs only a model. The `fake` engine checks nothing, so switching to it never breaks a config.

The [configuration reference](../reference/configuration.md#models-and-effort-levels) lists the models and effort levels each engine accepts. For a model newer than this Horkos, add it with the effort levels it accepts:

```yaml
models:
  extra_models:
    - { name: claude-new-1, efforts: [low, medium, high] }
```

`horkos config models` shows each agent's model and effort, and where each came from:

```text
$ horkos config models
reviewer   sonnet  medium  model and effort from the default's preset balanced

Default: preset balanced. Engine: claude-code.
```

## Repositories

`repos` lists each clone of your code the room works in. Each has an `id` that prompts and units use, and a `path`; the first is the default repo. Add `github`, a `remote` other than `origin`, a `push_branch` other than the remote's default, or `review: plain` only when you need them:

```yaml
repos:
  - id: shop
    path: ~/src/acme-commerce
    github: acme/commerce
  - id: infra
    path: ~/src/acme-infra
    push_branch: develop
```

`horkos repos add <path>` adds a clone, reading what it can from it, and `horkos repos check` checks that each entry is the top of a real clone with the remote and branch it names, read-only and offline. [Repositories](../reference/repositories.md) explains each field and what goes wrong when it's wrong.

## Role files

Each agent's `role` names a role file: Markdown that tells the agent what its job is, with YAML front matter (`title`, `summary`, `suggested_preset` and `reviews`) and the sections Mission, You own, You never, How you work, Definition of done, Stop and ask the operator when, and Your team. Start from the [role library](../reference/roles/index.md) or an [example](examples/index.md).

The body can hold variables, such as `{{ project.name }}` and `{{ team }}`, filled from `horkos.yaml` for each agent, only outside code: a code block or span reaches the agent as written, and `\{{` writes a literal `{{`. `horkos roles check` checks every role file, exiting 3 on any problem, and `horkos roles show <agent>` prints an agent's role filled in. [Role files](../reference/role-files.md) lists every variable and rule.

## Running the server

`horkos serve` starts the room server with the `server` section and runs it until you stop it. It prints one line, such as `Horkos is listening on http://127.0.0.1:8787`, and logs to stderr: JSON lines, or text on a terminal. `--host`, `--port` and `--socket` set those `server` keys for one run, and `--port 0` picks a free port. Without `--ledger PATH`, the ledger is `ledger.db` in `paths.state`, or in the project's standard state folder when `paths.state` isn't set, made if it's missing: `horkos state path` prints which. `--log-level` and `--log-format json|text` set the logs.

The server listens on this machine only: to reach the room from elsewhere, follow [Behind a proxy](../guides/behind-a-proxy.md). Ctrl+C (or Ctrl+Break on Windows), `horkos stop` from any terminal, and closing its terminal all stop it the same way: it takes no new connections, closes WebSockets, waits up to `server.shutdown_timeout` seconds for requests in progress, closes the ledger, removes the socket, and logs why it stopped. `horkos stop` asks the server and waits up to `--wait` seconds, 30 by default; it never kills it. Closing the terminal sends SIGHUP on Linux and macOS, unless you started the server with `nohup`; on Windows, closing the console window leaves 5 seconds, so the server waits 3.5 seconds at most before it cuts off requests and closes the ledger. A second stop request stops it at once, with exit code 1. A problem that stops it from starting prints its fix and exits 3, or 1 for a ledger from a newer Horkos. One server runs per state folder: the server locks the folder before it opens the ledger, and the operating system releases the lock when the server stops, however it stops. A second `horkos serve` on the same folder is refused with exit code 4, naming the process that holds it, as [State folder](../reference/state-folder.md) explains.

## Logs

The `logging` section sets how much Horkos logs, and how long it keeps the files in the state folder's `logs` folder. Every key has a default, so write only what you change:

```yaml
logging:
  console_level: warning   # What horkos serve prints; the files keep info.
  levels:
    horkos.engines: debug  # One area at its own level, in the files.
```

Two variables set a level, and they differ. `HORKOS_LOGGING__LEVEL` overrides the key `logging.level`, like every other key: the files' level only, shown by `horkos config explain`. `HORKOS_LOG_LEVEL` is the quick switch for one run, like `--log-level`: it sets the files' and the console's level both, over the whole section. So the order is `--log-level`, `HORKOS_LOG_LEVEL`, the `logging` section with its own variables, then `info`. In a container that collects standard error, `file: false` turns the files off. [Logs](../guides/logs.md) shows how to read them.

## Versions and upgrades

`version` is the version of the file's format, not of Horkos. This Horkos reads version 2, which moved version 1's `paths.checkout` into `repos`. An optional key added with a default never needs a new version. When a release changes the format, it refuses an older file and checks nothing more until you run `horkos config migrate`. That command shows each step and the change, checks the result, then asks before writing it, and keeps the old file beside it as `horkos.yaml.v1.bak`. `--yes` skips the question, and `--check` exits with 1 when the file needs migrating, for CI. A file from a newer Horkos is refused too: update Horkos.

## Next

- [Configuration reference](../reference/configuration.md): every key of `horkos.yaml`.
- [How Horkos works](../concepts/how-horkos-works.md): the operator, agents, rooms and review by hash.
