# Docs only: a handbook with four agents

Acme Handbook is a documentation project: the guides and reference pages for a product, kept in a repository of Markdown. This example gives its operator, Dana, four agents: an editor who also coordinates, two writers and a fact-checker. No code is built here. It shows that Horkos works for any change that should be reviewed before it lands, not only for code.

## Who it's for

A docs team, a technical writer, or a developer who owns a docs site, who wants each page written for one audience, edited for clarity, and checked claim by claim against the product before it is published. It fits when:

- the docs describe a product whose behaviour can be checked, in its code or by running it;
- a wrong command or default would cost readers more than a slow page;
- one person decides what is written and gives the GO.

## The team

| Agent | Role | Preset | Why |
| --- | --- | --- | --- |
| `editor` | [Docs editor and coordinator](roles/docs-editor.md) | deep | Plans the work into page-sized units, routes each to a writer, and edits every page for clarity and voice. It plans and reviews, so it runs deep. |
| `guides` | [Docs writer](roles/docs-writer.md) | fast | Writes the task-based guides. Every page it writes is edited and fact-checked, so it runs fast. |
| `reference` | [Docs writer](roles/docs-writer.md) | fast | Writes the reference pages from the code. Same role, same preset, its own area. |
| `facts` | [Fact-checker](roles/fact-checker.md) | deep | Checks every claim, command and option against the product's code at the documented version, and marks each one checked, wrong or unverifiable. It reads code closely, so it runs deep. |

`models.roles` sets the presets by role file name, so both writers share theirs.

**The editor's role differs from the library's.** In the [role library](../../docs/reference/roles/index.md), the docs editor only reviews, and a separate coordinator plans. A docs team this size needs no separate planner, so `roles/docs-editor.md` is written for this example: it plans and routes as well as edits. The comment at the top of its front matter says why it differs. The other role files are copies of the library's.

## The repo

The handbook is one repository, so `repos` has one entry, `handbook`: the clone at `~/src/acme-handbook`, on GitHub as `acme/handbook`. Its `review` stays `by-hash`, and the file says why: published docs ship to readers, so every page gets the full review, bound to each change's fingerprints. `plain` is for small repos with no fingerprint tooling, such as dotfiles or notes.

## How a unit flows

1. You tell the editor what the handbook needs, such as "document how to rotate an API key".
2. The editor writes a brief for one page: its audience, its task, and what is out of scope. It goes to `guides`, since it's a how-to guide.
3. `guides` reads the code at the documented version, runs every step, and hands the page to review with a report of what it ran.
4. The editor reads the page as its reader would and returns findings on clarity, structure and links. In parallel, `facts` checks every claim and command against the code, and marks each one.
5. `guides` fixes the findings at a new commit, and both reviewers read the new one: a pass never carries over.
6. When the editor and `facts` have both passed the same commit, the editor tells you it is Ready for GO. You give the GO, and the page is published.

## Try it

From the repository's `examples/` folder:

```sh
horkos config validate --config docs-only/horkos.yaml
horkos config models --config docs-only/horkos.yaml
horkos roles check --config docs-only/horkos.yaml
horkos roles show editor --config docs-only/horkos.yaml
```

**On the fake engine**, which runs no model and costs nothing:

```sh
HORKOS_ENGINE__KIND=fake horkos config models --config docs-only/horkos.yaml
```

In PowerShell, set `$env:HORKOS_ENGINE__KIND = "fake"` first. **On Claude Code**, the default engine, nothing changes: the presets pick Claude models.

The commands above check and show the setup. The room that runs these agents comes in a later release: see the [roadmap](../../ROADMAP.md).

## Adapt it

- **Make it yours:** set `project.name`, `operator.name` and `operator.handle`, and point the `handbook` repo's `path` at your clone of the docs and its `github` at your repository. Run `horkos repos check` to confirm it.
- **Rename an agent:** change its `name`, such as `Guides writer` to `Tutorials writer`. Keep its `id`.
- **Add a writer:** add an agent with a new id and `role: roles/docs-writer.md`. The editor's team list shows it at once.
- **Use the library's split instead:** copy the library's coordinator and docs editor into `roles/`, give `coordinator: true` to a new coordinator agent, and point `editor` at the library's `docs-editor.md`.
- **Change a preset:** move the writers to `balanced` if their pages are long explanations rather than steps:

  ```yaml
  models:
    roles:
      docs-writer: { preset: balanced }
  ```

- **Edit a role** to name your voice guide or docs tooling, then run `horkos roles check`.
