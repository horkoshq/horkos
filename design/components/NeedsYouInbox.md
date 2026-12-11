# NeedsYouInbox

The needs-you inbox lists everything waiting on the operator, oldest first, each with one action.

## When to use

Right column of the room, the Needs you view, and the source of the needs-you count and desktop notifications (P4.3, P4.12).

## Anatomy and sizes

Head (title, count in ready fill) · items: kind (icon and word: GO, Stop, Deferral, Runbook, Ask, Dream) · title link · meta (actor, age, SHA) · one action button.

## Variants

Kinds and tones: GO and Runbook (ready), Stop (danger), Deferral (attention), Ask and Dream (neutral).

## States

Empty: check icon and 'Nothing is waiting on you.' Count chip turns neutral at zero.

## Keyboard

Each item's title is a link and its action a button. The app adds J and K to move between items.

## Accessibility

A labelled section with a list. Kind is a word, not just a colour.

## Content

Titles say what and which: 'Push turn T-18 is ready for GO'. Actions are one verb: Review, Open, Decide.

## Do

- Every needs-you kind must appear here (P4.3 gate).

## Don't

- Don't put the GO button itself here; Review opens the turn.

## What the consumer provides

`items` [{id, kind, title, from, slot, fromKind, age, sha, action}] · `title`.
