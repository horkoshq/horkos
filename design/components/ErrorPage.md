# ErrorPage

The error page says what happened, what to do next, and gives the technical detail to copy.

## When to use

The room server is unreachable, the config is invalid at start, an unknown route.

## Anatomy and sizes

Danger icon tile · title (`display`) · two short paragraphs · actions · collapsible technical detail with the error code.

## Variants

Unreachable, invalid config, not found.

## States

Retry shows loading, then returns here or to the room.

## Keyboard

Actions first in tab order after the title.

## Accessibility

`role=alert` on load; the title is the h1.

## Content

Title says what failed in plain words: 'Can't reach the room server'. Never 'Oops'.

## Do

- Include the exact command to fix it.

## Don't

- Don't blame the user.

## What the consumer provides

`title` · `code` · `detail` · `actions` · children.
