# TrayIcon

The tray icon shows three states: idle, needs-you with a count badge, and warning; macOS uses template images.

## When to use

The desktop app's tray or menu bar (P4.12).

## Anatomy and sizes

The 16-unit pixel-fit mark. Needs you: a ready badge (magenta) with the count, cut out of the mark. Warning: an amber triangle with an exclamation mark. Template: black with alpha, seal in the ink, badge as a plain dot.

## Variants

macOS template (system tints it for light and dark bars; the count goes in the menu bar title next to it), light taskbar, dark taskbar (Windows, Linux).

## States

Idle: nothing needs you. Needs you: 1 to 9, then '9+'. Warning: offline, engine signed out, or guard loosened.

## Keyboard

The tray menu lists: Open Horkos, Needs you (n), Pause notifications, Quit.

## Accessibility

The tooltip and accessible name spell the state: 'Horkos: 3 items need you'.

## Content

Tooltip text is the accessible name.

## Do

- Ship 16 and 32 px PNGs for each state and ground.

## Don't

- Don't animate or blink the tray icon.

## What the consumer provides

`state` · `count` · `size` · `ground` · `template`.
