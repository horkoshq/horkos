# DangerDialog

The danger dialog guards loosening a guard rule and force overrides: type the rule name, give a reason for the ledger, then confirm.

## When to use

Loosening a guard or governance rule (P4.13-4), forcing an override, deleting room data.

## Anatomy and sizes

Danger head (shield icon) · danger callout naming what becomes possible · field 'Type the rule name <name>' · reason textarea (10 characters minimum) · footer: Cancel, danger confirm naming the act ('Loosen rule').

## Variants

Loosen rule, Override, Delete.

## States

Confirm disabled until the name matches exactly and the reason is long enough.

## Keyboard

Focus starts in the name field. Escape cancels.

## Accessibility

`role=alertdialog`. The callout is part of the description.

## Content

Say what changes for whom: 'Review agents will be able to run git push. Every agent sees this change in the room.' The reason goes to the ledger with the operator's name.

## Do

- Announce the change in the room as a notice.

## Don't

- Don't allow this from the palette directly.

## What the consumer provides

`title` · `rule` · `effect` · `confirmLabel`.
