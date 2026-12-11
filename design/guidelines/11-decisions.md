# Decision log

Every choice made while building this system that the brief left open, with its reason. Labels: read (checked in a source), inferred (reasoned).

| # | Decision | Reason |
| --- | --- | --- |
| 1 | UI font: Atkinson Hyperlegible Next. Mono: Atkinson Hyperlegible Mono. No display face; the wordmark and display style use Next at 650 to 700. | Built for legibility at small sizes, slashed zero and distinct 1, l, I in both (read: rendered and checked), one family across UI and code, SIL OFL 1.1 (read: fontsource packages 5.3.1). Replaces the JetBrains Mono, Martian Mono and Mona Sans line in the spec's NOTICE item: Mona Sans is a GitHub brand face and JetBrains Mono carries JetBrains' name. |
| 2 | Fonts ship unmodified (fontsource's Latin and Latin Extended files), never re-subset by us. | The fonts reserve the names Atkinson and Hyperlegible; a modified file could not keep the name (inferred from the OFL's Reserved Font Name clause). |
| 3 | Icons: Lucide, ISC licence, 2 px stroke. | Wide coverage of the needed metaphors, neutral style, not tied to one company's product (read: lucide-static 1.90.0, ISC). |
| 4 | Palette: graphite neutrals with a slight cool cast, cyan accent, and tones on a flight-deck convention: magenta ready, green go, amber attention, red danger, blue info. | Matches the operations brief, avoids the warm, purple, blue-on-grey and pure black-and-white looks of the brands named in the brief, and gives Ready its own hue far from GO's green. |
| 5 | Cyan means selectable only (links, primary button, focus, selection), never a state. | One meaning per colour keeps scanning unambiguous. |
| 6 | Styles carry meaning: solid for committed facts, dashed outline for waiting on the operator, subtle for in flight, quiet for the record. | Ready for GO and GO given then differ in style, icon, word, tone and fill at once. |
| 7 | GO confirmation: type the 9 characters of the tip SHA; the confirm button reads `GO <sha>`; focus starts in the field; paste is allowed. | Evaluated against hold-to-confirm (time-based, hard for some motor abilities), a second click (becomes habit) and a password (no local auth). Typing the SHA makes the operator read the exact commit. Paste stays allowed so no one is locked out. |
| 8 | Hashes show 9 characters everywhere, full value in tooltip and copy. | The brief's rule; one width lines up columns and makes mismatches visible. |
| 9 | Loosening a guard rule and overrides: type the rule name and give a reason of 10 characters or more; both go to the ledger and a room notice. | A second deliberate pattern, distinct from GO, that leaves an audit trail. |
| 10 | Four themes: light, dark, high contrast light, high contrast dark. System mode follows `prefers-color-scheme` and `prefers-contrast: more`. | The brief asks for a high-contrast option; offering both polarities serves people who need contrast and a dark screen. |
| 11 | Contrast floors: text 4.5:1 (7:1 in high contrast), control borders and focus 3:1 (4.5:1), graphics 3:1. Primary text targets 12:1 and secondary 7:1 on surfaces. | AA everywhere and AAA in high contrast; the higher text targets ease long sessions. |
| 12 | Compact density by default: 13 px body, 28 px controls and rows. Comfortable: 14 px body, 32 px controls, 36 px rows. Nothing below 12 px except key chips. | Dense information for long sessions without dropping below a legible size. |
| 13 | Small radii (4, 6, 8 px); text pills never fully round. | Reads precise and technical, not consumer. |
| 14 | Agent avatars: ten shapes by config slot, colour `(3i mod 10) + 1`, FNV-1a fallback. Not identicon grids. | Ten agents stay distinct by shape alone; identicon grids are associated with GitHub. |
| 15 | Logo: a seal. A tile split by a band and bound by a scalloped seal; only the seal takes colour. Same 24 unit grid, 4.5 tile radius, 3 unit band and colour tokens as before the rename. | Horkos is the god of oaths: the seal reads as sworn and bound, like a verdict bound to its commit. Original, works at 16 px (the 16 px mark uses a plain round seal), and the seal gives tray states a natural place for status colour. |
| 16 | A rename changes the `brand-name` token and reruns the wordmark script. Code uses name-free identifiers (`window.Kit`, `k-` classes, no name in tokens). | The brief's rename rule. |
| 17 | App icons: graphite plate in both sources; a separate macOS source on the Apple grid. | Same face on every OS; macOS icons need their own margins to match the Dock. |
| 18 | Tray: macOS template images with the count in the menu bar title; colour sets for light and dark taskbars elsewhere. | Template images cannot carry colour (read: Tauri `setIconWithAsTemplate`). |
| 19 | Token exports split per theme and family so each file is under 500 lines. | They can live in the repo as ordinary files without an exemption. |
| 20 | Chart palette: five series plus Other, cyan, orange, teal, purple, olive; state tones excluded. | Passes the categorical CVD validator in both themes (read: run); state colours stay reserved. |
| 21 | CLI uses the ANSI 16 colours only, one symbol per tone with an ASCII fallback, and honours `NO_COLOR`. | Follows each user's terminal theme and stays readable on any console. |
| 22 | Docs site header is graphite in both schemes; links use the accent steps of each theme. | Matches the app chrome and keeps the accent for links (read: Material custom colour variables). |
| 23 | Unified diff only for 1.0. | Split view needs more width than the laptop layout gives the unit panel (inferred). |
| 24 | One notification per needs-you item, one action (Open); GO is never given from a notification. | Keeps GO inside the deliberate dialog. |
| 25 | Switches apply at once; checkboxes wait for Save and the YAML diff. | Predictable save behaviour for settings that write horkos.yaml. |
| 26 | Operator messages use a tinted band, not a coloured left border. | Distinct without the left-border card pattern the brief rules out as a trope. |
| 27 | Danger and attention fills stay close under protanopia (ΔE about 3). | Accepted because neither is ever the only cue: solid versus subtle style, icons and words differ (read: validator run). |
| 28 | Dark-theme tints (subtle grounds, diff rows) use low chroma. | Saturated dark tints glare in long sessions. |
| 29 | Sample data is fictional: Acme Platform, operator Dana Ortiz, agents coordinator, backend, frontend, release, docs, infra. | The spec's own example project; nothing from any real project. |
| 30 | The CLI home screen shows an ASCII seal banner beside the lowercase name, only on a bare `horkos` in a TTY; every `@` is the seal and the only coloured part (ANSI cyan). | Brand where a person first meets the CLI, without noise in scripts, pipes or other commands; plain ASCII renders in every terminal and font, and a reserved seal character lets the CLI keep the only-the-seal-takes-colour rule. |
