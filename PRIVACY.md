# Privacy

Horkos runs on your own machine and sends nothing to the project: no telemetry, no account and no project server. Your config, ledger, transcripts and logs are stored in a folder on your machine. Data leaves your machine only for services you configure yourself, such as your agent engine, and each of those services handles it under its own privacy policy and terms.

Horkos is in early development, and most of it is not built yet. Each point below is a commitment the project makes about how the software handles data, and Horkos is being built to keep it. The few safeguards that are planned for later are marked as planned.

This statement describes how the software handles data; it is not a contract, and the warranty disclaimer in the [Apache License 2.0](LICENSE) still applies.

## What Horkos never does

- It sends no telemetry. There are no analytics, no usage tracking, no crash reporting, no update checks and no other calls home.
- It has no Horkos account to sign up for, and the project runs no server that receives your data.
- If a feature that sends data to the project is ever added, it will be opt-in and off by default, and it will be documented in this file before it ships.

## What stays on your machine

Horkos keeps these in its state folder, inside your own user account:

- the config file, `horkos.yaml`, and the role files
- the event ledger
- room transcripts and uploads
- local agent memory
- logs

The documentation will give the location of the state folder on each operating system.

Backups made with `horkos backup` stay where you put them: Horkos never uploads them. They hold no secrets, and you can encrypt them with a passphrase or an age key.

Treat this folder as sensitive. Transcripts and logs can hold your code, command output and anything else an agent has read.

## What leaves your machine, and only when you configure it

Horkos sends data only to the services you set up, and sends each one only what it needs to do its job. Once data reaches a service, that provider's privacy policy and terms apply to it, not this statement.

### The agent engine

The engine is what runs the agents, and you choose it in your config.

- **Claude Code**, signed in with a Claude subscription or using an API key: the prompts, the code and command output that agents read, and tool results are sent to Anthropic.
- **Claude Managed Agents:** sessions and memory stores are hosted by Anthropic, not on your machine.

An agent sends the engine what it reads. If a file or a command's output is within an agent's reach, assume it can reach Anthropic. Keep anything you do not want sent out of the agent's reach.

See [Anthropic's privacy policy](https://www.anthropic.com/legal/privacy) for how Anthropic handles this data.

### Integrations you turn on

Each integration is off until you turn it on.

- **Issue trackers:** Linear, GitHub Issues or Jira.
- **Docs:** Notion.
- **GitHub,** to read branches, checks and pull requests.

### Code search

If you choose a semantic code search backend, your code is sent to the embedding provider and the vector store you pick. You can pick ones that run locally. If both do, your code stays on your machine.

### Other services' policies

Check the privacy policy and terms of each service you connect. This statement does not link to them, because the project cannot keep other companies' links current.

### What this statement does not cover

Agents run commands on your machine with your user account's access. A command an agent runs, such as installing a package, can reach the network on its own. That traffic comes from the command, not from Horkos, and this statement does not cover it. As [SECURITY.md](SECURITY.md) notes, the agent command guard is not a sandbox.

## Secrets

Horkos keeps API keys and tokens out of `horkos.yaml` and out of the event ledger.

Your secrets stay in your operating system's keychain or in your environment, and are never sent anywhere except to the service they belong to. See [Secrets](docs/reference/secrets.md).

The room server's access token stays in an owner-only file in the state folder, and a browser's session in that browser's storage for the room's address only. Horkos sets no cookies, and neither value goes in a log, a backup or any request to another site. See [Signing in](docs/guides/signing-in.md).

These safeguards are planned and not built yet:

- redaction of secrets before anything is written to the state folder
- retention settings for stored data
- export and delete of a room

Until redaction exists, a secret that shows up in an agent's output or in a command's output can end up in a transcript. The [roadmap](ROADMAP.md) sets out the phases in which Horkos is being built.

## Logs

Horkos's logs stay in the state folder on your machine, readable by you alone, and are never sent anywhere. They never hold a secret: no API key or token, no request body, header, query string or cookie, and any value read from the secrets store, or in a known token format, is written as `[secret]`. They do hold paths, such as your home folder, and your project's and agents' names, so read them before you attach them to a bug report. The server deletes old files itself, as [Logs](docs/guides/logs.md) explains.

## The docs site

The docs site, [horkoshq.github.io/horkos](https://horkoshq.github.io/horkos/), is a static site on GitHub Pages, with no analytics or cookies from Horkos and nothing loaded from other sites: even the script that draws its diagrams is served from the site itself, and the site's build fails on any request to another site; GitHub may log your visits, as [GitHub's privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement) says.

## How this statement changes

- Every change to this file goes through a pull request, like any other change, and is noted in the changelog.
- A change that adds an outbound network call must update this file in the same pull request. The pull request template asks about this.
- The [history of this file](https://github.com/horkoshq/horkos/commits/main/PRIVACY.md) shows every earlier version.

## Questions

- **Questions about this statement:** ask in [GitHub Discussions](https://github.com/horkoshq/horkos/discussions).
- **Anything that looks like a data leak or a vulnerability:** do not post it in public. Report it privately as [SECURITY.md](SECURITY.md) describes.
