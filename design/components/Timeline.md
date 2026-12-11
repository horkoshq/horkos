# Timeline

The timeline lists ledger events in order: who did what, to which SHA, and the state it produced.

## When to use

Unit and turn history, audit views, the inspector's history group.

## Anatomy and sizes

Rail with a 22 px dot per event (icon in the event's tone) · line: Actor, verb, optional state pill and Hash · time below.

## Variants

One style.

## States

Static. New events append at the end without animation.

## Keyboard

Read-only list.

## Accessibility

Ordered list labelled 'Ledger events'. The event text carries meaning; the dot tone repeats it.

## Content

Past tense verbs: pushed, gave, stopped, held, waived. The operator's GO always names the SHA.

## Do

- Show every GO, hold, stop and waiver.

## Don't

- Don't collapse operator actions behind 'show more'.

## What the consumer provides

`events` [{actor, slot, kind, text, state, sha, time, icon, tone}].
