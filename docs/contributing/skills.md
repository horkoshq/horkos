---
title: Agent skills
description: "The repository's agent skills: thirteen short, checked procedures for the jobs Horkos does again and again, so any coding agent, or any person, does each one the same way every time. What they are, where they live, how they stay true, and how to add one."
---

# Agent skills

A skill is a short, checked procedure for one job this repository does again and again,
pointing to the rules and files it relies on instead of repeating them. Each is a folder holding
a `SKILL.md`: front matter with a `name` and a `description`, then the steps in Markdown, in the
open [Agent Skills format](https://agentskills.io/specification) (checked 15 Dec 2026).

A coding agent sees only each skill's name and description until a task matches one; then it
reads that skill's body and follows its steps. The [code map](code-map/index.md) tells you where
things are; a skill tells you how a job is done here, in order, and people can read it too.

## The thirteen

The workflow, from a spec to a pull request:

| Skill | Use it when |
| --- | --- |
| `ship-a-unit` | Building a unit from its spec, start to pull request. |
| `review-a-change` | Before finishing any change, and when reviewing a pull request. |
| `verify-tool-docs` | Before configuring a tool, or relying on what a library, RFC or standard says. |
| `update-generated-files` | After changing anything a generated file is built from. |
| `write-tests` | Writing or changing tests. |
| `write-docs` | Writing or changing a page in `docs/` or a root Markdown file. |

The building blocks, each proved against a merged pull request that did that job:

| Skill | Use it when | Proved against |
| --- | --- | --- |
| `change-the-ledger` | Adding a ledger event type, changing a payload, or adding a stream. | #49 |
| `write-a-book` | Adding state rebuilt from the ledger, such as rooms, threads or files. | #48, #53 |
| `add-a-config-key` | Adding a key or a section to `horkos.yaml`. | #53 |
| `add-an-error-code` | Adding a refusal users can see. | #54 |
| `add-a-log-event` | Logging something new. | #54 |
| `add-an-api-route` | Adding an HTTP route to the room server. | #54 |
| `add-a-cli-command` | Adding a `horkos` command. | #49 |

## Where they live, and why

The skills are in `.claude/skills/<name>/SKILL.md`, committed.

- That folder is where the coding agent this project uses finds a repository's skills
  ([its skills docs](https://code.claude.com/docs/en/skills), checked 15 Dec 2026), and other
  agents read it too ([one agent's skills docs](https://opencode.ai/docs/skills/), checked
  15 Dec 2026). The folder's name is the only thing in a skill tied to one tool.
- It sits beside the shared `.claude/settings.json`
  ([AI-assisted contributions](../community/contributing.md#ai-assisted-contributions)).
  `.gitignore` tracks those two and keeps every other file in `.claude/` personal.
- They're plain folders, not a link from a neutral folder: git checks symlinks out as plain text
  files on Windows by default.
- `AGENTS.md` lists every skill, for an agent that doesn't read skills folders.
- The front matter holds only the two fields the format requires, and the body says "you",
  never a product name, so any agent and any person can use a skill.

## How they stay true

A skill that names a file that moved would mislead the next agent quietly, so `just check-skills`
checks every one, and `just check` runs it. It runs `scripts/skills_check.py`, which fails,
naming the file and line with an `error:` and a `fix:`, unless:

- `.claude/skills/` holds only folders, each with a `SKILL.md`;
- the front matter holds `name` and `description` only;
- the name is the folder's, 1 to 64 lowercase letters, digits and single hyphens, as the format
  says;
- the description is one line of 100 to 300 characters with no `<` or `>`: the format allows up
  to 1,024, and a short one in plain words is easier to pick by;
- the body is 40 to 90 lines with one `# ` heading;
- every relative link leads to a file, and an anchor into a Markdown file names a heading there;
- every code span that starts with a top-level folder or file, such as `server/` or
  `CONTRIBUTING.md`, names a path that exists; a pattern, holding `<`, `*` or `{`, is left alone;
- every `just` recipe it names is one `just --summary` lists;
- `AGENTS.md`'s Skills section lists exactly the skills there are.

## Adding or changing a skill

1. Copy the shape of a skill that's there: front matter, one heading, Read first, Steps, Done
   when, and Mistakes seen before only when history has some, each citing its pull request.
2. Keep it a pointer: link the section, ADR, code map page or file that holds a rule, and never
   restate the rule. Every step, path and command comes from the repository.
3. Write the description as the job, then "Use when ..." with its triggers, so an agent can tell
   it from every other skill's.
4. Prove an "add a ..." skill against a merged pull request that did that job: list the pull
   request's files, and mark the step that would have touched each. A file no step covers means
   the skill is missing a step.
5. Add its line to `AGENTS.md`'s Skills section, and its row to the tables above.
6. Run `just check-skills`.

A job that needs more than 90 lines is two skills, or a skill and a file in its folder that it
links, which the check reads too.
