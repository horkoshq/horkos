Horkos is a local control room where one human operator runs a team of AI coding agents. Agents plan and review; the operator gives GO on an exact commit; nothing lands without a review by hash. This system is the one reference for every surface: the web app on 127.0.0.1, the Tauri desktop app, the docs site, the README and social preview, and `horkos` CLI output.

## Principles

1. **State is never ambiguous.** Every state has one name, one icon, one tone and one style, everywhere. Ready for GO and GO given can never be mistaken for each other.
2. **Calm by default, loud only when it matters.** Neutral graphite surfaces; colour is reserved for state and for the one selectable accent. Solid fills are rare and mean a committed fact.
3. **Dense and legible.** Compact density by default for long sessions; every size has a comfortable alternative. Digits and hashes are read constantly, so the fonts have slashed zeros and distinct 1, l and I.
4. **Deliberate where it is dangerous.** GO, overrides, credentials and loosened guard rules each have a pattern that cannot be completed by accident.
5. **Nothing moves that you are reading.** State changes animate briefly; logs, data and text never do.
6. **Original and quiet.** No gradients, glows, mascots or illustration. The look borrows the discipline of an operations console, not anyone's brand.

## Using this system

- Load `tokens.css` (or the split files in `export/css/`), set `data-theme` and `data-density` on `<html>`, and build with semantic tokens only. Primitive ramps (`cyan-600`, `neutral-950`) exist so semantic tokens can alias them; components never reference a primitive.
- Themes: `light`, `dark`, `hc-light`, `hc-dark`. Follow the OS by default (`prefers-color-scheme`, and `prefers-contrast: more` selects the high-contrast pair); the operator can pin one in Settings, Appearance.
- Density: `compact` (default) or `comfortable` on `data-density`. Components read the `-current` variables defined in `export/css/density.css`.
- States come from `export/states.json`. Never write a state label, icon or colour by hand.
- The reference React components live in `components/bundle.js` as `window.Kit`. The web app rebuilds them as TSX with one CSS module per component (P4.1 onward); the previews here are the visual contract.

## Name and logo

- The product name lives in one token, `brand-name`. A rename changes that token and regenerates the wordmark with `assets/Logos/make-wordmark.py`; nothing else carries the name. Code, tokens and CSS classes are name-free (`--accent-fg`, `k-pill`, `window.Kit`).
- The mark is a seal: a tile split by a band and bound by a scalloped seal, sworn and bound. Use `mark.svg` on light grounds and `mark-on-dark.svg` on dark grounds; `mark-16.svg` is pixel-fit for 16 px. Minimum size 16 px. Clear space around the mark is a quarter of its width.
- The seal is the only part that takes colour: `cyan-600` on light, `cyan-400` on dark. In single-ink uses (`mark-mono.svg`, tray templates) the seal takes the ink and the ring around it keeps it apart.
- Don't rotate, outline, add effects to, or recolour the tile. Don't place the mark on busy imagery.
- The wordmark is the name set in Atkinson Hyperlegible Next at weight 650, tracking -0.012 em, outlined. The lockup spaces mark and wordmark at 0.35 times the mark height.

## Colour

- **Surfaces.** `bg-canvas` behind panels, `bg-surface` for panels and the log, `bg-raised` for cards, menus and dialogs (with an elevation shadow), `bg-sunken` for code, logs, the terminal and the YAML preview. Interaction grounds: `bg-hover`, `bg-active`, `bg-selected`.
- **Text.** `text-primary` for content, `text-secondary` for metadata, `text-tertiary` for placeholders and axis labels, `text-disabled` for disabled controls only. All but disabled clear 4.5:1 on every surface, the operator band, diff rows and selection.
- **Accent.** Cyan means selectable: links (`link`), the primary button (`accent-fill`), focus (`focus-ring`), selection, the current tab. It never means a state.
- **Tones.** Seven tones carry state, each with `-fg`, `-bg-subtle`, `-border`, `-fill` and `on-`: neutral, info (blue, work in flight), attention (amber, changes, blocked, expired), danger (red, stopped, urgent), go (green, GO given, pushed, done, pass), ready (magenta, waiting on the operator's GO), and the accent.
- **Charts** use `chart-1` to `chart-5` and `chart-other`, never a state tone. **Avatars** use `avatar-1` to `avatar-10`. **Code** uses `syntax-*`; the terminal uses `ansi-*`.
- High-contrast themes lift every text pair to 7:1, every control border to 4.5:1, and replace shadows with solid outlines.

## Type

- **Atkinson Hyperlegible Next** (variable, 200 to 800) for the interface; **Atkinson Hyperlegible Mono** for code, hashes, logs and the terminal. Both SIL Open Font License 1.1, bundled from `fonts/`. Both have a slashed zero and distinct 1, l and I.
- Compact scale: `display` 28/34, `title-lg` 20/28, `title` 16/22, `heading` 14/20, `body` 13/20, `body-strong` 13/20, `label` 12/16, `caption` 12/16; mono `code` 12/18, `hash` 12/16, `log` 12/18, `kbd` 11/16. Comfortable: body 14/22, label 13/18, code 13/20.
- Nothing smaller than 12 px except `kbd` chips. Numbers use tabular digits (`font-variant-numeric: tabular-nums`) everywhere.
- Weights: 400 body, 600 labels, 650 headings and names, 700 display only.

## Space, shape and depth

- 4 px grid; tokens are named by pixels: `space-2` to `space-64`. Panel padding is `space-12` compact and `space-16` comfortable.
- Control heights: 24, 28, 32 px compact (`control-sm`, `control-md`, `control-lg`); 28, 32, 40 px comfortable. Rows 28 px compact, 36 px comfortable.
- Radii are small and precise: `radius-4` for controls and pills, `radius-6` for cards and panels, `radius-8` for dialogs, `radius-round` only for toggles and dots. Text pills are never fully round.
- Borders: 1 px everywhere; 2 px for selection and lifted cards. Depth: `elevation-1` cards, `elevation-2` menus and toasts, `elevation-3` dialogs and the palette.

## Iconography

- One set: **Lucide** (ISC licence), stroke icons, 2 px stroke, at 14, 16 and 20 px. The icons the app uses are in `assets/Icons/` and inlined in the bundle.
- Icons always sit beside a word, except in icon buttons, which have a label and a tooltip.
- State icons are fixed by the vocabulary: `circle-dot` ready, `circle-check` GO and done, `octagon-x` stopped, `eye` in review, `pencil-line` changes, `circle-pause` hold, `archive` closed, `circle-slash` dropped.
- No emoji, no illustrations, no photos of people.

## Content in one paragraph

Plain, direct, short sentences. Name states exactly as the vocabulary does. Say what happened and what to do next. Verbs on buttons, nouns on views. Sentence case except GO, SHA and product names. No hype, no exclamation marks, no em dashes. The full guide is the Voice and content section.

## Sections

State vocabulary · Accessibility and contrast · Layout and motion · Voice and content · Terminal and CLI · Desktop and notifications · Docs site · GitHub presence · Charts · Engineering: how to use this system · Decision log.
