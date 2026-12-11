# CommandPalette

The command palette reaches every view, unit, turn and action by keyboard: a modal combobox over a grouped listbox.

## When to use

Ctrl K (Cmd K on macOS) from anywhere. Every view and every operator action must be listed here (P4.9).

## Anatomy and sizes

Input row (search icon, field, Esc hint) · grouped results (Go to, Actions, Units, Turns) with icon, label, hint, shortcut · footer with key hints. Width `palette` (640 px), `radius-8`, `elevation-3`.

## Variants

Modal (app) or inline (previews, docs).

## States

Active option: `bg-selected` plus a 1.5 px `accent-border` outline. Empty: 'No command or item matches "x".'

## Keyboard

Up and Down move, Enter opens, Escape closes and returns focus to where it was. Typing filters. Destructive actions in the palette open their dialog; they never act directly.

## Accessibility

Input `role=combobox` with `aria-activedescendant`; results `role=listbox`; options `role=option`.

## Content

Actions start with a verb (Hold push turn T-18). Items show their state as a hint word.

## Do

- Match on unit ids and SHA prefixes.

## Don't

- Don't let the palette give GO; it opens the GO dialog.

## What the consumer provides

`items` [{group, label, icon, hint, shortcut}] · `open` · `onClose` · `inline`.
