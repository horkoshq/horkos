# TopBar

The top bar names where you are, shows whether the live connection is up, opens the palette and carries the needs-you count.

## When to use

Every view, 44 px tall.

## Anatomy and sizes

Project › room (h1) · connection status (icon + word) · spacer · search-or-command field (opens the palette) · Needs you button with count · theme button · operator avatar.

## Variants

Connection: Live (go), Reconnecting (attention), Offline (danger).

## States

Needs you with items: dashed ready outline and a ready-fill count. At zero: plain.

## Keyboard

`Ctrl K` opens the palette. The Needs you button opens the inbox.

## Accessibility

Connection status is a polite status region with words, not a dot.

## Content

Status words: Live, Reconnecting, Offline. Add 'since 12:04' when offline.

## Do

- Keep the needs-you button on screen at every width.

## Don't

- Don't show the connection as a coloured dot alone.

## What the consumer provides

`project` · `room` · `needsYou` · `connection` · `onPalette` · `onNeedsYou` · `operator`.
