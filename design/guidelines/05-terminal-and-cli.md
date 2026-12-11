# Terminal and CLI

`horkos` output uses the same state words as the UI, a symbol per tone, and the terminal's own 16 ANSI colours, so it follows the user's terminal theme. Colour is decoration: every line still reads correctly with no colour and no Unicode.

## Tones in the terminal

| Tone | Symbol | ASCII fallback | ANSI | Used for |
| --- | --- | --- | --- | --- |
| go | `✓` | `[ok]` | green | GO given (bold), pushed, done, pass, check passed |
| ready | `◎` | `[go?]` | magenta | Ready for GO, ready. Waiting on the operator |
| danger | `✗` | `[x]` | red | Stopped (bold), urgent, high, failed check, error |
| attention | `!` | `[!]` | yellow | Changes needed, blocked, expired, findings, warning |
| info | `~` | `[~]` | blue | In review, checking, running, working |
| neutral | `·` | `[-]` | default | Open, placed, on hold, waiting, low |
| quiet | `·` | `[-]` | dim | Closed, dropped |
| accent | none | none | cyan | Paths, commands to run, URLs, ids you can act on |

Bold marks the solid states (GO given, GO, stopped, urgent). Dim marks quiet states and secondary columns. Never use background colours, blinking or 256-colour codes: the ANSI 16 map to the `ansi-*` tokens in the app's terminal, where every colour clears 4.5:1.

## Layout

- One item per line: symbol, state label padded to the longest label, id, 9-character SHA, title. Columns align with spaces, not tabs.
- Headings are plain text with a blank line before them. No boxes, no tables drawn with box characters.
- End with a one-line summary and the next command when there is one: `2 units ready for GO. Run horkos go T-18 to confirm.`
- Errors go to stderr, start with `error:`, say what happened, then the fix on its own line prefixed `fix:`.

```text
$ horkos status
Push turn T-18 on main
◎ Ready for GO     u-141  7d0e44f19  Retry-After on 429
◎ Ready for GO     u-142  a3f9c21e0  Rate limits per API token

Units
~ In review        u-145  e72b0f9c1  Queue paging
! Changes needed   u-146  1c3d5e7f9  Guard policy guide
✗ Stopped          u-139  0d9e8f7a6  Drop legacy column

2 units ready for GO. Run horkos go T-18 to confirm.
```

```text
$ horkos doctor
✓ checkout   ~/src/acme, clean
✓ engine     claude-code, signed in
! tracker    token expires in 3 days
✗ port       8787 in use by pid 4411
error: 1 check failed.
fix: stop pid 4411 or set server.port in horkos.yaml.
```

## No-colour and plain fallbacks

- Colour is on only when stdout is a TTY. `NO_COLOR` (any value) turns it off; `--color=always|auto|never` overrides; `TERM=dumb` turns it off.
- Unicode symbols fall back to the ASCII column when the output encoding is not UTF-8 or `--ascii` is set (old Windows consoles).
- `--json` prints machine-readable output with the state ids from `export/states.json` (`ready-for-go`, `go-given`) and no symbols.
- The GO prompt in the CLI follows the GO dialog: it prints the tip SHA and asks the operator to type its 9 characters.

```text
$ horkos go T-18
Push turn T-18: 2 units on main
Tip a3f9c21e0b7d44e19c2f8a6b5d1e0f73c4a9b812
Every required reviewer passed at this SHA.
Type a3f9c21e0 to give GO, or press Enter to cancel: a3f9c21e0
✓ GO given on T-18 at a3f9c21e0 by Dana Ortiz.
```

## CLI banner

The banner is the seal mark drawn in plain ASCII beside the lowercase name. It is the only brand art the CLI prints.

| File | Size | Use |
| --- | --- | --- |
| `assets/CLI/banner.txt` | 6 lines, 50 columns | Terminals 80 columns or wider |
| `assets/CLI/banner-compact.txt` | 3 lines, 20 columns | Terminals narrower than 80 columns |

In the repo both live at `design/assets/cli/`, copied unchanged.

