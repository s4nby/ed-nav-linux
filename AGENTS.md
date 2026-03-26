# AGENTS.md

This file provides architectural context for AI agents working on this project.

## Project Essence
ED Surface Navigator is a Linux desktop overlay for Elite Dangerous. It renders a compass needle pointing toward a player-defined surface target (lat/lon), reads game state from `Status.json` and journal files, and lives in the system tray. Built with PySide6.

## Core Mandates
1. **No External Assets**: All UI elements (icons, needles, planet previews) MUST be rendered procedurally using `QPainter` or `QtDataVisualization`.
2. **Performance**: Polling and math happen in background threads. The overlay renders at 30 FPS.
3. **Accuracy**: Use Haversine and Bearing math. Always account for planet radius (default 6371km, but read from Journal if available).

## Architecture Map

| Module | Responsibility |
|---|---|
| `main.py` | Entry point. Owns the object graph. Wires signals. |
| `constants.py` | Source of truth for paths, colors, and timing. |
| `tracker.py` | Background polling of `Status.json`. Math engine. |
| `journal.py` | Background tailing of journal files. Body data store. |
| `overlay.py` | Always-on-top, click-through (X11/Wayland) needle canvas. |
| `coord_window.py` | Input/Settings window. 3D planet preview. |
| `tray.py` | System tray icon and context menu. |
| `hotkey.py` | Global `Ctrl+Shift+N` listener via `pynput`. |
| `updater.py` | GitHub Releases API checker. |

## Data Flow
- `GameTracker` (thread) -> `NavResult` -> `main.py` (signal) -> `OverlayWindow` & `CoordWindow`.
- `JournalWatcher` (thread) -> `LandableBody` list -> `main.py` (signal) -> `CoordWindow`.

## Implementation Details
- **Click-through**: Implemented in `overlay.py` using `Xlib` for Linux.
- **Always-on-top**: Uses `Qt.WindowType.WindowStaysOnTopHint`.
- **Game Detection**: Uses `Status.json` file freshness (updated every 1s by ED).
