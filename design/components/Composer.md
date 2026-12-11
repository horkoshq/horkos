# Composer

The composer writes to a thread: pick the thread, type Markdown, mention agents with @, attach files, send.

## When to use

Bottom of the room and of every thread.

## Anatomy and sizes

'To thread' selector · text area (2 lines, grows to 10) · toolbar: attach, mention, key hint, Send (primary, small). Mention list floats above with avatar, name and role.

## Variants

Main room or thread. Disabled when the operator is offline from the room.

## States

Focus outlines the whole box with `focus-ring`. Send disabled while empty. Mention list: active option uses `bg-selected` and an accent outline.

## Keyboard

Enter sends, Shift Enter adds a line. In the mention list: Up and Down move, Enter or Tab inserts, Escape closes.

## Accessibility

Text area labelled with the thread name; the mention list is a listbox referenced by `aria-controls` and `aria-activedescendant` while open.

## Content

Placeholder: 'Write to the room. @ to mention an agent.' A mention wakes exactly that agent (P4.2 gate).

## Do

- Show which thread you are writing to, always.

## Don't

- Don't send on Ctrl Enter only; Enter is the default.

## What the consumer provides

`agents` [{name, slot, kind, role}] · `thread` · `initial` · `disabled`.
