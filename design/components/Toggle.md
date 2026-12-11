# Toggle

A switch for settings that apply at once, with an On or Off word beside it; checkboxes for choices inside a form.

## When to use

App preferences (start hidden, notifications), live settings. Use a checkbox when the change waits for Save.

## Anatomy and sizes

32 by 18 px track, 12 px thumb · label and optional help · state word.

## Variants

Switch, Checkbox.

## States

On: accent fill and on-accent thumb. Off: sunken track and neutral thumb. Disabled: `bg-hover` with a subtle border.

## Keyboard

Space toggles.

## Accessibility

`role=switch` with `aria-checked`; the On or Off word repeats the state.

## Content

Label the thing, not the action: 'Notifications', not 'Turn on notifications'.

## Do

- Apply immediately and say so.

## Don't

- Don't use a switch for anything that needs the YAML diff first.

## What the consumer provides

`label` · `checked` · `disabled` · `help`.
