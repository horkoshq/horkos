# Accessibility and contrast

Target: WCAG 2.1 AA everywhere; the high-contrast themes meet AAA contrast (7:1 for text). The build solves every semantic colour for contrast and fails if a pairing misses its floor, so these numbers are computed, not eyeballed.

## Rules

- **Text** clears 4.5:1 on every ground its token's usage note names, in light and dark; 7:1 in the high-contrast themes. `text-disabled` is the only exemption (WCAG 1.4.3 excludes inactive controls).
- **Borders that identify a control** (`border-control`, tone borders, `focus-ring`) clear 3:1 on surfaces; 4.5:1 in high contrast. `border-subtle` is decorative and never the only boundary of a control.
- **Focus** is always visible: a 2 px `focus-ring` outline with a 2 px offset in the ground colour. Inputs use a 0 offset ring that replaces the border. Focus is never removed without a replacement.
- **State is never colour alone.** Every state pill has an icon and a word; every diff line has a sign; selection adds a border and weight; charts have a legend and a table view.
- **Colour-blind safety.** Danger and attention fills are close under protanopia (ΔE 3.5 light, 3.1 dark, validated with the Machado 2009 model). They are never the only cue: stopped and urgent are solid, everything in the attention tone is subtle, and severities use chevrons and words. The chart palette passes the categorical CVD check (worst adjacent ΔE 10.1).
- **Keyboard.** Every action works without a mouse: the palette reaches every view, the queue board reorders with Space and the arrows, split panes resize with the arrows, dialogs trap and return focus.
- **Motion.** `prefers-reduced-motion` sets every duration to 0 and stops spinner and skeleton animation. Nothing flashes.
- **Targets.** Minimum pointer target 24 by 24 px (`target-min`). Small icon buttons are 24 px.
- **Forced colours.** Pills, badges, buttons, cards and inputs draw a system-colour border; solid pills get 2 px; focus uses `Highlight`.
- **Live regions.** The log is `role=log` (polite). Queue moves are assertive. Copy confirmations and GO match status are polite.

## Checked

- 246 colour pairings × 4 themes = 984 checks, 0 failures (table below).
- axe-core 4 colour-contrast on every component preview: no AA violations in light and dark; no AAA violations inside the high-contrast themes.
- Chart palette and state fills through the dataviz CVD validator.

## Contrast table

Ratios are WCAG 2 contrast ratios. Floor is light and dark / high contrast. Kind: text needs 4.5 (7 in high contrast), ui needs 3 (4.5), graphic needs 3, exempt is listed for completeness.


