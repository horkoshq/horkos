# Solo: one developer, three agents

Acme Notes is a small web app for writing and sharing notes, built by one developer, Dana. This example gives Dana three agents: one plans, one builds, one reviews. Dana gives the GO on every change.

## Who it's for

A developer working alone on one codebase who wants each change planned as a small unit, built with tests, and reviewed at its exact commit before it lands. Three agents are enough when:

- one person can say what to build next, and changes rarely need a specialist's review;
- the app is small enough that one builder can work anywhere in it;
- you would rather read one thorough review than coordinate several.

Add a specialist when a kind of change keeps needing more than the general review: a security reviewer once you handle payments or other people's data, or a data builder once migrations on large tables become routine. The [product team](../product-team/README.md) example shows each of them.

## The team

| Agent | Role | Preset | Why |
| --- | --- | --- | --- |
| `coordinator` | [Coordinator](roles/coordinator.md) | balanced | Splits your goals into small units and keeps them in order. Planning a small app needs care, not the deepest model; move it to `deep` if plans come back too coarse. |
| `builder` | [Builder](roles/builder.md) | balanced | Builds each unit anywhere in the codebase, with its tests. Its work is reviewed, so it runs at the everyday preset. |
| `reviewer` | [Reviewer](roles/reviewer.md) | deep | The last check before your GO, and the only one. It runs at the deepest preset because a missed bug lands. |

`models.default` sets `balanced` for everyone, and `models.roles` raises the reviewer to `deep`.

## The repo

Acme Notes is one repository, so `repos` has one entry, `notes`: the clone at `~/src/acme-notes`, on GitHub as `acme/notes`. Every agent works in it. It has no `push_branch`, so work lands on the branch your clone records as the remote's default, and its review is `by-hash`, the default, because the app ships to people.

## How a unit flows

1. You tell the coordinator what you want, such as "let people share a note by link, read-only".
2. The coordinator restates it, asks you about anything it can read two ways, and splits it into units: say, a share token on notes, then the read-only page, then revoking a link. Each unit gets a brief and goes to the builder's queue.
3. The builder builds the first unit with its tests, runs the project's checks, and hands it to the reviewer with a report of what changed and how it was tested.
4. The reviewer reads that exact commit and passes it, or returns findings with a severity, a file and a line. The builder fixes them at a new commit, and the reviewer reviews the new one: a pass never carries over.
5. When the reviewer passes the unit at its current commit, it is Ready for GO. The coordinator tells you what it changes and which commit was reviewed.
6. You give the GO on that commit. Nothing lands without it, and the coordinator moves to the next unit.

You stay in control at both ends: you set the goal, and nothing lands until you give the GO on the commit that was reviewed. The agents can ask you anything along the way; each role lists the cases where it must stop and ask.

## Try it

From the repository's `examples/` folder:

```sh
horkos config validate --config solo/horkos.yaml
horkos config models --config solo/horkos.yaml
horkos roles check --config solo/horkos.yaml
horkos roles show reviewer --config solo/horkos.yaml
```

`roles show reviewer` prints the reviewer's role as the reviewer gets it, with Acme Notes, Dana and its teammates filled in.

**On the fake engine**, which runs no model and costs nothing, set the engine for one command:

```sh
HORKOS_ENGINE__KIND=fake horkos config models --config solo/horkos.yaml
```

Each agent then runs on the fake engine's model for its preset, such as `fake-deep` for the reviewer. In PowerShell, set `$env:HORKOS_ENGINE__KIND = "fake"` first. To keep it, add `engine: { kind: fake }` to `horkos.yaml`.

**On Claude Code**, the default engine, nothing changes: `engine.kind` is `claude-code` when left out, and `horkos config models` shows the Claude model each preset picks.

The commands above check and show the setup. The room that runs these agents comes in a later release: see the [roadmap](../../ROADMAP.md).

## Adapt it

- **Make it yours:** set `project.name`, `operator.name` and `operator.handle`, and point the `notes` repo's `path` at your clone and its `github` at your repository. Every role picks up the new names through its variables. `horkos repos check` then tells you whether the clone has the remote and branch it expects.
- **Rename an agent:** change its `name`. Keep its `id`: another id means another agent.
- **Add an agent:** copy a role from the [role library](../../docs/reference/roles/index.md) into `roles/`, and add it under `agents`. For a security reviewer:

  ```yaml
  - id: security
    name: Security
    role: roles/security-reviewer.md
  ```

  Every other agent's team list then includes it, with the summary from its role file.
- **Change a preset:** set it for every agent that follows a role, under `models.roles`, or for one agent with its own `preset`. `horkos config models` shows which one wins.
- **Edit a role:** change the text to fit your project, then run `horkos roles check` to keep it valid.
