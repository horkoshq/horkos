# Engineering: how to use this system

Tokens are the source of truth. Everything a UI unit needs is exported in two forms, every exported file is under 500 lines, and no file carries the product name except the `brand-name` token.

## Token export

| Need | File | Form |
| --- | --- | --- |
| CSS custom properties | `export/css/index.css` imports `fonts.css`, `primitives.css`, `theme-light.css`, `theme-dark.css`, `theme-hc-light.css`, `theme-hc-dark.css`, `scale.css`, `density.css`, `type.css` | `--name: value`; semantic tokens alias primitives with `var()` |
| W3C Design Tokens | `export/dtcg/primitives.tokens.json`, `theme-*.tokens.json`, `scale.tokens.json` | `$type`, `$value`, `$description`; aliases as `{color.cyan-600}` |
| State vocabulary | `export/states.json` | groups, states, tone, style, icon, label, rule |
| Fonts | `fonts/*.woff2` and the two OFL texts | Unmodified files, Latin and Latin Extended subsets |
| Icons | `assets/Icons/*.svg` | Lucide SVGs, ISC licence |
| CLI banner | `assets/CLI/banner.txt`, `assets/CLI/banner-compact.txt` | Plain ASCII; every `@` is the seal (see Terminal and CLI) |

The longest file is 173 lines, so all of them can live in the repo as ordinary files without an entry in `.horkos/generated.txt`.

## What P4.1-1 does with it

1. Copy `export/css/*.css` into `web/src/theme/` unchanged and import `web/src/theme/index.css` once in `main.tsx`. Fix the font URLs in `fonts.css` to `/fonts/`.
2. Copy `fonts/*.woff2` into `web/public/fonts/` and the OFL texts next to them. Add both fonts and Lucide to `NOTICE`.
3. Copy `export/dtcg/` to `web/src/theme/tokens/` for tooling and tests; it is not loaded at runtime.
4. Copy `export/states.json` to `web/src/theme/states.json`; components import it and never hard-code a state.
5. Add `lucide-react` to `web/package.json` (its version lives only there, per the one-pin rule) and import icons by the names in `states.json` and the component guidelines.
6. Write `web/src/theme/theme.ts`: set `data-theme` from the setting (System, Light, Dark, High contrast); System follows `prefers-color-scheme` and picks the hc pair when `prefers-contrast: more`. Set `data-density` from Appearance. Store the choice in settings, not in localStorage.
7. Replace `web/src/index.css` with base styles that read tokens only (body font, `::selection`, focus ring), and delete the placeholder system font stack.
8. Add a Vitest test that every `var(--x)` used in `*.module.css` exists in the theme files, and one that every state in `states.json` has an icon the app imports.
9. The desktop placeholder (`desktop/ui/index.html`) takes `theme-light.css` and `theme-dark.css` values for its two colours until it loads the web app (P4.12-1).

## Naming rules

- Kebab case, lowercase, ASCII. No product name anywhere in code, tokens, classes or file names.
- Primitives: `<hue>-<step>`, steps 50 to 950 (neutral 0 to 1050). Only semantic tokens reference them.
- Semantic colour: `<role>-<variant>`: `bg-surface`, `text-secondary`, `border-control`, `<tone>-fg`, `<tone>-bg-subtle`, `<tone>-border`, `<tone>-fill`, `on-<tone>`.
- States: `state-<group>-<id>`, ids exactly as in `states.json`.
- Scales name the value: `space-12` is 12 px, `radius-4` is 4 px. Others name the role: `duration-base`, `z-dialog`, `bp-laptop`, `control-md`, `elevation-2`.
- CSS modules: one `Component.module.css` per component, camelCase class names, only `var(--token)` values. No hex, no px values that a token covers. Breakpoints are copied as numbers with the token name in a comment, because custom properties do not work in media queries.
- Components: PascalCase files and exports, one component per file, each file under 500 lines.

## Adding a component

1. Check whether an existing component or a variant covers it. Prefer a variant.
2. Write its guideline (purpose, anatomy, variants, sizes, every state, keyboard, accessibility, content, do and don't, props) in this system under `components/<Name>/README.md`, and a preview in light and dark.
3. Use semantic tokens only. If a new colour role is needed, add a semantic token to `tokens.json` for all four themes, with a usage note naming its grounds, and rerun the contrast check; it must pass in every theme before it ships.
4. Any new state goes into `states.json` with a tone, style, icon, label and rule, and into the state vocabulary section. Never add a state in one component only.
5. Build it in `web/src/components/<Name>/` with its CSS module and tests (render, keyboard, axe), then record the addition in the decision log if it changes a rule.

## Changing a token

Change it in the design system first, re-export, and replace the files in `web/src/theme/` in one commit. The contrast table must stay at zero failures. Never edit an exported file by hand in the repo.