```text
.-----------.
|  .-----.  |   |                 |
'-( @@@@@ )-'   |.-.  .--.  .--   | .'  .--.  .---
.-( @@@@@ )-.   |  |  |  |  |     |<    |  |  '--.
|  '-----'  |   '  '  '--'  '     ' '.  '--'  ---'
'-----------'
```

```text
.---------.
|--(@@@)--|   horkos
'---------'
```

- **Characters.** Printable ASCII only (32 to 126): no tabs, no box drawing, no Unicode, no trailing spaces, LF line endings. Printed with a 3-space left margin, so the full banner needs 53 columns.
- **The seal is every `@`.** `@` appears nowhere else in either file. The CLI colours each `@` in ANSI 16 cyan, the accent, and prints everything else in the default foreground, so only the seal takes colour, as in the mark. Seal cells: `banner.txt` lines 3 to 4, columns 5 to 9; `banner-compact.txt` line 2, columns 5 to 7.
- **Size.** Full banner at 80 columns or more, compact below 80, no art below 24. Width comes from the terminal, then `COLUMNS`, then 80.
- **When.** Only a bare `horkos` with stdout a TTY shows it. Never in piped or redirected output, never with `--json`, never on any other command, `--help` included. Piped, a bare `horkos` prints the home screen without the art.
- **Turning it off.** `NO_COLOR` or `--color=never` keeps the art and drops the colour. `HORKOS_NO_BANNER` (any value) or `--quiet` drops the art; the rest of the home screen still prints.
- **No animation.** One write: no cursor movement, no clearing the screen, no typing effect, no spinner.

## Home screen

What a bare `horkos` prints, top to bottom, each block separated by one blank line and every line indented by the 3-space margin:

1. **Banner**, as above.
2. **Version and tagline.** `horkos <version>` on one line, then the tagline: `Every verdict is bound to the commit it was sworn on.`
3. **Context.** `Project` (name and path, when a `horkos.yaml` is found from the current folder up), `Room` (its address, when a room server answers) and `Needs you` (the count, when a room server answers). Each line appears only when its value is known; nothing prints `unknown`. The CLI waits at most a short timeout for the room (from config) before leaving those lines out. Labels are dim; a needs-you count above zero uses the ready tone (magenta), as in the app. With no line known, the block is left out.
4. **Command groups.** In this order: Get started, Every day, Checks, then groups added later in the order they are registered. A group shows only when it has commands. Headings are plain text; commands are indented 2 more spaces, in the accent, padded with spaces to the longest command on the screen plus 3; then a one-line description in sentence case with no full stop.
5. **Closing line.** `Run horkos <command> --help for details.`

Spaces only, never tabs or box characters, and every line fits in 80 columns with the margin. Below 80 columns the compact banner is used and the tagline and descriptions wrap at a word under the start of their own text.

```text
$ horkos

   .-----------.
   |  .-----.  |   |                 |
   '-( @@@@@ )-'   |.-.  .--.  .--   | .'  .--.  .---
   .-( @@@@@ )-.   |  |  |  |  |     |<    |  |  '--.
   |  '-----'  |   '  '  '--'  '     ' '.  '--'  ---'
   '-----------'

   horkos 0.1.0
   Every verdict is bound to the commit it was sworn on.

   Project     acme-platform  ~/src/acme
   Room        127.0.0.1:8787
   Needs you   3

   Get started
     horkos init               Create horkos.yaml in this repo
     horkos doctor             Check the checkout, engine, tracker and port
   Every day
     horkos serve              Start the room
     horkos status             Show push turns and units by state
     horkos go <turn>          Give the GO on a push turn's exact commit
   Checks
     horkos check lines        Find hand-written files over the line limit
     horkos config validate    Check horkos.yaml against the schema

   Run horkos <command> --help for details.
```

```text
$ horkos

   .---------.
   |--(@@@)--|   horkos
   '---------'

   horkos 0.1.0
   Every verdict is bound to the commit
   it was sworn on.
```

## Exit codes

`0` success · `1` a check or command failed · `2` usage error · `3` config invalid · `4` refused by a gate (no GO rights, tip moved, guard).
