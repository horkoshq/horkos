---
name: add-an-error-code
description: Add a refusal people can see, with its code, its HTTP status, its catalogue entry and its row in the docs. Use when a request, a command or a start must be refused in a new way, or a refusal needs its own code and fix instead of a general one.
---

# Add an error code

Every error a person can see carries a code. The code's catalogue entry says what it means, its
causes and its fix, and the errors page is written from the catalogue, so the code, the message,
the status and the docs stay one thing.

## Read first

- [Writing logs](../../../CONTRIBUTING.md#writing-logs), on errors and their codes, and the
  docstring of `server/src/horkos/errors/catalogue.py`.
- A pair to copy: the builders in `server/src/horkos/files/errors.py` and their entries in
  `server/src/horkos/errors/file_codes.py`.

## Steps

1. **The builder**, in the package's `errors.py`, such as `server/src/horkos/files/errors.py`: a
   function that returns the refusal with what happened, the fix, the code and the HTTP status.
   Name things by id, such as `F-1042`, never by text a person typed, as `not_found` there
   shows only a short, printable reference.
2. **Its status**, from the standard, with the source and date in the module's docstring: the
   verify-tool-docs skill.
3. **The catalogue entry**, in the area's file in `server/src/horkos/errors/`, such as
   `server/src/horkos/errors/file_codes.py`: `entry(code, title, meaning, causes, fixes)`, in
   plain sentences. Update that module's docstring, which lists each code with its status.
4. **A new area** gets its own `_codes.py` file, gathered in
   `server/src/horkos/errors/catalogue.py`, a name in `AREAS` in
   `server/src/horkos/errors/docs.py`, and its file in the list in
   `server/tests/errors/test_catalogue.py`.
5. **A new exception class** that never reaches a person is listed in `INTERNAL` in
   `server/tests/errors/test_catalogue.py`, with where it's caught.
6. **Answer it** as a problem detail. A route's refusal goes through `answered` in
   `server/src/horkos/server/room_routes.py` to `problem()` in
   `server/src/horkos/server/problems.py`; a new refusal type gets its own `except` there, as
   #54 added `FileRefused`. A command shows it with `out.fail`.
7. **Raise it** in the same change: the catalogue test fails on a code nothing raises.
8. **Log it** where it's answered, if the spec asks: the add-a-log-event skill.
9. **Test it**: the status, the code and the fix, in the route's or command's tests, such as
   `server/tests/server/test_file_upload.py`.
10. **Regenerate** `docs/reference/errors.md` with
    `uv run --project server --locked python -m horkos.errors.docs`.
11. **Add its row** to the feature reference page's "Problems and fixes": the write-docs skill.

## Done when

- `just server-test` passes, `server/tests/errors/test_catalogue.py` included.
- `just check-generated` passes for `docs/reference/errors.md`.
- The reference page lists the code with its fix.

## Mistakes seen before

- Codes added before the code that raises them fail the catalogue test, so #53 couldn't be split
  into a codes-first pull request; it went in as one.
