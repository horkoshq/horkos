# RunbookSteps

Runbook steps show each step's command, expected output and actual output; the run stops at the first mismatch.

## When to use

The Runbooks view (P4.6).

## Anatomy and sizes

Rail with a 28 px status dot per step · head: Step n, title, status word · command · Expected and Actual boxes side by side · stop reason · step actions.

## Variants

Step status: Matched (go), Mismatch (danger, solid dot), Running (info), Not run, Not run: stopped above.

## States

Mismatch outlines the Actual box in `danger-border` and labels it 'Does not match'.

## Keyboard

Step actions are buttons. The current or failed step has `aria-current=step`.

## Accessibility

The stop reason is an alert. Status is a word in every row.

## Content

Reason states the difference in numbers: 'The plan destroys 1 resource; the runbook expects 0.'

## Do

- Ask for credentials only at the step that needs them.

## Don't

- Don't let later steps run after a mismatch.

## What the consumer provides

`steps` [{title, command, status, expected, actual, reason, actions}].
