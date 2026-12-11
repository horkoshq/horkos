# ConformanceMatrix

The conformance matrix crosses requirements with reviewers; each cell is a verdict mark with its word.

## When to use

Unit panel, review tab.

## Anatomy and sizes

Table: requirement row headers · reviewer columns · cells: icon and word (Pass, Findings, Pending, Deferred).

## Variants

One style.

## States

Deferred cells need the operator's approval (P2 scope rules).

## Keyboard

Table semantics.

## Accessibility

Every cell has text.

## Content

Requirement ids first: 'R-2 429 carries Retry-After'.

## Do

- Keep requirement order from the unit prompt.

## Don't

- Don't show empty cells; use Pending.

## What the consumer provides

`rows` [{req, cells}] · `reviewers`.
