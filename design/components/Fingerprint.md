# Fingerprint

The fingerprint block compares the five values recomputed at the current commit with the values that were reviewed, and names the rebase case.

## When to use

Unit panel (Fingerprints tab), the GO dialog's evidence, push turn details.

## Anatomy and sizes

Table: fingerprint name (H, Hn, patch-id, full-index, down.patch) · now (Hash with copy) · reviewed (Hash) · result (check Same or x Differs, with text). Below: the case callout (Clean rebase, Amended, Shifted, Content changed) with what it means for verdicts.

## Variants

Full (five rows) or short (H, Hn, patch-id) in side panels.

## States

Clean: go tone. Amended and shifted: attention. Content changed: danger, and the callout says every verdict is void.

## Keyboard

Table order; copy buttons are reachable.

## Accessibility

Result column uses icon and the words Same or Differs. Caption describes the comparison for screen readers.

## Content

Case labels are fixed: Clean rebase, Amended, Shifted, Content changed. Explain the effect on verdicts in one sentence.

## Do

- Show the case whenever the head moved after a review.

## Don't

- Don't hide a differing row in a collapsed section.

## What the consumer provides

`rows` [{name, now, reviewed}] · `rebase` (clean, amended, shifted, changed).
