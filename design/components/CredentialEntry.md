# CredentialEntry

Credential entry collects short-lived secrets for one runbook step and says plainly where they go and when they vanish.

## When to use

Runbook steps that need cloud or service credentials (P4.6).

## Anatomy and sizes

Attention head (key icon) · three facts (held in memory for N minutes; never written anywhere; only step N reads it) · ID field · secret field with show and hide · footer: Cancel, 'Use for this run'.

## Variants

Fields per provider.

## States

Secret hidden by default. After use, the step shows 'Credentials used' with no value.

## Keyboard

Standard form order. Show and hide is a labelled icon button.

## Accessibility

`autocomplete=off`, `spellcheck=false`. Facts are a list.

## Content

Never call it 'save'. The button says what happens: 'Use for this run'.

## Do

- Ask at the step that needs it, not before.

## Don't

- Don't echo any part of the secret, even masked lengths.

## What the consumer provides

`provider` · `ttl` · `step`.
