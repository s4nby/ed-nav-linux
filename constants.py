# constants.py
# All configuration values for ED Surface Navigator (Linux Version).

import os
import sys

# ---------------------------------------------------------------------------
# Platform (Always Linux for this version)
# ---------------------------------------------------------------------------
IS_WINDOWS = False

# ---------------------------------------------------------------------------
# App version & update feed
# ---------------------------------------------------------------------------
VERSION     = "1.7.0"
GITHUB_REPO = "s4nby/ed-nav-linux"

# ---------------------------------------------------------------------------
# File paths
# ---------------------------------------------------------------------------

def _find_journal_dir() -> str:
    """Return the Elite Dangerous journal directory for Linux.

    Looks for the Steam Proton compat-data path (App ID 359320), or
    honours the ED_JOURNAL_DIR environment variable as an override.
    """
    # Allow the user to override via environment variable
    override = os.environ.get("ED_JOURNAL_DIR")
    if override:
        return override

    # Elite Dangerous App ID under Steam Proton
    _PROTON_SUFFIX = os.path.join(
        "steamapps", "compatdata", "359320", "pfx",
        "drive_c", "users", "steamuser",
        "Saved Games", "Frontier Developments", "Elite Dangerous",
    )
    _home = os.path.expanduser("~")
    _steam_roots = [
        os.path.join(_home, ".steam", "steam"),
        os.path.join(_home, ".local", "share", "Steam"),
        os.path.join(_home, "snap", "steam", "common", ".local", "share", "Steam"),
    ]
    for root in _steam_roots:
        candidate = os.path.join(root, _PROTON_SUFFIX)
        if os.path.isdir(candidate):
            return candidate
    # Default (directory may not exist yet)
    return os.path.join(_steam_roots[0], _PROTON_SUFFIX)


JOURNAL_DIR      = _find_journal_dir()
STATUS_JSON_PATH = os.path.join(JOURNAL_DIR, "Status.json")

# ---------------------------------------------------------------------------
# Polling
# ---------------------------------------------------------------------------
POLL_INTERVAL_MS        = 100   # Status.json polling interval (milliseconds)
STATUS_STALE_THRESHOLD_S = 10   # seconds before Status.json is considered stale (game not running)

# ---------------------------------------------------------------------------
# Window geometry
# ---------------------------------------------------------------------------
WINDOW_WIDTH  = 110
WINDOW_HEIGHT = 80

# ---------------------------------------------------------------------------
# Colours (Elite Dangerous orange palette)
# ---------------------------------------------------------------------------
COLOR_ORANGE     = "#FF6B00"
COLOR_ERROR      = "#FF3300"

# ---------------------------------------------------------------------------
# Opacity / alpha (0–255)
# ---------------------------------------------------------------------------
NEEDLE_ALPHA      = 230   # forward triangle
NEEDLE_TAIL_ALPHA = 70    # rear triangle
TEXT_ALPHA        = 210

# ---------------------------------------------------------------------------
# Needle geometry (pixels)
# ---------------------------------------------------------------------------
NEEDLE_LENGTH    = 24    # centre → tip
NEEDLE_TAIL      = 8     # centre → tail tip
NEEDLE_HALF_W    = 6     # half-width at the base

# ---------------------------------------------------------------------------
# Animation
# ---------------------------------------------------------------------------
RENDER_FPS           = 30
RENDER_INTERVAL_MS   = 1000 // RENDER_FPS   # ~33 ms
PULSE_SPEED          = 0.08                 # arrival pulse (radians/frame)

# ---------------------------------------------------------------------------
# Arrival threshold
# ---------------------------------------------------------------------------
ARRIVAL_DISTANCE_M   = 200   # metres — glowing circle + distance label
PROXIMITY_DISTANCE_M = 15    # metres — glowing circle only (no needle/distance)
PROXIMITY_EXIT_M     = 20    # metres — hysteresis: exit proximity state above this

# ---------------------------------------------------------------------------
# Orbital-zone activation threshold
# ---------------------------------------------------------------------------
# Orbital zone boundary ≈ 2 × planet_radius altitude above surface
# (orbit at 3× radius from centre = 2× from surface).
# Needle initialises this far before entering the orbital zone.
ORBITAL_ZONE_NEEDLE_M = 7_000_000  # 7,000 km — navigation needle + distance activates

# ---------------------------------------------------------------------------
# Planet default radius (metres)
# ---------------------------------------------------------------------------
DEFAULT_PLANET_RADIUS_M = 3_000_000

# ---------------------------------------------------------------------------
# Font
# ---------------------------------------------------------------------------
FONT_FAMILY      = "Courier New"
FONT_SIZE_DIST   = 10    # distance readout below needle

# ---------------------------------------------------------------------------
# Global hotkey (Ctrl+Shift+N)
# ---------------------------------------------------------------------------
# pynput handles global hotkeys on Linux.
