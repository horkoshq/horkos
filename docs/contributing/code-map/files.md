---
title: "Code map: files"
description: "horkos.files: Horkos keeps each file you attach once, named by the SHA-256 of its bytes, in your state folder: it checks the size, the format and the name as the bytes arrive, and either keeps the… Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# files

Horkos keeps each file you attach once, named by the SHA-256 of its bytes, in your state folder: it checks the size, the format and the name as the bytes arrive, and either keeps the…

**Depends on:** config, durable, logs, state, text_rules.

**Used by:** none.

**Tests:** [`server/tests/files/`](https://github.com/horkoshq/horkos/tree/main/server/tests/files/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`files/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/__init__.py) | horkos.files: Horkos keeps each file you attach once, named by the SHA-256 of its bytes, in your state folder: it checks the size, the format and the name as the bytes arrive, and either keeps the… | `FileRefused`, `FileStore`, `Format`, `Stored`, `Upload`, `check_name`, `clean_file_name`, `tell` | none |
| [`files/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/errors.py) | FileRefused: why a file wasn't kept, as what happened and the fix, with its code in the error catalogue (horkos.errors.file_codes) and the HTTP status the upload route answers with (P1.3-6c). | `FileRefused`, `kept`, `too_large`, `empty`, `format_refused`, `kind_left_out`, `name_mismatch`, `bad_name` and 1 more | none |
| [`files/formats.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/formats.py) | Telling a file's format from its bytes, never from its name or what the sender claims. | `Format`, `TextCheck`, `matches`, `tell` | config, text_rules |
| [`files/names.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/names.py) | The names people give their files, and the rule that an image's or a PDF's name says its format. | `clean_file_name`, `ending`, `check_name` | text_rules |
| [`files/store.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/store.py) | FileStore: the files folder of one state folder, where each file is kept once by its SHA-256. | `FileStore` | config, durable, logs, state |
| [`files/upload.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/upload.py) | Upload: one file being written into the store, checked as its bytes arrive. | `Stored`, `refused`, `Upload` | config, durable, logs |
