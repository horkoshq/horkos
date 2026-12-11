# GoDialog

The GO dialog confirms GO on one exact commit: the operator types the 9 characters of the tip SHA, and the confirm button names that SHA.

## When to use

The only way to give GO, from the push turn panel, the palette or a notification.

## Anatomy and sizes

Ready-toned head (target icon, 'Give GO on push turn T-18') · one-sentence consequence · facts: tip SHA (emphasis), units, review evidence · field 'Type a3f9c21e0 to confirm' (mono, large) · live help · footer: who GO is recorded as, Cancel (ghost), GO a3f9c21e0 (go, disabled until the SHA matches).

## Variants

One. Width `dialog-md`.

## States

Typing: help says 'The 9 characters shown above.' Match: the field gets a go border and help says 'Matches the tip SHA.' If the tip moves while open, the dialog closes and a danger banner says GO was not given.

## Keyboard

Opens with focus in the input, never on the confirm button. Enter confirms only when matched. Escape cancels. Focus returns to the Give GO… button.

## Accessibility

`role=dialog`, labelled and described. Match state is announced politely. Paste is allowed so people who cannot type long strings are not blocked.

## Content

Title: 'Give GO on push turn T-18'. Body: 'GO pushes exactly this commit. If the tip changes after you confirm, GO is void and the turn goes back to review.' Confirm: 'GO a3f9c21e0'.

## Do

- Show the reviewers' evidence beside the SHA.

## Don't

- No 'Don't ask again'.
- No default focus on GO.
- Never auto-fill the field.

## What the consumer provides

`turn` · `sha` · `units` · `operator`.