### Text

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `text-primary` | `bg-canvas` | text | 15.33 | 18.24 | 19.00 | 18.78 | 4.5 / 7 |
| `text-primary` | `bg-surface` | text | 16.68 | 17.18 | 19.00 | 18.78 | 4.5 / 7 |
| `text-primary` | `bg-raised` | text | 16.68 | 16.01 | 19.00 | 18.15 | 4.5 / 7 |
| `text-primary` | `bg-sunken` | text | 15.33 | 18.96 | 18.24 | 18.78 | 4.5 / 7 |
| `text-primary` | `bg-hover` | text | 14.19 | 14.35 | 16.16 | 16.45 | 4.5 / 7 |
| `text-primary` | `bg-active` | text | 13.18 | 12.14 | 15.02 | 15.33 | 4.5 / 7 |
| `text-primary` | `bg-selected` | text | 15.59 | 13.68 | 17.77 | 13.10 | 4.5 / 7 |
| `text-primary` | `bg-tinted-operator` | text | 15.59 | 13.68 | 17.77 | 13.10 | 4.5 / 7 |
| `text-primary` | `diff-add-bg` | text | 15.73 | 13.62 | 17.93 | 13.04 | 4.5 / 7 |
| `text-primary` | `diff-del-bg` | text | 15.44 | 14.08 | 17.60 | 13.48 | 4.5 / 7 |
| `text-primary` | `diff-hunk-bg` | text | 15.53 | 13.82 | 17.70 | 13.23 | 4.5 / 7 |
| `text-primary` | `diff-add-emph` | text | 14.55 | 10.18 | 16.57 | 13.04 | 4.5 / 7 |
| `text-primary` | `diff-del-emph` | text | 14.04 | 11.24 | 16.00 | 13.48 | 4.5 / 7 |
| `text-primary` | `selection-bg` | text | 14.36 | 10.46 | 16.36 | 13.10 | 4.5 / 7 |
| `text-secondary` | `bg-canvas` | text | 9.13 | 10.95 | 14.95 | 14.69 | 4.5 / 7 |
| `text-secondary` | `bg-surface` | text | 9.94 | 10.31 | 14.95 | 14.69 | 4.5 / 7 |
| `text-secondary` | `bg-raised` | text | 9.94 | 9.61 | 14.95 | 14.20 | 4.5 / 7 |
| `text-secondary` | `bg-sunken` | text | 9.13 | 11.38 | 14.35 | 14.69 | 4.5 / 7 |
| `text-secondary` | `bg-hover` | text | 8.45 | 8.61 | 12.72 | 12.87 | 4.5 / 7 |
| `text-secondary` | `bg-active` | text | 7.85 | 7.29 | 11.82 | 11.99 | 4.5 / 7 |
| `text-secondary` | `bg-selected` | text | 9.29 | 8.21 | 13.98 | 10.25 | 4.5 / 7 |
| `text-secondary` | `bg-tinted-operator` | text | 9.29 | 8.21 | 13.98 | 10.25 | 4.5 / 7 |
| `text-secondary` | `diff-add-bg` | text | 9.37 | 8.17 | 14.10 | 10.20 | 4.5 / 7 |
| `text-secondary` | `diff-del-bg` | text | 9.20 | 8.45 | 13.84 | 10.54 | 4.5 / 7 |
| `text-secondary` | `diff-hunk-bg` | text | 9.25 | 8.29 | 13.92 | 10.35 | 4.5 / 7 |
| `text-secondary` | `diff-add-emph` | text | 8.67 | 6.11 | 13.04 | 10.20 | 4.5 / 7 |
| `text-secondary` | `diff-del-emph` | text | 8.36 | 6.74 | 12.58 | 10.54 | 4.5 / 7 |
| `text-secondary` | `selection-bg` | text | 8.55 | 6.28 | 12.87 | 10.25 | 4.5 / 7 |
| `text-primary` | `accent-bg-subtle` | text | 14.36 | 13.68 | 17.77 | 13.10 | 4.5 / 7 |
| `text-secondary` | `accent-bg-subtle` | text | 8.55 | 8.21 | 13.98 | 10.25 | 4.5 / 7 |
| `text-primary` | `neutral-bg-subtle` | text | 14.19 | 14.35 | 18.24 | 17.46 | 4.5 / 7 |
| `text-secondary` | `neutral-bg-subtle` | text | 8.45 | 8.61 | 14.35 | 13.66 | 4.5 / 7 |
| `text-primary` | `info-bg-subtle` | text | 14.15 | 13.82 | 17.70 | 13.23 | 4.5 / 7 |
| `text-secondary` | `info-bg-subtle` | text | 8.43 | 8.29 | 13.92 | 10.35 | 4.5 / 7 |
| `text-primary` | `attention-bg-subtle` | text | 14.12 | 13.78 | 17.64 | 13.20 | 4.5 / 7 |
| `text-secondary` | `attention-bg-subtle` | text | 8.41 | 8.27 | 13.88 | 10.33 | 4.5 / 7 |
| `text-primary` | `danger-bg-subtle` | text | 14.04 | 14.08 | 17.60 | 13.48 | 4.5 / 7 |
| `text-secondary` | `danger-bg-subtle` | text | 8.36 | 8.45 | 13.84 | 10.54 | 4.5 / 7 |
| `text-primary` | `go-bg-subtle` | text | 14.55 | 13.62 | 17.93 | 13.04 | 4.5 / 7 |
| `text-secondary` | `go-bg-subtle` | text | 8.67 | 8.17 | 14.10 | 10.20 | 4.5 / 7 |
| `text-primary` | `ready-bg-subtle` | text | 14.01 | 14.10 | 17.61 | 13.50 | 4.5 / 7 |
| `text-secondary` | `ready-bg-subtle` | text | 8.35 | 8.46 | 13.85 | 10.56 | 4.5 / 7 |
| `text-tertiary` | `bg-canvas` | text | 6.54 | 7.67 | 9.94 | 11.77 | 4.5 / 7 |
| `text-tertiary` | `bg-surface` | text | 7.12 | 7.23 | 9.94 | 11.77 | 4.5 / 7 |
| `text-tertiary` | `bg-raised` | text | 7.12 | 6.73 | 9.94 | 11.38 | 4.5 / 7 |
| `text-tertiary` | `bg-sunken` | text | 6.54 | 7.97 | 9.54 | 11.77 | 4.5 / 7 |
| `text-tertiary` | `bg-hover` | text | 6.05 | 6.04 | 8.45 | 10.31 | 4.5 / 7 |
| `text-tertiary` | `bg-active` | text | 5.63 | 5.11 | 7.85 | 9.61 | 4.5 / 7 |
| `text-tertiary` | `bg-selected` | text | 6.65 | 5.75 | 9.29 | 8.21 | 4.5 / 7 |
| `text-tertiary` | `bg-tinted-operator` | text | 6.65 | 5.75 | 9.29 | 8.21 | 4.5 / 7 |
| `text-disabled` | `bg-canvas` | exempt | 2.28 | 2.67 | 3.62 | 4.05 | none |
| `text-disabled` | `bg-surface` | exempt | 2.48 | 2.52 | 3.62 | 4.05 | none |
| `text-disabled` | `bg-raised` | exempt | 2.48 | 2.34 | 3.62 | 3.92 | none |
| `text-disabled` | `bg-sunken` | exempt | 2.28 | 2.78 | 3.47 | 4.05 | none |
| `text-inverse` | `bg-inverse` | text | 12.87 | 12.72 | 16.15 | 16.01 | 4.5 / 7 |
| `link` | `bg-canvas` | text | 7.29 | 8.27 | 10.90 | 12.04 | 4.5 / 7 |
| `link` | `bg-surface` | text | 7.93 | 7.79 | 10.90 | 12.04 | 4.5 / 7 |
| `link` | `bg-raised` | text | 7.93 | 7.26 | 10.90 | 11.64 | 4.5 / 7 |
| `link` | `bg-sunken` | text | 7.29 | 8.60 | 10.46 | 12.04 | 4.5 / 7 |
| `link` | `bg-hover` | text | 6.75 | 6.51 | 9.27 | 10.55 | 4.5 / 7 |
| `link` | `bg-active` | text | 6.27 | 5.51 | 8.61 | 9.83 | 4.5 / 7 |
| `link` | `bg-selected` | text | 7.42 | 6.20 | 10.19 | 8.40 | 4.5 / 7 |
| `link` | `bg-tinted-operator` | text | 7.42 | 6.20 | 10.19 | 8.40 | 4.5 / 7 |

