# NotificationPreview

Native notifications follow one content rule: the title says what is waiting, the body says which item and who, and there is one action.

## When to use

Each new needs-you item raises exactly one notification (P4.12 gate).

## Anatomy and sizes

App name and icon · title · body · one action (Open).

## Variants

Per OS styling is native; this preview shows the content only.

## States

Grouped by item; a repeat for the same item replaces the earlier one.

## Keyboard

OS handled.

## Accessibility

OS handled. Text must stand alone without colour or icons.

## Content

Title under 40 characters: 'T-18 is ready for GO'. Body under 100: '2 units on main at a3f9c21e0. Every reviewer passed.' Never include secrets, file contents or full prompts. Never 'Click here'.

## Do

- Use the same words as the inbox item.

## Don't

- Don't notify for things that need no action.

## What the consumer provides

`title` · `body` · `action` · `time` · `os`.
