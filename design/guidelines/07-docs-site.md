# Docs site

The MkDocs Material site uses the same fonts and tokens as the app: two schemes mapped to the light and dark themes, the accent for links, and graphite surfaces. Verified against the Material docs: custom colours need `primary: custom` and `accent: custom`; fonts are set with `--md-text-font` and `--md-code-font`; `theme.font: false` stops loading Google Fonts.

## mkdocs.yml

```yaml
theme:
  name: material
  font: false
  logo: assets/mark-on-dark.svg
  favicon: assets/favicon.svg
  palette:
    - media: "(prefers-color-scheme: light)"
      scheme: default
      primary: custom
      accent: custom
      toggle:
        icon: material/brightness-7
        name: Switch to dark mode
    - media: "(prefers-color-scheme: dark)"
      scheme: slate
      primary: custom
      accent: custom
      toggle:
        icon: material/brightness-4
        name: Switch to light mode
extra_css:
  - stylesheets/tokens.css
  - stylesheets/extra.css
```

## stylesheets/extra.css

Copy `export/css/primitives.css`, `theme-light.css`, `theme-dark.css` and `fonts.css` into `docs/stylesheets/tokens.css` (fix the font paths), then map Material's variables to semantic tokens:

```css
:root {
  --md-text-font: "Atkinson Hyperlegible Next";
  --md-code-font: "Atkinson Hyperlegible Mono";
}
[data-md-color-scheme="default"] {
  --md-primary-fg-color: var(--neutral-925);
  --md-primary-fg-color--light: var(--neutral-800);
  --md-primary-fg-color--dark: var(--neutral-1000);
  --md-accent-fg-color: var(--cyan-700);
  --md-typeset-a-color: var(--cyan-800);
}
[data-md-color-scheme="slate"] {
  --md-hue: 200;
  --md-primary-fg-color: var(--neutral-950);
  --md-primary-fg-color--light: var(--neutral-900);
  --md-primary-fg-color--dark: var(--neutral-1000);
  --md-accent-fg-color: var(--cyan-300);
  --md-typeset-a-color: var(--cyan-400);
}
```

- The header bar is graphite in both schemes (`neutral-925` light, `neutral-950` dark), with the mark and the name in white: it matches the app's dark chrome and keeps the accent for links.
- Links use the same steps as `link` in each theme (`cyan-800` light, `cyan-400` dark).
- Admonitions map to tones: note → info, tip → go, warning → attention, danger → danger. Use the state pill wording in protocol docs.
- Unknown, to check when building the site: the exact names of Material's background, code and admonition variables (for example `--md-default-bg-color`, `--md-code-bg-color`). Set them to `bg-surface` and `bg-sunken` once confirmed in the theme's palette source.
