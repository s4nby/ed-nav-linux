# ED Surface Navigator (Linux)

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Linux-blue)](https://www.linux.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/s4nby/ed-nav-linux)](https://github.com/s4nby/ed-nav-linux/releases/latest)

A lightweight, always-on-top overlay for **Elite Dangerous** on Linux that guides you to any
surface location on a landable planet.

It reads your position and heading from the game's live `Status.json` file, computes
bearing and distance to a pair of coordinates you supply, and renders a minimal
compass needle — always above the game window, always click-through, never touching
game memory.

---

## Features

- **Compass needle** — rotates in real time, colour-coded by heading accuracy (blue / orange / red)
- **Distance readout** — switches between metres and kilometres automatically
- **Pitch guidance** — shows the required descent angle and whether to pull up or push down
- **Arrival detection** — pulsing circle replaces the needle when you're within 200 m; proximity ring at 15 m
- **Heading deadzone** — suppresses the needle when the target falls in the compass blind-spot so the reading is never misleading
- **Planet picker** — populated automatically from your FSS scan history, including across game sessions
- **3D globe preview** — drag to rotate, click to drop a coordinate marker directly on the planet surface
- **Smart paste** — paste `Lat: -22.45 / Lon: 137.88` strings from POI tools and both fields fill at once
- **Global hotkey** — `Ctrl+Shift+N` toggles the overlay without leaving the game
- **Auto-updater** — checks GitHub Releases 45 seconds after launch, downloads the update silently in the background, and prompts you to restart with a single click in the settings window title bar
- **Zero footprint** — read-only access to two local files; no telemetry

---

## Requirements

| | |
|---|---|
| **OS** | Linux (X11 or Wayland with XWayland) |
| **Python** | 3.11 or later (3.12 recommended) |
| **Game** | Elite Dangerous (running via Proton) |

---

## Installation (from source)

```bash
# 1. Clone the repository
git clone https://github.com/s4nby/ed-nav-linux.git
cd ed-nav-linux

# 2. Create a virtual environment (recommended)
python -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run
python main.py

# 5. Setup (Linux specific - creates a .desktop launcher)
python setup_linux.py
```

---

## Usage

### Setting a destination

1. Double-click the tray icon, or right-click it and choose **Open Settings**.
2. Select a planet from the **planet picker** (populated after an FSS scan), or type a body name manually.
3. Enter **Latitude** and **Longitude**, then click **Set Target**.

**Tip:** paste a coordinate string directly — the app understands formats like:

```
Lat: -22.45 / Lon: 137.88
-22.45, 137.88
```

Paste into the Latitude field; both values fill automatically.

### Moving or resizing the overlay

Right-click the tray icon and choose **Move Overlay**. The overlay gains a dashed
border and a drag handle. Grab the bottom-right corner to resize (aspect ratio is
locked). Click **Done Moving** in the settings window when finished.

### Keyboard shortcut

`Ctrl+Shift+N` toggles overlay visibility at any time, even while the game has focus.

---

## Status indicators

| Display | Meaning |
|---|---|
| Compass needle | Live tracking — arrow points toward destination |
| `XX° ▲ / ▼` | Pitch guidance — pull up or push down to hit the glide path |
| Pulsing ring (large) | Within 200 m — arrival zone |
| Pulsing dot (small) | Within 15 m — you are on-target |
| Three animated dots | App is running but no target is set |
| `APPROACH THE PLANET` | Target set but no GPS signal (in space or in menus) |

---

## Building the executable

```bash
pyinstaller build.spec
```

*Note: The project includes a Linux-specific `setup_linux.py` for desktop integration.*

---

## Privacy & safety

ED Surface Navigator is **read-only**. It:

- Reads only game files (Journal logs and Status.json) from the Steam Proton compatdata path.
- Does **not** access game memory, inject code, or modify any game file.
- Makes HTTPS requests to the GitHub Releases API (version check, then asset download if an update is found), deferred 45 seconds after launch; no data is sent.
- Is not affiliated with Frontier Developments plc.

Use is consistent with Frontier's player-tool policies for read-only journal access.

---

## Architecture

The source is split into single-responsibility modules:

| Module | Role |
|---|---|
| `main.py` | Entry point — wires all objects together |
| `constants.py` | All magic numbers, colours, timing, hotkey codes |
| `tracker.py` | Polls `Status.json`; all navigation maths (Haversine, bearing) |
| `journal.py` | Tails journal files; collects landable body names and radii |
| `overlay.py` | Click-through needle canvas, 30 FPS animation loop |
| `coord_window.py` | Settings window — input, planet picker, status display |
| `planet_preview.py` | Interactive 3D globe with orthographic projection |
| `tray.py` | System tray icon and context menu |
| `hotkey.py` | pynput global hotkey registration |
| `updater.py` | GitHub Releases version check, background download, and silent in-place update |

See [GEMINI.md](GEMINI.md) for the full data-flow diagram and architectural notes.

---

## Contributing

Bug reports and feature requests are welcome via [GitHub Issues](https://github.com/s4nby/ed-nav-linux/issues).

---

## License

[MIT](LICENSE) — do whatever you like, just keep the copyright notice.
