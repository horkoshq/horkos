# IconButton

An icon-only button for frequent, well-known actions in dense places: copy, close, settings, refresh.

## When to use

Toolbars, panel headers, rows. If the action is rare or risky, use a labelled Button.

## Anatomy and sizes

One 16 px icon (14 px small) in a square of the control height. A tooltip shows the label on hover and focus.

## Variants

ghost (default) or secondary; sizes sm and md.

## States

As Button. The tooltip appears on hover and keyboard focus and hides on Escape.

## Keyboard

Enter and Space activate; Escape hides the tooltip.

## Accessibility

`label` is required and becomes `aria-label`. Shortcuts show in the tooltip as a kbd chip.

## Content

Label as a verb phrase: `Copy SHA`, `Close inspector`.

## Do

- Use for copy, close, wrap, refresh.

## Don't

- Don't use for Stop, GO, Hold or anything that writes to the ledger.

## What the consumer provides

`icon` · `label` · `size` · `variant` · `shortcut`.
