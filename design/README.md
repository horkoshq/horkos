# design/

This folder is the exported Horkos design system: tokens for four themes, the state vocabulary,
fonts, logos, icons, and the guidelines that say how to use them. It is the single source for every
surface that shows the brand: the web app, the docs site, the desktop app and the `horkos` CLI.
Each of them reads from here; none keeps its own copy of a colour, a state or an icon.

The design system itself is maintained by the maintainer. Everything in this folder except this
README and `SHA256SUMS` is a byte-for-byte export of it.

## Folder map

| Path | What it holds |
| --- | --- |
| `guidelines/` | The written system: `overview.md`, then `01-state-vocabulary.md` to `11-decisions.md` |
| `components/` | One guideline per component, `<Name>.md`: purpose, anatomy, states, keyboard, content |
| `tokens/css/` | CSS custom properties. `index.css` imports the rest: fonts, primitives, four themes, scale, density, type |
| `tokens/dtcg/` | The same tokens in the W3C Design Tokens format, for tooling and tests |
| `tokens/states.json` | The state vocabulary: every state's group, label, tone, style and icon |
| `fonts/` | Atkinson Hyperlegible Next and Atkinson Hyperlegible Mono, as `.woff2` |
| `licenses/` | The font and icon licences |
| `assets/logos/` | The mark, the wordmark, the lockup and the favicon |
| `assets/app-icons/` | Desktop app icons, as SVG and PNG from 16 to 1024 px |
| `assets/tray/` | Tray icons for the idle, needs-you and warning states |
| `assets/social/` | The README header and the repository's social preview |
| `assets/cli/` | ASCII art for the `horkos` home screen: `banner.txt` and `banner-compact.txt` |
| `assets/icons/` | The Lucide icons the product uses |
| `SHA256SUMS` | The SHA-256 of every exported file |

`tokens/css/fonts.css` points at `../../fonts/`, so the CSS works from this folder as it is.

`assets/cli/` holds the CLI banner, as plain text: printable ASCII only (32 to 126), LF line
endings, no trailing spaces.

- `banner.txt`: the seal mark beside the lowercase name. 6 lines, 50 columns. For terminals 80
  columns or wider.
- `banner-compact.txt`: a 3-line mark with the name in plain text. 20 columns. For terminals
  narrower than 80 columns.

Every `@` is the seal and `@` appears nowhere else. The CLI colours each `@` in ANSI cyan (the
accent) and prints the rest in the default foreground, so only the seal takes colour, as in the
mark. Print with a 3-space left margin. When the banner shows and how to turn it off: see
`guidelines/05-terminal-and-cli.md`.

## Never edit an exported file by hand

`SHA256SUMS` lists every file in this folder except this README and itself, in the format
`sha256sum` writes. CI runs:

```bash
uv --directory server run --locked horkos check hashes design/SHA256SUMS --complete design
```

It fails if any listed file is missing or differs by a single byte, and if any file in this folder
is not listed. `just check` runs the same check.

To change anything here:

1. Make the change in the design system first.
2. Export the files again.
3. Replace the exported files and `SHA256SUMS` together, in one commit. From the repository root:

   ```bash
   find design -type f ! -path design/README.md ! -path design/SHA256SUMS -print0 \
     | LC_ALL=C sort -z | xargs -0 sha256sum > design/SHA256SUMS
   ```

The pre-commit fixers `end-of-file-fixer`, `trailing-whitespace` and `mixed-line-ending` skip this
folder, except this README: exported files must keep their exact bytes, and many do not end with a
newline.

## Licences

- **Atkinson Hyperlegible Next** and **Atkinson Hyperlegible Mono** are under the SIL Open Font
  License 1.1: see `licenses/atkinson-hyperlegible-next-OFL.txt` and
  `licenses/atkinson-hyperlegible-mono-OFL.txt`. The font files ship unmodified.
- **Lucide** icons are under the ISC licence: see `licenses/lucide-ISC.txt`.
- Everything else here is part of Horkos and is under the Apache License 2.0, like the rest of the
  repository. See the [NOTICE](../NOTICE) file.
