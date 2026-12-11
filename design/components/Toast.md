# Toast

A toast confirms something that already happened, briefly, with an optional undo.

## When to use

Saved, recorded, copied in bulk. Never for errors that need action (use Banner) or for anything the operator must not miss (use the inbox).

## Anatomy and sizes

Raised, `elevation-2`, 380 px · tone icon · title and one line · optional action · dismiss.

## Variants

Tones go, info; danger only for a failed background action, with role alert.

## States

Stays 6 s, pauses on hover and focus, stacks bottom right, max three.

## Keyboard

Reachable with F6 to the toast region; Escape dismisses the focused toast.

## Accessibility

`role=status` (polite) or `alert` for danger.

## Content

Past tense facts: 'GO recorded for T-18'.

## Do

- Offer Undo when the action is reversible.

## Don't

- Don't toast GO failures; show a banner and keep the dialog open.

## What the consumer provides

`tone` · `title` · `action` · `onClose` · children.
