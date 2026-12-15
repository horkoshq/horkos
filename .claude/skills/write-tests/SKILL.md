---
name: write-tests
description: Write or change tests the way this repository does, one danger per test, with the fakes and fixtures it already has, passing on every platform. Use when you add or change a test, a fixture or a property test, or when coverage or a platform fails.
---

# Write tests

A test here names the one thing it stops going wrong, in its docstring, and fails if it does. A
spec lists the tests a unit needs, so you write those and no others, and each danger is tested
once.

## Read first

- Where a package's tests live: the Tests column of
  [the code map](../../../docs/contributing/code-map/index.md), one folder per package under
  `server/tests/`. Scripts' tests are in `scripts/tests/`, standard library `unittest` only.
- The test settings in `server/pyproject.toml` (warnings are errors, parallel workers, 90%
  branch coverage) and the shared setup in `server/tests/conftest.py`.
- The sections of CONTRIBUTING.md on what you're testing, such as
  [Writing a book on the ledger](../../../CONTRIBUTING.md#writing-a-book-on-the-ledger) or
  [Writing logs](../../../CONTRIBUTING.md#writing-logs).

## Steps

1. Take the test list from the spec. Give each test a name that says what passes or fails, and a
   docstring naming the danger, as `server/tests/server/test_file_upload.py` and
   `server/tests/server/test_security.py` do.
2. Use what's there before writing a fake: the `logs` fixture in `server/tests/conftest.py`, the
   fake clock in `server/tests/ledger/helpers.py`, the fake engine in
   `server/src/horkos/engines/fake/`, the server kits in `server/tests/server/kit.py` and
   `server/tests/server/file_kit.py`, and the `sample_repo` fixture.
3. For a book, model the tests on `server/tests/rooms/`: a table of every action from every
   state, one test per pair in the order of checks (`server/tests/rooms/test_decide_order.py`),
   and a state machine (`server/tests/rooms/properties/test_stateful.py`).
4. Property tests run the `ci` profile in `just check`. Before you finish one, run the `local`
   profile as `server/tests/conftest.py` shows, and report both counts.
5. Write paths with `pathlib`, and text with `newline="\n"`, as `server/tests/log_kit.py` does.
   Skip a file mode test on Windows, whose modes come from ACLs, as
   `server/tests/backups/test_disk.py` does.
6. Run `just server-test` (add `-n 0` for a debugger) or `just scripts-test`, then read the
   `term-missing` report: 90% branch coverage overall, and 100% on new modules where the spec
   asks.

## Done when

- `just test` passes, with the coverage the spec asks for.
- Each test in the spec's list exists once, with its docstring, and none outside it.

## Mistakes seen before

- Three tests depended on run order once tests ran in parallel: a pid in a parametrize id, a
  set's order in a parametrize, and a cached git lookup (#48).
- A helper stopped the server 0.2 s after a backup started, assuming the backup had got far
  enough; on a slow Windows runner it hadn't. It now waits for the step itself (#50).
- Tests that assumed POSIX failed on Windows: listing order, folder syncs, error text, path
  separators, and `\r\n` from `write_text` (#43).
- An SQLite connection left open warns on Python 3.13, and a warning fails the suite: the test
  kit now closes every ledger it opens (#38).
- A mode test that didn't check the folder above missed #51's bug; it now pins the umask to 022.