### Borders and focus

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `border-control` | `bg-canvas` | ui | 3.32 | 5.25 | 7.12 | 5.65 | 3 / 4.5 |
| `border-control` | `bg-surface` | ui | 3.62 | 4.95 | 7.12 | 5.65 | 3 / 4.5 |
| `border-control` | `bg-raised` | ui | 3.62 | 4.61 | 7.12 | 5.46 | 3 / 4.5 |
| `border-control` | `bg-sunken` | ui | 3.32 | 5.46 | 6.83 | 5.65 | 3 / 4.5 |
| `border-control` | `bg-hover` | ui | 3.08 | 4.13 | 6.05 | 4.95 | 3 / 4.5 |
| `border-strong` | `bg-canvas` | ui | 4.63 | 5.25 | 9.94 | 8.25 | 3 / 4.5 |
| `border-strong` | `bg-surface` | ui | 5.04 | 4.95 | 9.94 | 8.25 | 3 / 4.5 |
| `border-strong` | `bg-raised` | ui | 5.04 | 4.61 | 9.94 | 7.97 | 3 / 4.5 |
| `border-strong` | `bg-sunken` | ui | 4.63 | 5.46 | 9.54 | 8.25 | 3 / 4.5 |
| `border-subtle` | `bg-canvas` | exempt | 1.16 | 1.50 | 3.62 | 5.65 | none |
| `border-subtle` | `bg-surface` | exempt | 1.26 | 1.42 | 3.62 | 5.65 | none |
| `border-subtle` | `bg-raised` | exempt | 1.26 | 1.32 | 3.62 | 5.46 | none |
| `border-subtle` | `bg-sunken` | exempt | 1.16 | 1.56 | 3.47 | 5.65 | none |
| `focus-ring` | `bg-canvas` | ui | 3.97 | 5.99 | 5.81 | 8.90 | 3 / 4.5 |
| `focus-ring` | `bg-surface` | ui | 4.32 | 5.65 | 5.81 | 8.90 | 3 / 4.5 |
| `focus-ring` | `bg-raised` | ui | 4.32 | 5.26 | 5.81 | 8.60 | 3 / 4.5 |
| `focus-ring` | `bg-sunken` | ui | 3.97 | 6.23 | 5.58 | 8.90 | 3 / 4.5 |
| `focus-ring` | `bg-hover` | ui | 3.68 | 4.71 | 4.94 | 7.79 | 3 / 4.5 |
| `focus-ring` | `bg-active` | ui | 3.42 | 3.99 | 4.59 | 7.26 | 3 / 4.5 |
| `focus-ring` | `bg-selected` | ui | 4.04 | 4.49 | 5.43 | 6.20 | 3 / 4.5 |

