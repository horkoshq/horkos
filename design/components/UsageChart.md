# UsageChart

Usage and cost charts: stacked bars by agent per day in fixed series colours, one axis, a legend, hover values and a table view.

## When to use

Usage and cost reports (P5.8). Stat tiles sit above for the headline numbers.

## Anatomy and sizes

Head (title, legend, Table toggle) · plot: three gridlines, $ ticks, bars with 2 px surface gaps between segments and a rounded top, day labels · hover tooltip with every value.

## Variants

Bars for per-day totals and parts of a whole. Lines for one quantity over time. Never pie charts, dual axes or 3D.

## States

Hover a day for its tooltip. Table shows every value.

## Keyboard

Table toggle is a button with `aria-pressed`.

## Accessibility

Series colours `chart-1` to `chart-5` follow the entity in config order and never change with filters; the sixth series and later fold into Other (`chart-other`). Validated for colour-vision deficiency (worst adjacent ΔE 10.1) and 3:1 on the surface in both themes. Legend and table carry identity; the svg has a summary label.

## Content

Title says measure and split: 'Cost by agent'. Units in the axis ticks.

## Do

- Use the same colour for an agent in every chart.

## Don't

- Don't use state tones (go, danger, attention, ready, info) for series.

## What the consumer provides

`title` · `unit` · `days` · `series` [{name, values}] · `height` · `width`. `StatTile`: `label` · `value` · `unit` · `delta` · `deltaTone` · `period`.
