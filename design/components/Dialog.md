# Dialog

The dialog shell: modal, titled, with a footer of actions; destructive confirms use the alertdialog role.

## When to use

Confirmations, short forms. Long tasks belong in a view.

## Anatomy and sizes

Scrim (`bg-canvas` at `opacity-scrim`) · raised panel, `radius-8`, `elevation-3` · head (optional tone icon, title, close) · body · footer (actions right, secondary info left).

## Variants

Sizes `dialog-sm` (440) and `dialog-md` (600). Tones: none, danger, ready, attention (border and icon).

## States

Enters over `duration-slow` with a fade and 4 px rise; leaves over `duration-fast`; instant with reduced motion.

## Keyboard

Focus moves in on open and is trapped; Escape closes; focus returns to the trigger.

## Accessibility

`aria-modal`, `aria-labelledby`, `aria-describedby`.

## Content

Title is the question or the act: 'Stop u-142?'. Buttons name the outcome: 'Keep running', 'Stop u-142'.

## Do

- Put the safe action first, on the left.

## Don't

- Don't stack dialogs.

## What the consumer provides

`title` · `children` · `footer` · `size` · `alert` · `icon` · `tone` · `onClose`.
