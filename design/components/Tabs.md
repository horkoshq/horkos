# Tabs

Tabs switch between views of one item, such as a unit's Review, Diff, Fingerprints and Timeline.

## When to use

Inside panels. Not for navigation between pages.

## Anatomy and sizes

Tab list with a bottom divider · tabs: optional icon, label, optional count. Selected tab: primary text and a 2 px accent underline.

## Variants

One style, `control-lg` height.

## States

Hover to primary text; selected as above; focus ring on the tab.

## Keyboard

Left and Right move and select, Home and End jump. Tab moves into the panel.

## Accessibility

`tablist`, `tab` with `aria-selected` and `aria-controls`, `tabpanel` with `aria-labelledby`.

## Content

One-word labels where possible. Counts only when they help decide (Review 4).

## Do

- Keep the selected tab when the item updates live.

## Don't

- Don't use more than six tabs.

## What the consumer provides

`tabs` [{id, label, icon, count}] · `value` · `onChange` · `label`.
