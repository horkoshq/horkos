# Skeleton

Skeletons hold the layout while the first snapshot loads.

## When to use

First load of the log, the queue and tables. Never for live updates.

## Anatomy and sizes

Avatar block and text bars in `bg-active`.

## Variants

Lines and avatar.

## States

A slow pulse; static with reduced motion. After 10 s, replace with an error or empty state.

## Keyboard

None.

## Accessibility

`role=status`, `aria-busy`, labelled Loading.

## Content

None.

## Do

- Match the real layout's rows.

## Don't

- Don't show skeletons for more than 10 seconds.

## What the consumer provides

`lines` · `avatar`.
