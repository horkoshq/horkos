# PushTurnPanel

The push turn panel shows the stack, its base and frozen tip, and the Hold and Give GO controls.

## When to use

The Push turns view and beside a ready unit (P4.5).

## Anatomy and sizes

Head (title, turn state) · facts (Base, Tip in emphasis, Push command) · stack, bottom first · actions: Hold (secondary), Give GO… (ready variant) · help line.

## Variants

States from the push turn vocabulary.

## States

Give GO… is enabled only at Ready. When disabled, the help line says why. After GO the panel shows GO with who and the SHA, and the actions disappear.

## Keyboard

Give GO… opens the GO dialog with focus in its input.

## Accessibility

The GO button is described by the help line.

## Content

Help: 'GO applies to the tip SHA only. You will type its 9 characters to confirm.'

## Do

- Show the exact push command.

## Don't

- Never give GO on one click.

## What the consumer provides

`turn` {id, state, base, baseRef, tip, push, units} · `onGo` · `onHold`.
