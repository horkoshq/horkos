# Examples

Three complete Horkos projects to copy. Each folder holds a `horkos.yaml`, the role files its agents follow, and a README that explains the team: who it's for, why each agent runs at its preset, how a unit of work moves through it, and how to change it.

| Example | Who it's for | Agents |
| --- | --- | --- |
| [Solo](solo/README.md) | One developer on one app, who wants a plan, a build and a review on every change. | 3: coordinator, builder, reviewer |
| [Product team](product-team/README.md) | A team shipping a product with an API, a web front end, a database and infrastructure. | 10: a coordinator, five builders, three reviewers, a docs writer |
| [Docs only](docs-only/README.md) | A documentation project, with no code to build. | 4: an editor who coordinates, two writers, a fact-checker |

## Pick one

- **Start with [Solo](solo/README.md)** if you are trying Horkos for the first time, or you work alone. Three agents cover planning, building and review, and you stay the one who gives the GO.
- **Use [Product team](product-team/README.md)** when changes regularly cross areas that need different expertise: a schema change, an API, a screen and its accessibility, the release. Drop the agents you don't need.
- **Use [Docs only](docs-only/README.md)** for a handbook, a docs site or any writing project where every claim must be checked. It shows that Horkos isn't only for code.

Every example is a starting point. Copy its folder into your project, point each entry under `repos` at your clone, and edit the role files to fit.

## Try one

Install the CLI as [Install the CLI](../docs/get-started/install.md) says, then, from this folder:

```sh
horkos config validate --config solo/horkos.yaml
horkos config models --config solo/horkos.yaml
horkos roles check --config solo/horkos.yaml
horkos roles show reviewer --config solo/horkos.yaml
```

`config validate` checks the file. `config models` shows the model and effort each agent runs at, and where each came from. `roles check` checks each role file: its front matter, its sections, its words and its variables. `roles show` prints an agent's role with its variables filled in: exactly what that agent gets.

Each path under `repos` points at a placeholder, such as `~/src/acme-notes`. The commands above don't need it to exist; `horkos repos check` says so, and what to do once you've cloned it. See [Repositories](../docs/reference/repositories.md).

## Where the role files come from

Each example's role files are copies of the [role library](../docs/reference/roles/index.md), the roles Horkos ships, made by `scripts/copy-roles.py` so they never drift from it. Docs only adds one role of its own, `docs-editor.md`, because its editor also coordinates; the comment at the top of its front matter says so. To change a library role, edit it in `templates/roles/` and run `just roles-copy`: see [Writing a role](../CONTRIBUTING.md#writing-a-role).
