# FileChip

A file chip links to an attached or referenced file with its name and size.

## When to use

Attachments on messages, files in findings.

## Anatomy and sizes

16 px kind icon (file, code, diff, log) · name in mono (truncates) · size in secondary.

## Variants

Kinds: file, code, diff, log.

## States

Hover `bg-hover`; focus ring.

## Keyboard

It is a link: Enter opens the preview.

## Accessibility

Name and size are text.

## Content

Show the base name; the full path goes in the preview title.

## Do

- Show diff size as +added −removed.

## Don't

- Don't show raw byte counts.

## What the consumer provides

`name` · `size` · `kind` · `href`.
