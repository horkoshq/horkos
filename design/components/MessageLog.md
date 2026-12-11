# MessageLog

The room log: operator, agent, coordinator, builder, system and notice entries, newest at the bottom, never animated.

## When to use

The room and every thread.

## Anatomy and sizes

Day separators · entries on a 44 px avatar gutter. Agent: avatar, name (semibold), role word for non-agents, time, Markdown body, file chips, thread link. Operator: same plus the `bg-tinted-operator` band and the name in `actor-operator`. System: one quiet 12 px line with an icon. Notice: tinted box with tone icon and bold lead sentence. Consecutive messages from one actor group under the first.

## Variants

Notice tones: ready (ready for GO), danger (stop), attention (expired asks, loosened guard), info (engine events), go (GO given, pushed).

## States

Hover `bg-hover`. When scrolled up, new messages show a 'N new messages' jump button instead of moving the view.

## Keyboard

The log is focusable and scrolls with arrow keys. Each message's actions appear on focus within as well as hover.

## Accessibility

`role=log` with `aria-relevant=additions`: new messages are announced politely. The list inside is an ordered list. Time is a `time` element.

## Content

Agents write; the UI does not rewrite their text. System lines are lowercase fragments with the actor first: `backend pushed a3f9c21e0 to u-142`. Notice lead sentences end with a full stop.

## Do

- Render SHAs in messages as Hash.
- Group by actor within 5 minutes.

## Don't

- No entrance animation, typing effect or highlight flash.
- Don't colour an agent's name by state.

## What the consumer provides

`MessageLog`: `label` · `newCount` · `dayLabel` · Message children. `Message`: `kind` · `name` · `slot` · `time` · `files` · `thread` · `tone` · `icon` · `grouped` · `attach`.
