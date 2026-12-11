# ThreadNav

Thread navigation lists threads in groups (pinned, units, runbooks) with their state as an icon and unread counts.

## When to use

Left column of the room.

## Anatomy and sizes

Group title · rows: icon, name (truncates), state icon from StatePill with its label as hidden text, unread count chip.

## Variants

Groups come from thread tags in config.

## States

Unread: name in primary text, weight 650, count chip. Current: surface fill, `border-control` outline, `aria-current`.

## Keyboard

Links in tab order; the app adds Alt Up and Alt Down to move between threads.

## Accessibility

The state label is read even though only the icon shows. Unread count has an accessible label.

## Content

Thread names start with the item id: `u-142 Rate limits`.

## Do

- Keep pinned threads at the top.

## Don't

- Don't bold threads that have no unread messages.

## What the consumer provides

`groups` [{title, threads: [{id, name, icon, unread, state: [group, id]}]}] · `current`.