### Tone: accent

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `accent-fg` | `bg-canvas` | text | 7.29 | 8.27 | 10.90 | 12.04 | 4.5 / 7 |
| `accent-fg` | `bg-surface` | text | 7.93 | 7.79 | 10.90 | 12.04 | 4.5 / 7 |
| `accent-fg` | `bg-raised` | text | 7.93 | 7.26 | 10.90 | 11.64 | 4.5 / 7 |
| `accent-fg` | `bg-sunken` | text | 7.29 | 8.60 | 10.46 | 12.04 | 4.5 / 7 |
| `accent-fg` | `bg-hover` | text | 6.75 | 6.51 | 9.27 | 10.55 | 4.5 / 7 |
| `accent-fg` | `bg-selected` | text | 7.42 | 6.20 | 10.19 | 8.40 | 4.5 / 7 |
| `accent-fg` | `accent-bg-subtle` | text | 6.83 | 6.20 | 10.19 | 8.40 | 4.5 / 7 |
| `accent-border` | `bg-canvas` | ui | 3.97 | 4.40 | 5.81 | 8.90 | 3 / 4.5 |
| `accent-border` | `bg-surface` | ui | 4.32 | 4.14 | 5.81 | 8.90 | 3 / 4.5 |
| `accent-border` | `bg-raised` | ui | 4.32 | 3.86 | 5.81 | 8.60 | 3 / 4.5 |
| `accent-border` | `bg-sunken` | ui | 3.97 | 4.57 | 5.58 | 8.90 | 3 / 4.5 |
| `accent-border` | `accent-bg-subtle` | ui | 3.72 | 3.30 | 5.43 | 6.20 | 3 / 4.5 |
| `on-accent` | `accent-fill` | text | 5.81 | 4.73 | 7.93 | 8.90 | 4.5 / 7 |
| `on-accent` | `accent-fill-hover` | text | 7.93 | 6.44 | 10.90 | 12.04 | 4.5 / 7 |
| `on-accent` | `accent-fill-active` | text | 10.90 | 8.90 | 14.25 | 15.20 | 4.5 / 7 |

### Tone: neutral

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `neutral-fg` | `bg-canvas` | text | 6.54 | 10.95 | 9.94 | 11.77 | 4.5 / 7 |
| `neutral-fg` | `bg-surface` | text | 7.12 | 10.31 | 9.94 | 11.77 | 4.5 / 7 |
| `neutral-fg` | `bg-raised` | text | 7.12 | 9.61 | 9.94 | 11.38 | 4.5 / 7 |
| `neutral-fg` | `bg-sunken` | text | 6.54 | 11.38 | 9.54 | 11.77 | 4.5 / 7 |
| `neutral-fg` | `bg-hover` | text | 6.05 | 8.61 | 8.45 | 10.31 | 4.5 / 7 |
| `neutral-fg` | `bg-selected` | text | 6.65 | 8.21 | 9.29 | 8.21 | 4.5 / 7 |
| `neutral-fg` | `neutral-bg-subtle` | text | 6.05 | 8.61 | 9.54 | 10.95 | 4.5 / 7 |
| `neutral-border` | `bg-canvas` | ui | 3.32 | 5.25 | 5.04 | 5.65 | 3 / 4.5 |
| `neutral-border` | `bg-surface` | ui | 3.62 | 4.95 | 5.04 | 5.65 | 3 / 4.5 |
| `neutral-border` | `bg-raised` | ui | 3.62 | 4.61 | 5.04 | 5.46 | 3 / 4.5 |
| `neutral-border` | `bg-sunken` | ui | 3.32 | 5.46 | 4.84 | 5.65 | 3 / 4.5 |
| `neutral-border` | `neutral-bg-subtle` | ui | 3.08 | 4.13 | 4.84 | 5.25 | 3 / 4.5 |
| `on-neutral` | `neutral-fill` | text | 5.04 | 5.65 | 7.12 | 8.25 | 4.5 / 7 |

