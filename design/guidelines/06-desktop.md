# Desktop and notifications

The Tauri app wraps the web app unchanged and adds three things: a tray icon with the needs-you state, native notifications, and app icons for Linux, macOS and Windows.

## App icons

- `assets/App icons/app-icon-1024.png` is the source for Linux and Windows: a graphite plate (`neutral-950`) with the mark in `neutral-25` and the seal in `cyan-400`. Generate every size with `tauri icon` (it takes a square PNG or SVG with transparency and writes the platform icons next to `tauri.conf.json`).
- `app-icon-macos-1024.png` follows the macOS grid: an 824 px plate with a 186 px corner radius inside a 1024 canvas, so the Dock shows it at the same visual size as system icons. Build `icon.icns` from this file and keep it in place of the one generated from the full-bleed source.
- Never put text on the app icon. The icon does not change with the name.

## Tray icon

| State | When | Look |
| --- | --- | --- |
| Idle | Nothing needs you | The mark |
| Needs you | One or more needs-you items | The mark with a magenta count badge, top right; `9+` above nine |
| Warning | Offline, engine signed out, or a guard rule loosened | The mark with an amber triangle, bottom right |

- macOS: template images (black with alpha), so the system tints them for light and dark menu bars. The count goes in the tray title next to the icon, since template images cannot carry colour. Set icon and template flag together (`setIconWithAsTemplate`) to avoid a flash.
- Windows and Linux: full colour, one set for light taskbars (`tray-*.png`) and one for dark (`tray-*-on-dark.png`), chosen from the OS theme. 16 and 32 px PNGs for every state.
- The tooltip spells the state: `Horkos: 3 items need you`. The tray menu: Open Horkos · Needs you (3) · Pause notifications for 1 hour · Quit.
- Never animate or blink the tray icon.

## Notifications

- One notification per new needs-you item, never per message. A repeat for the same item replaces the earlier one.
- Title: what is waiting, under 40 characters, using the vocabulary: `T-18 is ready for GO`, `u-139 stopped`, `RB-4 is ready to start`.
- Body: which item and who, under 100 characters: `2 units on main at a3f9c21e0. Every reviewer passed.`
- One action, `Open`, which focuses the app on the item. GO is never given from a notification.
- Never include secrets, file contents, prompts or full diffs. Never 'Click here'.
- Respect the OS do-not-disturb setting and the app's own Notifications preference (P4.12).
