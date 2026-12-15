---
title: "Code map: sample"
description: "horkos.sample: The sample repo: Acme Platform, a made-up project whose every commit hash is known in advance. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# sample

The sample repo: Acme Platform, a made-up project whose every commit hash is known in advance.

**Depends on:** git_tool, output, secrets.

**Used by:** cli.

**Tests:** [`server/tests/sample/`](https://github.com/horkoshq/horkos/tree/main/server/tests/sample/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`sample/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/__init__.py) | The sample repo: Acme Platform, a made-up project whose every commit hash is known in advance. | `Manifest`, `SampleError`, `SampleRepo`, `Situation`, `build_sample_repo` | none |
| [`sample/builder.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/builder.py) | SampleRepo: a readable, step-by-step API over git and the fake clock. | `SampleRepo` | git_tool, output |
| [`sample/clock.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/clock.py) | The fake clock: every date in the sample repo comes from here, never from the real time. | `git_date`, `Clock` | none |
| [`sample/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/commands.py) | horkos sample create and horkos sample manifest: build Acme Platform, the made-up project repo. | `manifest_text`, `situation_item`, `situations_table`, `create_command`, `manifest_command` | output |
| [`sample/content.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/content.py) | Acme Platform's files: the text templates in content/ and the binary files made in code. | `read_tree`, `templates`, `initial_files`, `logo_png`, `seed_data` | none |
| [`sample/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/errors.py) | SampleError: why the sample repo could not be built, what to do about it, and the exit code. | `SampleError` | output |
| [`sample/git.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/git.py) | The isolated git runner: every git command the sample repo runs goes through `Git.run`. | `Isolation`, `environment`, `Git` | git_tool, secrets |
| [`sample/history.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/history.py) | The story of Acme Platform: the sample repo's whole history, told in order. | `tell_story` | none |
| [`sample/manifest.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/manifest.py) | The Manifest: what a built sample repo holds, so tests name situations instead of SHAs. | `Situation`, `Manifest`, `read_manifest` | output |
| [`sample/people.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/people.py) | The made-up people of Acme Platform, and the identity each git step is written with. | `Person`, `identity` | none |
| [`sample/signing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/sample/signing.py) | SSH signing with the published test key, and the allowed signers file that trusts it. | `find_ssh_keygen`, `install_key`, `signing_config`, `allowed_signers` | none |
