# GEMINI.md

This file provides guidance to Gemini CLI when working with code in this repository.

## What this project is

ED Surface Navigator is a Linux desktop overlay for Elite Dangerous. It renders a compass needle pointing toward a player-defined surface target (lat/lon), reads game state from `Status.json` and journal files, and lives in the system tray. Built with PySide6.

## Commands

**Run from source:**
```bash
python main.py
```

**Install dependencies:**
```bash
pip install -r requirements.txt
```

**Setup (Linux specific):**
```bash
python setup_linux.py
```

There are no automated tests.

## Architecture

**Entry point:** `main.py` — creates all objects and wires signals together. The object graph is documented at the top of that file.

**Module responsibilities:**

| Module | Role |
|---|---|
| `constants.py` | All magic numbers, paths, colors, timing |
| `tracker.py` | Polls `Status.json` every 100ms in a background thread. Exposes `NavResult` via `get_nav()`. Contains all navigation math (Haversine, bearing, relative bearing). |
| `journal.py` | Tails the latest `Journal.*.log` file in a background thread. Collects landable body names + radii from `Scan` events. Handles cross-session backfill. |
| `overlay.py` | Always-on-top, click-through needle canvas. Uses Xlib for click-through on Linux. |
| `coord_window.py` | Settings/input window. Accepts lat/lon manually or via smart paste. Shows body picker from journal data. |
| `tray.py` | System tray icon with context menu. |
| `hotkey.py` | Registers `Ctrl+Shift+N` as a global hotkey via `pynput`. |
| `updater.py` | Checks GitHub Releases API for newer versions. |

**Data flow:**
1. `GameTracker` polls `Status.json` → stores `PlayerState` under lock
2. `JournalWatcher` tails journal → stores `LandableBody` list under lock
3. `QTimer` fires every 100ms → calls `tracker.get_nav()` → pushes `NavResult` to `OverlayWindow` and `CoordWindow`
4. `OverlayCanvas` renders at 30 FPS independent of the nav timer

**State persistence:** `QSettings("ED-Navigator", "Overlay")` stores the last known star system and bookmarks across sessions.

**Version:** Stored in `constants.py` as `VERSION`.

## Linux-specific details

- Click-through overlay uses `python-xlib` to set `_NET_WM_WINDOW_TYPE_DOCK` or `shape_combine_rectangles`.
- Global hotkey uses `pynput.keyboard.GlobalHotKeys`.
- Game files usually live at `~/.steam/steam/steamapps/compatdata/359320/pfx/drive_c/users/steamuser/Saved Games/Frontier Developments/Elite Dangerous/` (Proton).
- `constants.py` includes logic to auto-detect this path.
