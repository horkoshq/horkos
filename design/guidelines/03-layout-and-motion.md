# Layout and motion

The room is a fixed frame of panels that fill the window; views scroll inside their panels, never the page.

## Grid and regions

- **Shell.** Sidebar `sidebar` (232 px) · main · optional inspector `inspector` (360 px). Top bar 44 px.
- **Room.** Threads 216 px · log (fills) · needs-you inbox 300 px.
- **Unit.** Unit panel (fills) · side column 400 px for the push turn and fingerprints.
- **Gutters.** `space-12` between panels inside a view, `space-16` view padding. Content widths: prose and Markdown max `prose` (720 px); forms max 560 px; dialogs `dialog-sm` (440) and `dialog-md` (600); palette 640.
- Align to the 4 px grid. Panels touch the frame edges; there is no outer page margin.

## Breakpoints and collapse

| Width | Token | What changes |
| --- | --- | --- |
| 1920 px and up | `bp-wide` | Content stops growing; extra width goes to the log and the board. |
| 1600 to 1919 px | `bp-desktop` | Everything docked: sidebar, main, inspector. |
| 1280 to 1599 px | `bp-laptop` | The design target. Sidebar expanded, inspector overlays on demand, room keeps three columns. |
| 960 to 1279 px | `bp-narrow` | Sidebar becomes the 48 px rail. Room drops the thread column into a menu; the inbox becomes a drawer opened by the Needs you button. |
| Below 960 px | | One panel at a time with a back control. The top bar keeps the room name, connection status and Needs you. |

Panels collapse in this order: thread list, inspector, needs-you inbox (to a drawer), sidebar (to the rail). The needs-you count and the GO controls never collapse.

## Motion

- **Durations.** `duration-fast` 90 ms (hover, press), `duration-base` 150 ms (state pills, toggles, tabs), `duration-panel` 200 ms (drawers, popovers), `duration-slow` 260 ms (dialogs, palette, toasts). Reduced motion sets all of them to 0.
- **Easing.** `ease-standard` for moves and colour, `ease-enter` for things appearing, `ease-exit` for things leaving (with `duration-fast`).
- **What animates.** A state change (pill colour and icon cross-fade), entering dialogs and drawers (fade and a 4 px rise), the lifted queue card (1 px lift and shadow), toggles.
- **What never animates.** The log, logs and terminal output, tables, numbers and counters, charts after first render, diffs, text of any kind. New items appear in place. No typewriter effects, no pulsing badges, no blinking tray icon.
- **Loading.** Spinners only on the control that is busy. Skeletons only for the first snapshot, never longer than 10 seconds.
