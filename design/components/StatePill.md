# StatePill

The state pill shows one state from the vocabulary as icon, label, tone and style together, so no state is ever shown by colour alone.

## When to use

Every place a unit, push turn, runbook, ask, finding, verdict or claim shows its state. Never invent a state outside `export/states.json`.

## Anatomy and sizes

Icon (14 px, 12 px small) · label (`label` style) · optional count · optional 9-character SHA · optional `by` name. Height `control-sm` (24 px compact, 28 px comfortable); small is 20 px.

## Variants

Four styles fixed per state: **solid** (committed fact the operator must not miss: GO given, GO, stopped, urgent), **outline** with a dashed 1.5 px border (waits on the operator's command: ready for GO, ready), **subtle** (in flight or settled), **quiet** (closed, dropped). Sizes `md` and `sm`.

## States

Static. A state change animates colour over `duration-base` with `ease-standard`; reduced motion makes it instant. Never pulse or blink a pill.

## Keyboard

Not focusable. If the pill opens something, wrap it in a link or button that names the action.

## Accessibility

The label is real text, so screen readers read the state. Claim labels add a border style (solid, dashed, dotted) as a second channel. In forced-colours mode pills draw a system-colour border; solid pills get 2 px.

## Content

Use the label exactly as the vocabulary spells it: `Ready for GO`, `GO given`, `Changes needed`. Sentence case except GO. No synonyms (never Approved, Done for GO, Shipped).

## Do

- Pair `ready-for-go` with the SHA it applies to.
- Show `by` on GO given and on hold.

## Don't

- Don't recolour a pill to fit a layout.
- Don't render ready as solid or GO given as outline.
- Don't show a pill without its label except in the thread list, where the label stays as visually hidden text.

## What the consumer provides

`group` (unit, turn, runbook, ask, severity, verdict, claim) · `state` · `size` · `count` · `sha` · `by`.
