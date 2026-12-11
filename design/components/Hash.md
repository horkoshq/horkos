# Hash

A SHA or fingerprint, shown as 9 monospace characters with the full value in a tooltip and one-click copy of the full value.

## When to use

Every commit SHA, patch-id and fingerprint in the UI. Nine characters everywhere so values line up and compare at a glance.

## Anatomy and sizes

Value chip (`hash` style: 12/16 mono weight 500, sunken background, subtle border) · copy button (20 px). Emphasis adds a control border and weight 650 for the SHA in play.

## Variants

Default, emphasis, no copy (inside sentences and secondary columns).

## States

Copy: icon becomes a check for 1.6 s and a polite live region says `SHA copied`. Focus on the value shows the tooltip with the full value.

## Keyboard

Tab reaches the value (tooltip) and the copy button.

## Accessibility

The value's accessible name includes the 9 visible characters and the full value. Never truncate with an ellipsis; always 9 characters exactly.

## Content

Lowercase hex. Never round, never pad, never mix 7 and 9 characters.

## Do

- Use emphasis for the tip SHA in GO, push turns and unit headers.

## Don't

- Don't colour a hash to show match or mismatch; use the Fingerprint result column.

## What the consumer provides

`value` (full) · `kind` (label for screen readers, default SHA) · `copy` · `emphasis`.
