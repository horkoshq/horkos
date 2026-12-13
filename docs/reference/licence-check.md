---
title: Licence check
description: "What to do when the licence check fails: an alias, an exception with its reason, or another dependency."
---

# Licence check

`just security` and the **Security** workflow check the licence of every Python, web and desktop dependency against `.horkos/licenses.toml`, as [Contributing](../community/contributing.md) says.

When `horkos check licenses` fails, its output names the package, its version, the source it came from (`python`, `web` or `desktop`) and the licence string it found. Then:

- If the licence string means a licence that is already allowed, written another way (for example `Apache 2.0`, or a Python licence classifier), add it under `[aliases]` in `.horkos/licenses.toml`.
- If the package is acceptable for another reason, add an exception that names the package, the exact licence string the check reported, and the reason. Read the package's licence file before you write the reason:

  ```toml
  [[exceptions]]
  package = "nodeenv"
  license = "BSD"
  reason = "Its LICENSE file is the 3-clause BSD licence (BSD-3-Clause); its metadata says only BSD."
  ```

- Otherwise, replace the dependency. A new licence goes on the allow list only after it has been agreed in an issue, and it must go on both lists.
