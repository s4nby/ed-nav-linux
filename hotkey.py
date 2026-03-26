# hotkey.py
# Registers a system-wide hotkey (Ctrl+Shift+N) for Linux.
#
# Uses pynput GlobalHotKeys listener in a daemon thread.
# Fires the `activated` signal on the Qt main thread.

import sys
from PySide6.QtCore    import Signal
from PySide6.QtWidgets import QWidget

class GlobalHotkey(QWidget):
    """Linux-specific global hotkey (Ctrl+Shift+N)."""

    activated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(0, 0)
        self._pynput_listener = None
        self._register()

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def _register(self) -> None:
        try:
            from pynput import keyboard as kb

            def _on_activate():
                # pynput fires from its own thread; emit is safe across
                # Qt threads (auto-connection queues delivery to main thread).
                self.activated.emit()

            self._pynput_listener = kb.GlobalHotKeys(
                {"<ctrl>+<shift>+n": _on_activate}
            )
            self._pynput_listener.daemon = True
            self._pynput_listener.start()
        except Exception:
            pass  # pynput not installed or X display unavailable

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def closeEvent(self, event):
        if self._pynput_listener is not None:
            try:
                self._pynput_listener.stop()
            except Exception:
                pass
        super().closeEvent(event)
