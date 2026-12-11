# Banner

A banner states a condition that persists until it changes: offline, engine signed out, guard loosened.

## When to use

Top of the room or a view.

## Anatomy and sizes

Tinted bar with tone border · icon · bold lead · one sentence · actions · optional dismiss.

## Variants

Tones info, attention, danger, go.

## States

Danger and attention banners cannot be dismissed while the condition holds.

## Keyboard

Actions in tab order.

## Accessibility

`role=alert` for danger and attention, `status` otherwise.

## Content

Lead is the condition, then what to do: 'Engine signed out. Agents are paused until you sign in again.'

## Do

- Name who changed a rule and until when.

## Don't

- Don't stack more than two banners; combine.

## What the consumer provides

`tone` · `title` · `actions` · `dismissible` · children.
