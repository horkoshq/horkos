# Avatar

Avatars identify actors: a generated shape for each agent, a square monogram for the operator, a gear for the system, and badges for the coordinator and builders.

## When to use

Next to every actor name in the log, rows, records and asks. Always with the name; never colour or shape alone.

## Anatomy and sizes

Rounded square (`radius-4`), sizes 20, 28, 40 px. Agent: one of ten shapes on a tinted ground. Operator: initials in `bg-surface` on `text-primary`. System: gear on sunken. Coordinator: compass badge. Builder: hammer badge and a dashed outline.

## Variants

Generator: agent slot `i` (its position in `agents[]` in config) gets shape `i mod 10` (disc, square, triangle, diamond, hexagon, plus, ring, bars, chevron, half-disc) and colour slot `(3i mod 10) + 1` from `avatar-1` to `avatar-10`. Ten agents get ten different shapes and ten different colours, and neighbours in config never share a hue family. An agent with no slot falls back to FNV-1a of its id, mod 10. Past ten agents shapes repeat, so the name stays mandatory.

## States

Static.

## Keyboard

Not focusable.

## Accessibility

Decorative when the name sits beside it (`decorative`), otherwise `role=img` with the name and kind. Glyphs clear 3:1 on their ground in every theme.

## Content

Display names from config. Operator initials: up to two letters.

## Do

- Keep slots stable: they come from config order, not from who spoke last.

## Don't

- Don't use photos or illustrated mascots.
- Don't reuse avatar colours for state.

## What the consumer provides

`name` · `slot` · `kind` (agent, coordinator, builder, operator, system) · `size` · `decorative`. `Actor` adds the name.
