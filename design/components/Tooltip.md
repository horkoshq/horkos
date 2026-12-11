# Tooltip

A tooltip names or explains a control on hover and keyboard focus, using the inverse surface.

## When to use

Icon-only buttons, truncated hashes (full value), keyboard shortcuts. Never for information someone must read to act.

## Anatomy and sizes

`bg-inverse`, `text-inverse`, 12/16 text, `radius-4`, `elevation-2`, 6 px from the trigger. Optional kbd chip.

## Variants

Top (default) or bottom.

## States

Shown on hover or focus; hidden on leave, blur or Escape. No delay on focus; 400 ms delay on hover in the app.

## Keyboard

Escape dismisses without moving focus.

## Accessibility

Linked with `aria-describedby`. Content is text only; no links or buttons inside.

## Content

A few words. No full stop for fragments.

## Do

- Show full SHAs in a tooltip.

## Don't

- Don't hide errors or warnings in a tooltip.

## What the consumer provides

`text` · `shortcut` · `side` · one child element.
