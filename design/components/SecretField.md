# SecretField

A secret field shows only whether a secret is set or missing and where it lives; the value is never displayed.

## When to use

API keys and tokens in settings (P4.13-3).

## Anatomy and sizes

Status (key icon Set with source, or Missing in attention) · env var name · Replace… or Add… · Remove · help line.

## Variants

Set, missing, editing (password input and Save to keychain).

## States

Saving writes to the OS keychain; the field returns to Set.

## Keyboard

Buttons and one input.

## Accessibility

A labelled group; status is text.

## Content

Help: 'Stored in the OS keychain. Never written to horkos.yaml or the ledger.'

## Do

- Show the environment variable that overrides it.

## Don't

- Never show masked dots for a stored value; there is nothing to show.

## What the consumer provides

`label` · `set` · `source` · `envVar` · `help`.