### Tone: info

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `info-fg` | `bg-canvas` | text | 5.67 | 10.89 | 11.26 | 11.71 | 4.5 / 7 |
| `info-fg` | `bg-surface` | text | 6.17 | 10.25 | 11.26 | 11.71 | 4.5 / 7 |
| `info-fg` | `bg-raised` | text | 6.17 | 9.55 | 11.26 | 11.31 | 4.5 / 7 |
| `info-fg` | `bg-sunken` | text | 5.67 | 11.31 | 10.81 | 11.71 | 4.5 / 7 |
| `info-fg` | `bg-hover` | text | 5.25 | 8.56 | 9.58 | 10.25 | 4.5 / 7 |
| `info-fg` | `bg-selected` | text | 5.77 | 8.16 | 10.53 | 8.16 | 4.5 / 7 |
| `info-fg` | `info-bg-subtle` | text | 5.24 | 8.24 | 10.48 | 8.24 | 4.5 / 7 |
| `info-border` | `bg-canvas` | ui | 4.18 | 4.18 | 6.17 | 8.45 | 3 / 4.5 |
| `info-border` | `bg-surface` | ui | 4.54 | 3.94 | 6.17 | 8.45 | 3 / 4.5 |
| `info-border` | `bg-raised` | ui | 4.54 | 3.67 | 6.17 | 8.16 | 3 / 4.5 |
| `info-border` | `bg-sunken` | ui | 4.18 | 4.35 | 5.92 | 8.45 | 3 / 4.5 |
| `info-border` | `info-bg-subtle` | ui | 3.86 | 3.17 | 5.75 | 5.95 | 3 / 4.5 |
| `on-info` | `info-fill` | text | 6.17 | 6.07 | 8.32 | 8.45 | 4.5 / 7 |

### Tone: attention

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `attention-fg` | `bg-canvas` | text | 5.60 | 10.67 | 11.15 | 11.47 | 4.5 / 7 |
| `attention-fg` | `bg-surface` | text | 6.10 | 10.05 | 11.15 | 11.47 | 4.5 / 7 |
| `attention-fg` | `bg-raised` | text | 6.10 | 9.36 | 11.15 | 11.09 | 4.5 / 7 |
| `attention-fg` | `bg-sunken` | text | 5.60 | 11.09 | 10.71 | 11.47 | 4.5 / 7 |
| `attention-fg` | `bg-hover` | text | 5.19 | 8.39 | 9.49 | 10.05 | 4.5 / 7 |
| `attention-fg` | `bg-selected` | text | 5.70 | 8.00 | 10.43 | 8.00 | 4.5 / 7 |
| `attention-fg` | `attention-bg-subtle` | text | 5.16 | 8.06 | 10.36 | 8.06 | 4.5 / 7 |
| `attention-border` | `bg-canvas` | ui | 4.20 | 4.16 | 6.10 | 8.33 | 3 / 4.5 |
| `attention-border` | `bg-surface` | ui | 4.57 | 3.92 | 6.10 | 8.33 | 3 / 4.5 |
| `attention-border` | `bg-raised` | ui | 4.57 | 3.65 | 6.10 | 8.05 | 3 / 4.5 |
| `attention-border` | `bg-sunken` | ui | 4.20 | 4.33 | 5.85 | 8.33 | 3 / 4.5 |
| `attention-border` | `attention-bg-subtle` | ui | 3.87 | 3.15 | 5.66 | 5.86 | 3 / 4.5 |
| `on-attention` | `attention-fill` | text | 6.10 | 6.01 | 8.27 | 8.33 | 4.5 / 7 |

### Tone: danger

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `danger-fg` | `bg-canvas` | text | 6.08 | 10.45 | 11.70 | 11.24 | 4.5 / 7 |
| `danger-fg` | `bg-surface` | text | 6.62 | 9.85 | 11.70 | 11.24 | 4.5 / 7 |
| `danger-fg` | `bg-raised` | text | 6.62 | 9.17 | 11.70 | 10.86 | 4.5 / 7 |
| `danger-fg` | `bg-sunken` | text | 6.08 | 10.86 | 11.24 | 11.24 | 4.5 / 7 |
| `danger-fg` | `bg-hover` | text | 5.63 | 8.22 | 9.96 | 9.85 | 4.5 / 7 |
| `danger-fg` | `bg-selected` | text | 6.19 | 7.84 | 10.94 | 7.84 | 4.5 / 7 |
| `danger-fg` | `danger-bg-subtle` | text | 5.57 | 8.07 | 10.84 | 8.07 | 4.5 / 7 |
| `danger-border` | `bg-canvas` | ui | 3.31 | 5.28 | 4.89 | 7.99 | 3 / 4.5 |
| `danger-border` | `bg-surface` | ui | 3.60 | 4.97 | 4.89 | 7.99 | 3 / 4.5 |
| `danger-border` | `bg-raised` | ui | 3.60 | 4.63 | 4.89 | 7.72 | 3 / 4.5 |
| `danger-border` | `bg-sunken` | ui | 3.31 | 5.49 | 4.69 | 7.99 | 3 / 4.5 |
| `danger-border` | `danger-bg-subtle` | ui | 3.03 | 4.07 | 4.53 | 5.73 | 3 / 4.5 |
| `on-danger` | `danger-fill` | text | 4.89 | 5.68 | 8.90 | 7.99 | 4.5 / 7 |
| `on-danger` | `danger-fill-hover` | text | 6.62 | 7.99 | 11.70 | 11.24 | 4.5 / 7 |
| `on-danger` | `danger-fill-active` | text | 8.90 | 11.24 | 14.66 | 14.67 | 4.5 / 7 |

