# QueueBoard

The queue board shows each agent's ordered queue and the master build order; cards move by drag or by keyboard, and every move is one ledger event.

## When to use

The Queue view (P4.4).

## Anatomy and sizes

Columns (master order first, with a stronger border) · column head: avatar or list icon, name, count · cards: grip, unit id, state pill, title. Proposal cards have a dashed attention border and Accept and Reject.

## Variants

Columns from config agents; master order always first.

## States

Lifted card: `bg-active`, 2 px focus-ring border, `elevation-2`, `opacity-drag`. Drop writes to the ledger; failure snaps back with a toast.

## Keyboard

Focus a card. Space lifts, Up and Down reorder, Left and Right move between columns, Space drops, Escape cancels. Instructions are attached with `aria-describedby`.

## Accessibility

Every lift, move and drop is announced in an assertive live region: '<id> moved to <column>, position 2 of 4.'

## Content

Cards show id and title only; details live in the unit panel.

## Do

- Keep drag and keyboard results identical.

## Don't

- Don't reorder on hover; only on drop.

## What the consumer provides

`columns` [{title, slot, master, cards: [{id, title, state, proposal}]}].
