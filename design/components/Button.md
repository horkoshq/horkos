# Button

Buttons trigger actions; the variant says how much is at stake, and the label says exactly what happens.

## When to use

Primary: the one main action of a view or dialog (Save changes). Secondary: everything else. Ghost: low-emphasis actions in toolbars and footers. Danger: destructive or stopping actions. Go: only the final confirm inside the GO dialog. Ready: only the button that opens the GO dialog.

## Anatomy and sizes

Optional leading icon (16 px; 14 px small) · label in 13 px weight 650. Heights: small 24 px, medium 28 px, large 32 px compact; 28, 32, 40 px comfortable. Inline padding 8, 12, 16 px. `radius-4`.

## Variants

primary · secondary · ghost · danger · go · ready; sizes sm, md, lg. Icon-only buttons use IconButton.

## States

Default, hover (`*-fill-hover` or `bg-hover`), active (`*-fill-active` or `bg-active`), focus (2 px `focus-ring` with 2 px offset), disabled (`bg-hover` with `text-disabled`; not focusable), loading (`aria-busy`, spinner replaces the icon, label stays).

## Keyboard

Enter and Space activate. Disabled buttons are skipped. Never trap focus on a loading button.

## Accessibility

Disabled buttons that block a risky action must say why next to them (see PushTurnPanel's help line). Minimum target 24 by 24 px.

## Content

Verb first, sentence case, the object named when it matters: `Stop u-142`, `Give GO…`, `GO a3f9c21e0`. An ellipsis means a dialog follows. No 'OK', 'Yes', 'Submit'.

## Do

- One primary per view.
- Name the SHA on the GO confirm button.

## Don't

- Don't use go or ready outside the GO flow.
- Don't put a destructive action in the primary style.

## What the consumer provides

`variant` · `size` · `icon` · `iconAfter` · `loading` · `disabled` · native button props.