### Tone: go

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `go-fg` | `bg-canvas` | text | 7.04 | 8.41 | 10.60 | 12.31 | 4.5 / 7 |
| `go-fg` | `bg-surface` | text | 7.66 | 7.92 | 10.60 | 12.31 | 4.5 / 7 |
| `go-fg` | `bg-raised` | text | 7.66 | 7.38 | 10.60 | 11.89 | 4.5 / 7 |
| `go-fg` | `bg-sunken` | text | 7.04 | 8.74 | 10.18 | 12.31 | 4.5 / 7 |
| `go-fg` | `bg-hover` | text | 6.51 | 6.62 | 9.02 | 10.78 | 4.5 / 7 |
| `go-fg` | `bg-selected` | text | 7.16 | 6.31 | 9.92 | 8.58 | 4.5 / 7 |
| `go-fg` | `go-bg-subtle` | text | 6.68 | 6.28 | 10.00 | 8.54 | 4.5 / 7 |
| `go-border` | `bg-canvas` | ui | 3.81 | 4.59 | 5.61 | 6.60 | 3 / 4.5 |
| `go-border` | `bg-surface` | ui | 4.14 | 4.32 | 5.61 | 6.60 | 3 / 4.5 |
| `go-border` | `bg-raised` | ui | 4.14 | 4.03 | 5.61 | 6.38 | 3 / 4.5 |
| `go-border` | `bg-sunken` | ui | 3.81 | 4.77 | 5.39 | 6.60 | 3 / 4.5 |
| `go-border` | `go-bg-subtle` | ui | 3.61 | 3.43 | 5.29 | 4.58 | 3 / 4.5 |
| `on-go` | `go-fill` | text | 5.61 | 4.93 | 7.66 | 9.04 | 4.5 / 7 |
| `on-go` | `go-fill-hover` | text | 7.66 | 6.60 | 10.60 | 12.31 | 4.5 / 7 |
| `on-go` | `go-fill-active` | text | 10.60 | 9.04 | 14.19 | 15.50 | 4.5 / 7 |

