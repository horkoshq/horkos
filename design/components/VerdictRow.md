# VerdictRow

A verdict row shows one reviewer's verdict and the exact SHA it applies to; a verdict at an older SHA is marked stale.

## When to use

Reviewers table in the unit panel.

## Anatomy and sizes

Reviewer (Actor) · verdict pill (Pass or Findings with count; In review when none) · SHA (Hash) · time.

## Variants

Current, stale (attention tint and 'Older SHA' with a warning icon), pending.

## States

Static; updates live.

## Keyboard

Row content only.

## Accessibility

Stale is a word plus an icon.

## Content

Never show a pass without its SHA.

## Do

- Sort required reviewers first.

## Don't

- Don't count a stale pass toward GO.

## What the consumer provides

`reviewer` · `slot` · `verdict` · `sha` · `currentSha` · `findings` · `time`.
