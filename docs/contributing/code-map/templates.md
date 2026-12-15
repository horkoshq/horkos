---
title: "Code map: templates"
description: "horkos.templates: Role files: rendering an agent's role with its variables, and checking role files. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# templates

Role files: rendering an agent's role with its variables, and checking role files.

**Depends on:** config, output.

**Used by:** cli.

**Tests:** [`server/tests/templates/`](https://github.com/horkoshq/horkos/tree/main/server/tests/templates/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`templates/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/__init__.py) | Role files: rendering an agent's role with its variables, and checking role files. | `SECTIONS`, `VARIABLES`, `FrontMatter`, `RenderedRole`, `Split`, `Variable`, `check_roles`, `lint_role` and 2 more | config |
| [`templates/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/commands.py) | horkos roles check and horkos roles show: the role files, checked and rendered. | `check_command`, `show_command` | config, output |
| [`templates/files.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/files.py) | Reads a role file that horkos.yaml names, by the loader's safe path rules. | `RoleText`, `shown`, `read_role` | config |
| [`templates/front_matter.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/front_matter.py) | A role file's front matter: the YAML block between two `---` lines at the top of the file. | `FrontMatter`, `Split`, `split_role` | config |
| [`templates/lint.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/lint.py) | The role lint: what every role file must be, checked by horkos roles check and the tests. | `lint_role` | config |
| [`templates/lint_words.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/lint_words.py) | The role lint's rules on words: no filler, no placeholders, no tool calls, no em dashes. | `WordFinding`, `find_words` | none |
| [`templates/markdown_code.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/markdown_code.py) | Where code is in Markdown text, so that variables are looked for only outside it. | `code_segments` | none |
| [`templates/render.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/render.py) | Renders one agent's role: its role file's body with every variable filled in. | `RenderedRole`, `render_role` | config |
| [`templates/syntax.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/syntax.py) | Finds the variables in a role file's text: `{{ name }}`, outside code only. | `Placeholder`, `SyntaxProblem`, `Scanned`, `scan` | none |
| [`templates/variables.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/templates/variables.py) | The variables a role file can use, each with its docstring and the value it renders to. | `RoleContext`, `Variable`, `name_problems` | config |