### Tone: ready

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ready-fg` | `bg-canvas` | text | 6.12 | 10.25 | 11.75 | 11.03 | 4.5 / 7 |
| `ready-fg` | `bg-surface` | text | 6.66 | 9.66 | 11.75 | 11.03 | 4.5 / 7 |
| `ready-fg` | `bg-raised` | text | 6.66 | 9.00 | 11.75 | 10.65 | 4.5 / 7 |
| `ready-fg` | `bg-sunken` | text | 6.12 | 10.65 | 11.28 | 11.03 | 4.5 / 7 |
| `ready-fg` | `bg-hover` | text | 5.66 | 8.07 | 9.99 | 9.66 | 4.5 / 7 |
| `ready-fg` | `bg-selected` | text | 6.22 | 7.69 | 10.98 | 7.69 | 4.5 / 7 |
| `ready-fg` | `ready-bg-subtle` | text | 5.59 | 7.93 | 10.89 | 7.93 | 4.5 / 7 |
| `ready-border` | `bg-canvas` | ui | 3.34 | 5.22 | 4.95 | 7.88 | 3 / 4.5 |
| `ready-border` | `bg-surface` | ui | 3.64 | 4.92 | 4.95 | 7.88 | 3 / 4.5 |
| `ready-border` | `bg-raised` | ui | 3.64 | 4.58 | 4.95 | 7.61 | 3 / 4.5 |
| `ready-border` | `bg-sunken` | ui | 3.34 | 5.43 | 4.76 | 7.88 | 3 / 4.5 |
| `ready-border` | `ready-bg-subtle` | ui | 3.06 | 4.04 | 4.59 | 5.66 | 3 / 4.5 |
| `on-ready` | `ready-fill` | text | 4.95 | 5.61 | 8.96 | 7.88 | 4.5 / 7 |

### Diff

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `go-fg` | `diff-add-bg` | text | 7.22 | 6.28 | 10.00 | 8.54 | 4.5 / 7 |
| `go-fg` | `diff-add-emph` | text | 6.68 | 4.69 | 9.25 | 8.54 | 4.5 / 7 |
| `danger-fg` | `diff-del-bg` | text | 6.13 | 8.07 | 10.84 | 8.07 | 4.5 / 7 |
| `danger-fg` | `diff-del-emph` | text | 5.57 | 6.44 | 9.85 | 8.07 | 4.5 / 7 |

### Code and terminal

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `syntax-keyword` | `bg-sunken` | text | 5.92 | 7.85 | 8.36 | 11.37 | 4.5 / 7 |
| `syntax-keyword` | `bg-surface` | text | 6.44 | 7.12 | 8.71 | 11.37 | 4.5 / 7 |
| `syntax-keyword` | `diff-add-bg` | text | 6.08 | 5.64 | 8.22 | 7.89 | 4.5 / 7 |
| `syntax-keyword` | `diff-del-bg` | text | 5.96 | 5.83 | 8.07 | 8.16 | 4.5 / 7 |
| `syntax-string` | `bg-sunken` | text | 5.26 | 8.74 | 7.46 | 12.32 | 4.5 / 7 |
| `syntax-string` | `bg-surface` | text | 5.72 | 7.92 | 7.77 | 12.32 | 4.5 / 7 |
| `syntax-string` | `diff-add-bg` | text | 5.40 | 6.28 | 7.33 | 8.55 | 4.5 / 7 |
| `syntax-string` | `diff-del-bg` | text | 5.30 | 6.49 | 7.20 | 8.84 | 4.5 / 7 |
| `syntax-number` | `bg-sunken` | text | 5.84 | 7.83 | 8.18 | 11.37 | 4.5 / 7 |
| `syntax-number` | `bg-surface` | text | 6.35 | 7.09 | 8.52 | 11.37 | 4.5 / 7 |
| `syntax-number` | `diff-add-bg` | text | 5.99 | 5.62 | 8.04 | 7.90 | 4.5 / 7 |
| `syntax-number` | `diff-del-bg` | text | 5.88 | 5.81 | 7.89 | 8.16 | 4.5 / 7 |
| `syntax-function` | `bg-sunken` | text | 5.67 | 8.16 | 7.99 | 11.71 | 4.5 / 7 |
| `syntax-function` | `bg-surface` | text | 6.17 | 7.40 | 8.32 | 11.71 | 4.5 / 7 |
| `syntax-function` | `diff-add-bg` | text | 5.82 | 5.87 | 7.85 | 8.13 | 4.5 / 7 |
| `syntax-function` | `diff-del-bg` | text | 5.71 | 6.06 | 7.71 | 8.40 | 4.5 / 7 |
| `syntax-type` | `bg-sunken` | text | 5.34 | 8.60 | 7.61 | 12.04 | 4.5 / 7 |
| `syntax-type` | `bg-surface` | text | 5.81 | 7.79 | 7.93 | 12.04 | 4.5 / 7 |
| `syntax-type` | `diff-add-bg` | text | 5.48 | 6.18 | 7.48 | 8.36 | 4.5 / 7 |
| `syntax-type` | `diff-del-bg` | text | 5.38 | 6.38 | 7.35 | 8.64 | 4.5 / 7 |
| `syntax-comment` | `bg-sunken` | text | 4.63 | 7.97 | 9.54 | 11.77 | 4.5 / 7 |
| `syntax-comment` | `bg-surface` | text | 5.04 | 7.23 | 9.94 | 11.77 | 4.5 / 7 |
| `syntax-comment` | `diff-add-bg` | text | 4.76 | 5.73 | 9.37 | 8.17 | 4.5 / 7 |
| `syntax-comment` | `diff-del-bg` | text | 4.67 | 5.92 | 9.20 | 8.45 | 4.5 / 7 |
| `ansi-black` | `bg-sunken` | text | 18.15 | 5.46 | 18.96 | 8.25 | 4.5 / 7 |
| `ansi-bright-black` | `bg-sunken` | text | 18.78 | 7.97 | 19.61 | 11.77 | 4.5 / 7 |
| `ansi-red` | `bg-sunken` | text | 6.08 | 5.49 | 8.54 | 7.99 | 4.5 / 7 |
| `ansi-bright-red` | `bg-sunken` | text | 8.18 | 7.72 | 11.24 | 11.24 | 4.5 / 7 |
| `ansi-green` | `bg-sunken` | text | 5.16 | 4.77 | 7.35 | 9.04 | 4.5 / 7 |
| `ansi-bright-green` | `bg-sunken` | text | 7.04 | 6.38 | 10.18 | 12.31 | 4.5 / 7 |
| `ansi-yellow` | `bg-sunken` | text | 5.60 | 5.81 | 7.94 | 8.33 | 4.5 / 7 |
| `ansi-bright-yellow` | `bg-sunken` | text | 7.60 | 8.05 | 10.71 | 11.47 | 4.5 / 7 |
| `ansi-blue` | `bg-sunken` | text | 5.67 | 5.87 | 7.99 | 8.45 | 4.5 / 7 |
| `ansi-bright-blue` | `bg-sunken` | text | 7.65 | 8.16 | 10.81 | 11.71 | 4.5 / 7 |
| `ansi-magenta` | `bg-sunken` | text | 6.12 | 5.43 | 8.60 | 7.88 | 4.5 / 7 |
| `ansi-bright-magenta` | `bg-sunken` | text | 8.23 | 7.61 | 11.28 | 11.03 | 4.5 / 7 |
| `ansi-cyan` | `bg-sunken` | text | 5.26 | 4.65 | 7.46 | 9.04 | 4.5 / 7 |
| `ansi-bright-cyan` | `bg-sunken` | text | 7.14 | 6.30 | 10.31 | 12.32 | 4.5 / 7 |
| `ansi-white` | `bg-sunken` | text | 4.63 | 14.20 | 9.54 | 14.69 | 4.5 / 7 |
| `ansi-bright-white` | `bg-sunken` | text | 6.54 | 15.61 | 12.14 | 16.15 | 4.5 / 7 |

### Avatars

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `avatar-1-fg` | `avatar-1-bg` | graphic | 3.72 | 3.44 | 5.00 | 4.74 | 3 |
| `avatar-2-fg` | `avatar-2-bg` | graphic | 4.00 | 3.26 | 5.36 | 6.35 | 3 |
| `avatar-3-fg` | `avatar-3-bg` | graphic | 4.02 | 3.32 | 5.46 | 6.41 | 3 |
| `avatar-4-fg` | `avatar-4-bg` | graphic | 3.61 | 3.43 | 4.90 | 4.69 | 3 |
| `avatar-5-fg` | `avatar-5-bg` | graphic | 4.16 | 3.23 | 5.59 | 6.34 | 3 |
| `avatar-6-fg` | `avatar-6-bg` | graphic | 3.71 | 3.42 | 5.00 | 4.75 | 3 |
| `avatar-7-fg` | `avatar-7-bg` | graphic | 3.87 | 3.28 | 5.16 | 6.26 | 3 |
| `avatar-8-fg` | `avatar-8-bg` | graphic | 3.86 | 3.34 | 5.24 | 4.65 | 3 |
| `avatar-9-fg` | `avatar-9-bg` | graphic | 3.75 | 3.37 | 5.04 | 4.66 | 3 |
| `avatar-10-fg` | `avatar-10-bg` | graphic | 4.12 | 3.25 | 5.57 | 6.44 | 3 |

### Charts

| Foreground | Ground | Kind | Light | Dark | HC light | HC dark | Floor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `chart-1` | `bg-surface` | graphic | 4.32 | 5.65 | 4.32 | 6.44 | 3 |
| `chart-1` | `bg-raised` | graphic | 4.32 | 5.26 | 4.32 | 6.23 | 3 |
| `chart-2` | `bg-surface` | graphic | 3.50 | 5.11 | 3.50 | 5.83 | 3 |
| `chart-2` | `bg-raised` | graphic | 3.50 | 4.76 | 3.50 | 5.64 | 3 |
| `chart-3` | `bg-surface` | graphic | 3.14 | 5.71 | 3.14 | 6.52 | 3 |
| `chart-3` | `bg-raised` | graphic | 3.14 | 5.32 | 3.14 | 6.30 | 3 |
| `chart-4` | `bg-surface` | graphic | 3.47 | 5.15 | 3.47 | 5.88 | 3 |
| `chart-4` | `bg-raised` | graphic | 3.47 | 4.80 | 3.47 | 5.69 | 3 |
| `chart-5` | `bg-surface` | graphic | 3.25 | 5.51 | 3.25 | 6.29 | 3 |
| `chart-5` | `bg-raised` | graphic | 3.25 | 5.14 | 3.25 | 6.08 | 3 |
| `chart-other` | `bg-surface` | graphic | 3.62 | 4.95 | 3.62 | 5.65 | 3 |
| `chart-axis` | `bg-surface` | text | 7.12 | 7.23 | 9.94 | 11.77 | 4.5 / 7 |
