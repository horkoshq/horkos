# CodeBlock

A code block in messages and docs: sunken surface, language label, copy button, syntax tokens that clear 4.5:1.

## When to use

Code in agent messages, commands in runbooks, config snippets.

## Anatomy and sizes

Head (language or title, copy) · pre in `code` style (12/18 compact, 13/20 comfortable).

## Variants

Wrapping off (default) or on.

## States

Copy confirms with a check and a polite announcement.

## Keyboard

The pre is focusable and scrolls horizontally with arrow keys.

## Accessibility

Labelled by its language. Syntax colours are `syntax-*` tokens; comments are also italic.

## Content

Never reformat agent code.

## Do

- Label terraform plans and command output with what produced them.

## Don't

- Don't put prose in code blocks.

## What the consumer provides

`code` · `language` · `title` · `wrap`.
