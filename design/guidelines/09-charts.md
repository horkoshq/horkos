# Charts

Usage and cost charts (P5.8) answer one question each, use one axis, and keep every agent the same colour everywhere.

## Form

- A total over days split by agent: stacked bars. One quantity over time: a line. A single headline number: a stat tile, not a chart. Comparison across agents for one period: horizontal bars sorted by value.
- Never pie or donut charts, dual y axes, 3D, or area charts of separate series.
- Start bar axes at zero. Three gridlines at most.

## Colour

- Series take `chart-1` to `chart-5` in config order of the agents and keep them when filters change: colour follows the entity, not its rank. The sixth series and later fold into Other (`chart-other`).
- Validated with the dataviz CVD checker: worst adjacent ΔE 10.1 (deutan), normal-vision ΔE 21.9, all five clear 3:1 on the surface in light and dark.
- State tones (go, danger, attention, ready, info) are never series colours. A budget alert line uses `attention-border` with a label.
- Sequential (heat or density): the cyan ramp, light to dark. Diverging: blue and orange around `neutral-300`.
- Text in charts uses text tokens (`chart-axis`, `text-primary`), never the series colour.

## Marks

- Bars 28 px wide at most, 2 px surface gaps between stacked segments, a 4 px rounded top on the top segment only, anchored to the baseline.
- Lines 2 px, markers 8 px only on hover. Gridlines `chart-grid`, baseline `border-control`.

## Interaction and access

- Hover shows a tooltip with every value for that x position. A Table toggle shows every value as a table.
- A legend for two or more series. The svg has a one-sentence summary as its label.
- Charts render once and do not animate on data refresh.
