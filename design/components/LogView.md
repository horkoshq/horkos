# LogView

Log and terminal output in monospace on the sunken ground, never animated, with follow and wrap toggles.

## When to use

Router logs, runbook step output, check runs, the terminal view (xterm uses the same `ansi-*` tokens).

## Anatomy and sizes

Header (icon, title, Follow, Wrap) · pre block in `log` style. Log lines: time in `text-tertiary`, a three-letter level tag (DBG, INF, WRN, ERR, OK) in its tone, message. Terminal lines: ANSI runs mapped to `ansi-*` tokens.

## Variants

Log (structured lines) or terminal (ANSI).

## States

Follow on: stays pinned to the newest line. Scrolling up turns Follow off. New lines append without fade or slide.

## Keyboard

Focusable region; arrow keys and Page Up/Down scroll. Toggles are buttons with `aria-pressed`.

## Accessibility

`role=log` so additions are announced politely. Every ANSI colour clears 4.5:1 on the terminal ground in every theme; ANSI black and white are remapped so no program can print unreadable text. Level tags are words, not colour.

## Content

Times as HH:MM:SS local. Never reformat a tool's output.

## Do

- Use the terminal variant for pasted runbook output.

## Don't

- Don't animate or typewrite output.
- Don't strip ANSI colours from tools; map them.

## What the consumer provides

`lines` · `title` · `follow` · `terminal`.
