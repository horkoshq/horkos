# UnitPanel

The unit panel shows a unit's computed state with the reasons for it, then reviewers, findings and the conformance matrix.

## When to use

The Units view and the inspector (P4.5).

## Anatomy and sizes

Head: id, head SHA (Hash, emphasis), branch, title, state pill, reasons list ('Why this state'). Body: tabs (Review, Diff, Fingerprints, Timeline); Review holds the reviewers table (VerdictRow), findings (FindingRow) and ConformanceMatrix.

## Variants

Full (view) or compact (inspector).

## States

State and reasons come from the server; the panel never computes them. When the head moves, verdicts at older SHAs show as stale.

## Keyboard

Tabs as Tabs. Actions (Stop, Hold, Give GO) live in the push turn panel or the action bar, never in the header text.

## Accessibility

An article labelled by the title. Reasons are a list labelled 'Why this state'.

## Content

Reasons are short facts: '4 of 4 required reviewers passed at a3f9c21e0'.

## Do

- Always show why a unit is not ready.

## Don't

- Don't offer a manual state change. State is computed, never set.

## What the consumer provides

`unit` {id, sha, branch, title, state, reasons} · children.
