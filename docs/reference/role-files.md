---
title: Role files
description: "The role file format: front matter, the sections every role has, the variables and the rule for code, and how roles check and roles show work."
---

# Role files

Each agent's `role` names a role file: Markdown, inside the folder that holds `horkos.yaml`, that tells the agent what its job is. Start from the [role library](roles/index.md), or from one of the [examples](../get-started/examples/index.md).

A role file opens with front matter, YAML between two `---` lines, which describes the role to you and to Horkos. The agent never sees it.

```markdown
---
title: Reviewer
summary: Reviews each unit at its exact commit for correctness, tests, security and clarity, with evidence for every finding.
suggested_preset: deep
reviews: true
---
```

- `title`: the job title.
- `summary`: one sentence of at most 120 characters, saying what the agent does for the team. Every other agent sees it in its team list.
- `suggested_preset`: `fast`, `balanced` or `deep`, the preset the role is written for. Set it with `models.roles`.
- `reviews`: `true` for a role whose job is reviewing. Review policy reads it in a later release.

The body speaks to the agent, as you, in these sections and in this order: **Mission**, **You own**, **You never**, **How you work**, **Definition of done**, **Stop and ask the operator when** and **Your team**. A specialist role adds one section of its own, such as **Review checklist** or **Migration rules**. Each role runs 60 to 180 lines.

## Variables

The body can hold variables, written `{{ name }}`, with or without the spaces. Each is filled from `horkos.yaml` for the agent that follows the role, so one role file serves every agent that uses it:

| Variable | Filled with |
| --- | --- |
| `{{ project.name }}` | `project.name` |
| `{{ operator.name }}`, `{{ operator.handle }}` | `operator.name` and `operator.handle` |
| `{{ agent.id }}`, `{{ agent.name }}` | This agent's `id` and `name` |
| `{{ agent.model }}`, `{{ agent.effort }}` | The model and effort this agent runs at, as `horkos config models` shows them |
| `{{ coordinator }}` | The coordinator's name and id, or the operator's when no agent coordinates |
| `{{ team }}` | A list of every other agent, as "name (id): summary", with each summary from its role file |

Variables are filled only outside code. A fenced code block and an inline code span reach the agent exactly as written, so a workflow line such as `${{ github.sha }}` is never touched. Outside code, write `\{{` for a literal `{{`. A name that isn't a variable, or a `{{` with no `}}` on its line, is an error.

## Check and show roles

`horkos roles check` checks every role file `horkos.yaml` names: the front matter, the sections, the length, the variables, and the words. A role holds no placeholder text such as TODO, no tool names or call syntax, since the room's rules teach the tools, and no em dashes. Each problem prints with its place, and the command exits 3 when there are any:

```text
$ horkos roles check
✗ roles/reviewer.md:3:10    summary
    The summary is 147 characters, over 120.
    fix: Say what this agent does for the team, shorter.
✗ roles/reviewer.md:10:28
    project.title isn't a variable.
    fix: Did you mean project.name?
✗ roles/reviewer.md:25:1
    The role has no You never section.
    fix: Add ## You never, in this order: Mission, You own, You never, How you
         work, Definition of done, Stop and ask the operator when, Your team.
error: 3 problems in roles/reviewer.md.
fix: correct each problem, then run horkos roles check again.
```

`horkos roles show <agent>` prints the agent's role with every variable filled in: exactly what the agent gets from its role file. Both commands take `--config` and `--json`.
