# Product team: ten agents on a web shop

Acme Commerce is a web shop with an API, a web front end, a PostgreSQL database and infrastructure as code. This example gives its operator, Dana, a team of ten agents: a coordinator, five builders, three reviewers and a docs writer. Each change is built by the agent whose area it is in and reviewed by every reviewer whose concern it touches.

## Who it's for

A team, or one person running a team of agents, shipping a product where a typical change crosses areas: a column in the database, an endpoint, a screen, a release. It fits when:

- changes regularly need different expertise, and you want each area built by an agent whose role is written for it;
- some changes must pass a security or accessibility review, not only a general one;
- you want schema changes, CI and releases handled with their own rules, such as expand and contract and plan before apply.

If most of your changes stay in one area, start from the [solo](../solo/README.md) example and add only the specialists you need.

## The team

| Agent | Role | Preset | Why |
| --- | --- | --- | --- |
| `coordinator` | [Coordinator](roles/coordinator.md) | deep | Splits goals that span five builders into units in dependency order, and routes each to the right reviewers. A wrong plan costs every agent's time. |
| `api` | [Backend builder](roles/backend-builder.md) | balanced | Builds the API and business logic. Every change is checked by deep reviewers. |
| `web` | [Frontend builder](roles/frontend-builder.md) | balanced | Builds the screens and components, accessible as it goes. |
| `data` | [Data builder](roles/data-builder.md) | balanced | Builds schema changes, migrations and backfills by expand and contract. The library suggests `deep` for this role; this team keeps it at `balanced` because three deep reviewers read every migration. |
| `platform` | [Platform engineer](roles/platform.md) | balanced | Keeps CI, infrastructure and releases pinned and reproducible, with a plan in every review. |
| `tests` | [Test engineer](roles/test-engineer.md) | balanced | Reproduces bugs before they are fixed and keeps the suite fast and trustworthy. |
| `reviewer` | [Reviewer](roles/reviewer.md) | deep | Reviews every code unit: correctness, tests, security, performance and readability. |
| `security` | [Security reviewer](roles/security-reviewer.md) | deep | Reviews units that touch sign-in, payments, permissions, input or dependencies, from OWASP Top 10:2025 and ASVS 5.0.0. |
| `a11y` | [Accessibility reviewer](roles/accessibility-reviewer.md) | deep | Reviews every change people see or operate against WCAG 2.2 AA, by keyboard and screen reader. |
| `docs` | [Docs writer](roles/docs-writer.md) | fast | Writes the API and user docs. Pages are short, task-based and checked by running every example. |

**Why these presets.** `models.roles` sets each preset by role file name. The reviewers run `deep` because they are the last check before your GO: a bug they miss lands, and their findings decide what the builders do next. The builders run `balanced`, the everyday preset, because everything they write is read by at least one deep reviewer. The docs writer runs `fast`: its pages are short and task-based, and its examples are run, not reasoned about. The coordinator runs `deep` because one plan steers ten agents.

## The repos

Acme Commerce lives in two repositories, so `repos` has two entries:

| Repo | Clone | GitHub | Who works there |
| --- | --- | --- | --- |
| `shop` | `~/src/acme-commerce` | `acme/commerce` | Everyone but Platform: the API, the web front end, the database's migrations, the tests and the docs. |
| `infra` | `~/src/acme-infra` | `acme/infra` | Platform: the infrastructure as code, CI and the release pipeline. |

`shop` is first, so it's the default: work that doesn't name its repo goes there. A unit for Platform names `infra`, such as with a `Repo: infra` line in its brief. Neither sets `push_branch`, so each lands on the branch its clone records as the remote's default, and both keep the default review, `by-hash`, because both ship. See [Repositories](../../docs/reference/repositories.md).

## How a unit flows

1. You give the coordinator a goal, such as "let customers save items to a wishlist".
2. The coordinator splits it into units in dependency order: `data` adds the wishlist table (the expand step); `api` adds the endpoints; `web` adds the button and the wishlist page; `docs` documents the API. Each brief names its reviewers: every code unit goes to `reviewer`, the endpoints also go to `security`, and the page also goes to `a11y`.
3. Each builder builds its unit with tests and hands it to review at a commit, with a report. `tests` writes a failing test first for any bug found on the way.
4. The reviewers read that exact commit. Findings go back to the builder, who fixes them at a new commit, and every reviewer reviews the new one.
5. When every required reviewer has passed a unit at its current commit, it is Ready for GO, and the coordinator tells you what it changes and who passed it.
6. You give the GO on that commit. The next unit that depended on it starts, and `platform` makes sure the release carries the migration before the code that uses it.

## Try it

From the repository's `examples/` folder:

```sh
horkos config validate --config product-team/horkos.yaml
horkos config models --config product-team/horkos.yaml
horkos roles check --config product-team/horkos.yaml
horkos roles show security --config product-team/horkos.yaml
```

`config models` shows each agent's model and effort and the line of `models.roles` that set it. `roles show security` prints the security reviewer's role with Acme Commerce, Dana and the nine other agents filled in.

**On the fake engine**, which runs no model and costs nothing:

```sh
HORKOS_ENGINE__KIND=fake horkos config models --config product-team/horkos.yaml
```

The same presets pick the fake engine's models, such as `fake-deep` for the reviewers. In PowerShell, set `$env:HORKOS_ENGINE__KIND = "fake"` first.

**On Claude Code**, the default engine, nothing changes: the presets pick Claude models, as `horkos config models` shows.

The commands above check and show the setup. The room that runs these agents comes in a later release: see the [roadmap](../../ROADMAP.md).

## Adapt it

- **Make it yours:** set `project.name`, `operator.name` and `operator.handle`, and point each repo's `path` at your clone and its `github` at your repository. One repository for everything? Remove `infra`, and Platform works in `shop`. `horkos repos check` confirms each clone has the remote and branch it expects.
- **Drop an agent** you don't need: remove it from `agents` and its line from `models.roles`, then delete its role file. The coordinator's role tells it to ask you when a unit needs a review no agent covers.
- **Rename an agent:** change its `name`, such as `API` to `Payments API`. Keep its `id`.
- **Add a second builder of a kind**, such as a second frontend builder for a mobile web app: add an agent with a new id and the same `role`. Both share the role's preset.
- **Change a preset:** move `data` to `deep` if your tables are large and your migrations risky:

  ```yaml
  models:
    roles:
      data-builder: { preset: deep }
  ```

  Or set `preset` on one agent to change it alone. `horkos config models` shows which setting won.
- **Edit a role** to fit your stack, such as naming your migration tool in the data builder's role, then run `horkos roles check`.
