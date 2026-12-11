# Field

A field wires a label, a control, help text and an error together; inputs and selects share one look.

## When to use

Every form and settings page (P4.13).

## Anatomy and sizes

Label (12/16 semibold) with optional 'Optional' · control (`control-md` height, `border-control`, surface) · help (12 px secondary) · error (12 px semibold danger with an icon), below help.

## Variants

TextInput (sans or mono), Select (native select with a chevron), textarea.

## States

Hover `border-strong`; focus 2 px `focus-ring`; invalid 1.5 px `danger-border` plus the error text; disabled `bg-hover` with `text-disabled`.

## Keyboard

Native controls. Errors never steal focus while typing; on save, focus moves to the first invalid field.

## Accessibility

`aria-describedby` points at help and error; `aria-invalid` when invalid. Labels are always visible; placeholders are examples, not labels.

## Content

Errors say what is wrong and what to do: 'Must not be empty. Example: git push origin HEAD:main'.

## Do

- Validate on blur and on save.

## Don't

- Don't use red text without the icon and the words.

## What the consumer provides

`label` · `help` · `error` · `required` · `optional` · one control child.
