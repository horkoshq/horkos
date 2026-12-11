# AppShell

The app shell frames every view: sidebar on the left, top bar above the main area, and an optional docked inspector on the right.

## When to use

Every web and desktop view. The desktop app wraps the same shell; it adds tray and notifications, not chrome.

## Anatomy and sizes

Grid: sidebar (`sidebar`, 232 px; rail 48 px) · top bar (44 px) · main (fills, scrolls inside its views) · inspector (`inspector`, 360 px). A skip link is the first focusable element.

## Variants

Expanded, rail (collapsed sidebar), with or without inspector.

## States

Below `bp-narrow` (960 px) the sidebar becomes the rail and panels show one at a time; below `bp-laptop` the inspector overlays; at `bp-desktop` and up the inspector docks.

## Keyboard

Skip link to main. F6 cycles sidebar, top bar, main, inspector in the app. `Ctrl K` opens the palette from anywhere.

## Accessibility

Landmarks: nav (sidebar), banner (top bar), main, complementary (inspector). One h1 per view: the room or view name in the top bar.

## Content

The top bar names the project and the room.

## Do

- Keep the needs-you count visible at every width.

## Don't

- Don't add a second navigation bar inside views.

## What the consumer provides

`sidebar` · `topbar` · `inspector` · `collapsed` · children.
