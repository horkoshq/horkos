---
title: Role library
description: "The role files Horkos ships: what each role does, the preset it suggests, and whether it reviews."
---

<!-- Written by scripts/copy-roles.py from templates/roles/. Don't edit it: run the script. -->

# Role library

Each agent follows a role file: Markdown that tells it what its job is. Horkos ships these
roles, written as job descriptions for a capable new teammate. Copy the ones your team needs
into your project's `roles/` folder, name them from `agents` in `horkos.yaml`, and edit them to
fit. Their `{{ }}` variables are filled in for each agent: see
[Role files](../role-files.md). The
[examples](../../get-started/examples/index.md) show three teams built from them.

| Role | What it does for the team | Suggested preset | Reviews |
| --- | --- | --- | --- |
| [Coordinator](coordinator.md) | Turns the operator's goals into small units of work, in order, and routes each to its builder and reviewers. | deep | no |
| [Builder](builder.md) | Builds one unit at a time across the whole codebase, as a small diff with its tests, and reports exactly what changed. | balanced | no |
| [Backend builder](backend-builder.md) | Builds server-side units, such as APIs, logic and integrations, as small tested diffs that keep clients working. | balanced | no |
| [Frontend builder](frontend-builder.md) | Builds user interface units as small tested diffs that work by keyboard and screen reader and match the design. | balanced | no |
| [Data builder](data-builder.md) | Builds schema changes, migrations and data jobs that keep the running app working and every step reversible. | deep | no |
| [Platform engineer](platform.md) | Keeps CI, infrastructure and releases pinned and least-privilege, with a reviewed plan and a rollback for each change. | balanced | no |
| [Test engineer](test-engineer.md) | Reproduces bugs before they are fixed, tests at the lowest level that proves a behaviour, and keeps the suite trusted. | balanced | no |
| [Reviewer](reviewer.md) | Reviews each unit at its exact commit for correctness, tests, security and clarity, with evidence for every finding. | deep | yes |
| [Security reviewer](security-reviewer.md) | Reviews each unit's attack surface at its exact commit, from OWASP Top 10 and ASVS, rating findings by exploitability. | deep | yes |
| [Accessibility reviewer](accessibility-reviewer.md) | Reviews each unit people see or operate against WCAG 2.2 AA, by keyboard and screen reader as well as automated checks. | deep | yes |
| [Docs writer](docs-writer.md) | Writes task-based documentation, one audience per page, with examples that run and versions stated. | fast | no |
| [Docs editor](docs-editor.md) | Reviews each docs unit for clarity, structure, links and consistency with the project's voice, at its exact commit. | balanced | yes |
| [Fact-checker](fact-checker.md) | Checks every claim, command and option in a docs unit against the code at the documented version, and marks each one. | deep | yes |

**Suggested preset** is the preset the role is written to run at. `models.roles` in
`horkos.yaml` sets it: see [Models and effort](../../get-started/configuration.md#models-and-effort).
**Reviews** marks a role whose job is reviewing, which review policy reads in a later release.
