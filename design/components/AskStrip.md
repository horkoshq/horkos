# AskStrip

The ask strip shows open asks between agents in one scrollable row above the log.

## When to use

Top of the room's centre column.

## Anatomy and sizes

Label with count · chips: from avatar → to avatar, what, ask state pill (small), due time.

## Variants

One style.

## States

Expired asks show the attention pill; answered asks leave the strip after one minute.

## Keyboard

Chips are links in tab order; the row scrolls with Shift and the wheel or by focus.

## Accessibility

A labelled region. Each chip has hidden text 'from X to Y'.

## Content

'What' is the ask's short title. Due as 'due 14:00' or 'was 10:00'.

## Do

- Order by due time.

## Don't

- Don't show more than one row; overflow scrolls.

## What the consumer provides

`asks` [{id, from, fromSlot, to, toSlot, what, state, due}].
