# overlay.py
# Compass-needle overlay (OverlayWindow) and inclination overlay
# (InclinationOverlay) for surface navigation in Elite Dangerous.
#
# OverlayWindow:      always-on-top, click-through needle canvas + distance.
# InclinationOverlay: independent click-through chevron pitch-correction cue.
#
# The navigation target (lat/lon/radius/body/system) is locked inside
# GameTracker the moment the player confirms a destination; the journal file
# only feeds system-mismatch warnings and UI helpers after that point —
# it never alters the stored target.

import math
import sys
from typing import Optional

from PySide6.QtCore    import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui     import (QColor, QPainter, QPen, QBrush, QFont,
                              QPainterPath)
from PySide6.QtWidgets import QWidget, QApplication

from constants import (
    WINDOW_WIDTH, WINDOW_HEIGHT,
    NEEDLE_LENGTH, NEEDLE_TAIL, NEEDLE_HALF_W,
    NEEDLE_ALPHA, TEXT_ALPHA,
    COLOR_ORANGE, COLOR_ERROR,
    FONT_FAMILY, FONT_SIZE_DIST,
    RENDER_INTERVAL_MS,
    PULSE_SPEED,
    ARRIVAL_DISTANCE_M,
    PROXIMITY_DISTANCE_M, PROXIMITY_EXIT_M,
    ORBITAL_ZONE_NEEDLE_M,
    DEFAULT_PLANET_RADIUS_M,
)

from tracker import NavResult, shortest_arc

# Needle color thresholds (bearing error in degrees)
_BEARING_BLUE_THRESH   = 10.0   # ≤ 10° off → blue (on track)
_BEARING_ORANGE_THRESH = 45.0   # ≤ 45° off → orange (slightly off)
# > 45° → red
_COLOR_BLUE = "#4499FF"

_SPEED_SCALE_MAX = 80.0    # m/s at which the tail reaches maximum elongation
_NEEDLE_SCALE    = 1.15    # needle geometry multiplier (slightly larger than base)

# Spring-damper parameters for needle rotation
_NEEDLE_OMEGA = 6.0   # 1/s
_NEEDLE_ZETA  = 0.9
_NEEDLE_DT    = RENDER_INTERVAL_MS / 1000.0   # seconds per frame (≈ 0.0333 s)

# Heading deadzone — forbidden relative-bearing ranges
_DZ_GLOBAL_LOW    = 270.0
_DZ_GLOBAL_HIGH   = 300.0
_DZ_CASPIAN_LOW   = 270.0
_DZ_CASPIAN_HIGH  = 285.0
_DZ_CASPIAN_NAME  = "caspian explorer"
_DZ_HYSTERESIS    = 5.0

# Aspect ratio
_ASPECT = WINDOW_HEIGHT / WINDOW_WIDTH   # ~0.727

# Resize grip size (px)
_RESIZE_GRIP = 14


class OverlayCanvas(QWidget):
    """Animated needle canvas."""

    def __init__(self, parent: QWidget = None):
        super().__init__(parent)
        self.setMouseTracking(True)

        self._display_angle:    float = 0.0
        self._angular_velocity: float = 0.0
        self._speed_scale:      float = 1.0
        self._pulse_phase:   float = 0.0
        self._idle_phase:    float = 0.0
        self._last_target_epoch: int = 0
        self._pending_approach: bool = False

        self._gps_lost_frames: int = 0
        self._last_valid_distance_m:  Optional[float] = None
        self._last_valid_rel_bearing: Optional[float] = None

        self._nav:        NavResult = NavResult()
        self._has_target: bool      = False

        self._proximity_active: bool = False
        self._in_deadzone:   bool = False
        self._vehicle_name:  str  = ""

        self._move_mode:    bool             = False
        self._drag_start:   Optional[QPoint] = None
        self._resize_start: Optional[QPoint] = None
        self._initial_size: tuple[int, int]  = (0, 0)
        self._hidden:       bool             = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(RENDER_INTERVAL_MS)

    def update_nav(self, nav: NavResult, has_target: bool) -> None:
        self._nav          = nav
        self._has_target   = has_target
        self._vehicle_name = (nav.vehicle_name or "").strip().lower()

    def set_move_mode(self, active: bool) -> None:
        self._move_mode    = active
        self._drag_start   = None
        self._resize_start = None
        self.update()

    def set_hidden(self, hidden: bool) -> None:
        self._hidden = hidden
        self.update()

    def _scale(self) -> float:
        return self.width() / WINDOW_WIDTH

    def _cx(self) -> int:
        return self.width() // 2

    def _cy(self) -> int:
        return self.height() // 2 - int(6 * self._scale())

    def _needle_cx(self) -> float:
        return float(self._cx())

    def _in_resize_grip(self, pos) -> bool:
        return (pos.x() >= self.width()  - _RESIZE_GRIP
                and pos.y() >= self.height() - _RESIZE_GRIP)

    def mousePressEvent(self, event):
        if self._move_mode and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._in_resize_grip(pos):
                self._resize_start = event.globalPosition().toPoint()
                self._initial_size = (self.window().width(), self.window().height())
                return
            if 3 <= pos.x() <= self.width() - 3 and 3 <= pos.y() <= self.height() - 3:
                wh = self.window().windowHandle()
                if wh and wh.startSystemMove():
                    return
                self._drag_start = event.globalPosition().toPoint()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._move_mode:
            pos = event.position()
            if not (self._drag_start or self._resize_start):
                if self._in_resize_grip(pos):
                    self.setCursor(Qt.CursorShape.SizeFDiagCursor)
                else:
                    self.setCursor(Qt.CursorShape.SizeAllCursor)

            if self._resize_start is not None:
                delta = event.globalPosition().toPoint() - self._resize_start
                new_w = max(WINDOW_WIDTH, self._initial_size[0] + delta.x())
                new_h = round(new_w * _ASPECT)
                self.window().resize(new_w, new_h)
                return

            if self._drag_start is not None:
                delta = event.globalPosition().toPoint() - self._drag_start
                win   = self.window()
                win.move(win.pos() + delta)
                self._drag_start = event.globalPosition().toPoint()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._move_mode and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start   = None
            self._resize_start = None
            return
        super().mouseReleaseEvent(event)

    def _tick(self) -> None:
        nav = self._nav
        dist = nav.distance_m
        if nav.has_lat_long and dist is not None:
            if dist < PROXIMITY_DISTANCE_M:
                self._proximity_active = True
            elif self._proximity_active and dist > PROXIMITY_EXIT_M:
                self._proximity_active = False
        else:
            self._proximity_active = False

        if nav.relative_bearing is not None and not self._proximity_active:
            rb = nav.relative_bearing
            if self._vehicle_name == _DZ_CASPIAN_NAME:
                dz_low, dz_high = _DZ_CASPIAN_LOW, _DZ_CASPIAN_HIGH
            else:
                dz_low, dz_high = _DZ_GLOBAL_LOW, _DZ_GLOBAL_HIGH
            in_zone = dz_low <= rb <= dz_high
            if in_zone:
                self._in_deadzone = True
            elif self._in_deadzone:
                if rb < dz_low - _DZ_HYSTERESIS or rb > dz_high + _DZ_HYSTERESIS:
                    self._in_deadzone = False
        else:
            self._in_deadzone = False

        if nav.target_epoch != self._last_target_epoch:
            self._pending_approach       = True
            self._last_valid_distance_m  = None
            self._last_valid_rel_bearing = None

        if (nav.relative_bearing is not None
                and not self._proximity_active
                and not self._in_deadzone
                and not nav.body_mismatch):
            if nav.target_epoch != self._last_target_epoch:
                self._display_angle     = nav.relative_bearing
                self._angular_velocity  = 0.0
                self._last_target_epoch = nav.target_epoch
            else:
                err   = shortest_arc(self._display_angle, nav.relative_bearing)
                accel = (_NEEDLE_OMEGA ** 2 * err
                         - 2.0 * _NEEDLE_ZETA * _NEEDLE_OMEGA * self._angular_velocity)
                self._angular_velocity  += accel * _NEEDLE_DT
                self._display_angle      = (self._display_angle
                                            + self._angular_velocity * _NEEDLE_DT) % 360.0
        else:
            self._angular_velocity = 0.0

        if (nav.has_lat_long and not nav.body_mismatch
                and not nav.system_mismatch and nav.relative_bearing is not None):
            self._pending_approach = False

        if nav.has_lat_long and not nav.body_mismatch and not nav.system_mismatch:
            if nav.distance_m is not None:
                self._last_valid_distance_m = nav.distance_m
            if nav.relative_bearing is not None:
                self._last_valid_rel_bearing = nav.relative_bearing

        spd = nav.speed_ms or 0.0
        self._speed_scale = 1.0 + min(1.0, spd / _SPEED_SCALE_MAX) * 0.55

        if self._proximity_active or nav.arrived:
            self._pulse_phase += PULSE_SPEED
        if not self._has_target and not self._proximity_active:
            self._idle_phase += 0.2094
        self.update()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        if self._hidden:
            p.end()
            return

        if self._move_mode:
            self._draw_move_mode(p)
            p.end()
            return

        nav = self._nav
        if not self._has_target and not nav.arrived:
            self._draw_idle(p)
            p.end()
            return

        if nav.system_mismatch:
            self._draw_wrong_system(p)
            p.end()
            return

        if self._pending_approach:
            self._gps_lost_frames = 0
            self._draw_approach_planet(p)
            p.end()
            return

        if not nav.has_lat_long:
            self._gps_lost_frames += 1
            close_range = (self._last_valid_distance_m or float("inf")) < ARRIVAL_DISTANCE_M
            grace_limit = 5 if close_range else 30
            if self._gps_lost_frames < grace_limit:
                if self._has_target and self._last_valid_distance_m is not None:
                    needle_color = self._bearing_color(self._last_valid_rel_bearing)
                    self._draw_needle(p, self._display_angle, needle_color)
                    self._draw_distance(p, self._last_valid_distance_m)
                p.end()
                return
            self._draw_approach_planet(p)
            p.end()
            return
        else:
            self._gps_lost_frames = 0

        if nav.body_mismatch:
            self._draw_wrong_body(p)
            p.end()
            return

        if nav.altitude_m is not None:
            planet_radius = nav.planet_radius_m or DEFAULT_PLANET_RADIUS_M
            orbital_zone_alt = 2.0 * planet_radius
            if nav.altitude_m > orbital_zone_alt + ORBITAL_ZONE_NEEDLE_M:
                self._draw_approach_planet(p)
                p.end()
                return

        if self._proximity_active:
            self._draw_arrived(p, None)
        elif nav.arrived:
            self._draw_arrived(p, nav.distance_m)
        elif self._in_deadzone:
            self._draw_distance(p, nav.distance_m)
        else:
            needle_color = self._bearing_color(nav.relative_bearing)
            self._draw_needle(p, self._display_angle, needle_color)
            self._draw_distance(p, nav.distance_m)
        p.end()

    def _bearing_color(self, rel_bearing: Optional[float]) -> QColor:
        if rel_bearing is None:
            return QColor(COLOR_ORANGE)
        error = min(rel_bearing, 360.0 - rel_bearing)
        if error <= _BEARING_BLUE_THRESH:
            return QColor(_COLOR_BLUE)
        elif error <= _BEARING_ORANGE_THRESH:
            return QColor(COLOR_ORANGE)
        else:
            return QColor(COLOR_ERROR)

    def _draw_needle(self, p: QPainter, angle_deg: float, color: QColor) -> None:
        s   = self._scale()
        ns  = s * _NEEDLE_SCALE
        cx  = self._needle_cx()
        cy  = float(self._cy())
        fwd = NEEDLE_LENGTH * ns
        aft = NEEDLE_TAIL   * ns * self._speed_scale
        hw  = NEEDLE_HALF_W * ns
        sw  = hw * 0.38
        rad   = math.radians(angle_deg)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        def rot(lx: float, ly: float):
            rx =  lx * cos_a + ly * sin_a
            ry = -lx * sin_a + ly * cos_a
            return cx + rx, cy - ry
        tip = rot(0,    fwd)
        bl  = rot(-hw,  0)
        br  = rot( hw,  0)
        sl  = rot(-sw,  0)
        sr  = rot( sw,  0)
        tl  = rot(-sw, -aft)
        tr  = rot( sw, -aft)
        p.setPen(Qt.PenStyle.NoPen)
        shaft = QPainterPath()
        shaft.moveTo(*sl)
        shaft.lineTo(*tl)
        shaft.lineTo(*tr)
        shaft.lineTo(*sr)
        shaft.closeSubpath()
        shaft_color = QColor(color)
        shaft_color.setAlpha(int(NEEDLE_ALPHA * 0.40))
        p.setBrush(QBrush(shaft_color))
        p.drawPath(shaft)
        head = QPainterPath()
        head.moveTo(*tip)
        head.lineTo(*bl)
        head.lineTo(*br)
        head.closeSubpath()
        head_color = QColor(color)
        head_color.setAlpha(NEEDLE_ALPHA)
        p.setBrush(QBrush(head_color))
        p.drawPath(head)
        dot_r = max(1.5, 2.0 * ns)
        dot_color = QColor(color)
        dot_color.setAlpha(220)
        p.setBrush(QBrush(dot_color))
        p.drawEllipse(QPointF(cx, cy), dot_r, dot_r)

    def _draw_distance(self, p: QPainter, distance_m: Optional[float]) -> None:
        if distance_m is None:
            return
        text = f"{distance_m / 1000.0:.1f} km" if distance_m >= 1000.0 else f"{int(distance_m)} m"
        s     = self._scale()
        font  = QFont(FONT_FAMILY, max(6, round(FONT_SIZE_DIST * s)))
        rect  = QRectF(0, self.height() - 16 * s, self.width(), 18 * s)
        flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        p.setFont(font)
        shadow = QColor(0, 0, 0, 100)
        p.setPen(QPen(shadow))
        p.drawText(QRectF(rect.x() + 1, rect.y() + 1, rect.width(), rect.height()), flags, text)
        color = QColor(COLOR_ORANGE)
        color.setAlpha(TEXT_ALPHA)
        p.setPen(QPen(color))
        p.drawText(rect, flags, text)

    def _draw_arrived(self, p: QPainter, distance_m: Optional[float]) -> None:
        s      = self._scale()
        pulse  = 0.55 + 0.45 * abs(math.sin(self._pulse_phase))
        cx, cy = self._cx(), self._cy()
        color = QColor(COLOR_ORANGE)
        color.setAlpha(int(240 * pulse))
        p.setPen(QPen(color, 1.5 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = int((6 + 4 * pulse) * s)
        p.drawEllipse(QPoint(cx, cy), r, r)
        dot = QColor(COLOR_ORANGE)
        dot.setAlpha(int(200 * pulse))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(dot))
        rd = max(1, round(3 * s))
        p.drawEllipse(QPoint(cx, cy), rd, rd)
        self._draw_distance(p, distance_m)

    def _draw_idle(self, p: QPainter) -> None:
        s       = self._scale()
        cx, cy  = self._cx(), self._cy()
        r       = max(2, round(3 * s))
        spacing = round(11 * s)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            wave  = 0.5 * (1.0 + math.cos(self._idle_phase - i * (2.0 * math.pi / 3.0)))
            alpha = int(50 + (TEXT_ALPHA - 50) * wave)
            color = QColor(COLOR_ORANGE)
            color.setAlpha(alpha)
            p.setBrush(QBrush(color))
            p.drawEllipse(QPoint(cx + (i - 1) * spacing, cy), r, r)

    def _draw_approach_planet(self, p: QPainter) -> None:
        self._draw_text_overlay(p, "APPROACH\nTHE PLANET")

    def _draw_wrong_body(self, p: QPainter) -> None:
        self._draw_text_overlay(p, "WRONG\nBODY")

    def _draw_wrong_system(self, p: QPainter) -> None:
        self._draw_text_overlay(p, "WRONG\nSYSTEM")

    def _draw_text_overlay(self, p: QPainter, msg: str) -> None:
        s     = self._scale()
        font  = QFont(FONT_FAMILY, max(7, round(10 * s)))
        rect  = QRectF(4, 0, self.width() - 8, self.height())
        flags = (Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
                 | Qt.TextFlag.TextWordWrap)
        p.setFont(font)
        shadow = QColor(0, 0, 0, 100)
        p.setPen(QPen(shadow))
        p.drawText(QRectF(rect.x() + 1, rect.y() + 1, rect.width(), rect.height()), flags, msg)
        color = QColor(COLOR_ORANGE)
        color.setAlpha(TEXT_ALPHA)
        p.setPen(QPen(color))
        p.drawText(rect, flags, msg)

    def _draw_move_mode(self, p: QPainter) -> None:
        w, h = self.width(), self.height()
        s    = self._scale()
        p.fillRect(self.rect(), QColor(0, 0, 0, 8))
        orange = QColor(COLOR_ORANGE)
        orange.setAlpha(200)
        p.setPen(QPen(orange, 1.5, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(3, 3, w - 6, h - 6)
        font = QFont(FONT_FAMILY, max(6, round(9 * s)))
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        p.setFont(font)
        p.setPen(QPen(orange))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "DRAG")
        grip = QColor(COLOR_ORANGE)
        grip.setAlpha(180)
        p.setPen(QPen(grip, 1.5))
        for i in range(3):
            offset = 4 + i * 4
            p.drawLine(w - 4, h - 4 - offset, w - 4 - offset, h - 4)


class OverlayWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )

        screen = QApplication.primaryScreen()
        if screen:
            sg = screen.availableGeometry()
            actual_w = sg.width()
            actual_h = 120
            self.setMinimumSize(actual_w, actual_h)
            self.resize(actual_w, actual_h)
            self.move(sg.topLeft())

        self._canvas = OverlayCanvas(self)
        if screen:
            self._canvas.setGeometry((self.width() - WINDOW_WIDTH) // 2, 10,
                                     WINDOW_WIDTH, WINDOW_HEIGHT)

        self._linux_shown = True

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(500, self._apply_click_through)

    def is_overlay_visible(self) -> bool:
        return self._linux_shown

    def toggle_visibility(self) -> bool:
        self._linux_shown = not self._linux_shown
        self._canvas.set_hidden(not self._linux_shown)
        return self._linux_shown

    def enter_move_mode(self) -> None:
        if not self._linux_shown:
            self._linux_shown = True
            self._canvas.set_hidden(False)
        self._remove_click_through()
        self._canvas.set_move_mode(True)

    def exit_move_mode(self) -> None:
        self._canvas.set_move_mode(False)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._apply_click_through()

    def update_nav(self, nav: NavResult, has_target: bool) -> None:
        self._canvas.update_nav(nav, has_target)

    def _apply_click_through(self) -> None:
        self._ct_x11(transparent=True)

    def _remove_click_through(self) -> None:
        self._ct_x11(transparent=False)

    def _ct_x11(self, transparent: bool) -> None:
        try:
            from Xlib import display as xlib_display
            from Xlib.ext import shape
            d   = xlib_display.Display()
            win = d.create_resource_object("window", int(self.winId()))
            rects = [] if transparent else [(0, 0, self.width(), self.height())]
            win.shape_combine_rectangles(
                shape.SO.Set, shape.SK.Input, 0, 0,
                rects, shape.Ordering.Unsorted,
            )
            d.sync()
        except Exception:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, transparent)


class InclinationCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._nav:          NavResult      = NavResult()
        self._vehicle_name: str            = ""
        self._flight_angle: Optional[float] = None
        self._prev_alt:     Optional[float] = None
        self._prev_dist:    Optional[float] = None
        self._chevron_phase: float          = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(RENDER_INTERVAL_MS)

    def update_nav(self, nav: NavResult, _has_target: bool) -> None:
        self._nav          = nav
        self._vehicle_name = (nav.vehicle_name or "").strip().lower()
        alt  = nav.altitude_m
        dist = nav.distance_m
        if alt is not None and dist is not None:
            if self._prev_alt is not None and self._prev_dist is not None:
                d_alt  = alt  - self._prev_alt
                d_dist = self._prev_dist - dist
                if abs(d_alt) > 0.5 or abs(d_dist) > 0.5:
                    raw = math.degrees(math.atan2(-d_alt, max(d_dist, 0.1)))
                    self._flight_angle = (0.5 * self._flight_angle + 0.5 * raw if self._flight_angle is not None else raw)
            self._prev_alt  = alt
            self._prev_dist = dist
        else:
            self._flight_angle = self._prev_alt = self._prev_dist = None

    def _tick(self) -> None:
        self._chevron_phase = (self._chevron_phase + 0.04) % 1.0
        self.update()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        nav = self._nav
        if not nav.in_orbital_flight:
            p.end()
            return
        angle = nav.target_descent_angle_deg
        if angle is None or nav.altitude_m is None or nav.altitude_m < 10.0:
            p.end()
            return
        dz_limit = 75.0 if self._vehicle_name == _DZ_CASPIAN_NAME else 60.0
        in_unsafe = angle >= dz_limit
        raw_angle = angle
        angle = min(angle, dz_limit)
        aw, ch, gap, pad = 8, 8, 6, 5
        total_h = 3 * ch + 2 * gap
        ax = float(pad + aw)
        top_y = (self.height() - total_h) / 2.0
        deg_text = f"{raw_angle:.0f}\u00b0"
        font = QFont(FONT_FAMILY, 11)
        text_x = ax + aw + 6
        text_rect = QRectF(text_x, top_y, self.width() - text_x - 2, total_h)
        text_flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        if in_unsafe:
            p.setFont(font)
            p.setPen(QPen(QColor(0, 0, 0, 90)))
            p.drawText(QRectF(text_rect.x() + 1, text_rect.y() + 1, text_rect.width(), text_rect.height()), text_flags, deg_text)
            p.setPen(QPen(QColor(COLOR_ERROR)))
            p.drawText(text_rect, text_flags, deg_text)
            p.end()
            return
        if self._flight_angle is None:
            p.end()
            return
        need_up = self._flight_angle > min(89.0, angle + 2.0)
        need_down = self._flight_angle < max(-89.0, angle - 2.0)
        on_target = not need_up and not need_down
        base_hex = _COLOR_BLUE if on_target else COLOR_ORANGE
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            wave = 0.65 if on_target else 0.5 * (1.0 + math.sin(2.0 * math.pi * (self._chevron_phase - (((2 - i) if need_up else i) / 3.0))))
            alpha = int(30 + (TEXT_ALPHA - 30) * wave)
            cy_i = top_y + i * (ch + gap)
            for dx, dy, a in ((1, 1, int(70 * wave)), (0, 0, alpha)):
                col = QColor(0, 0, 0, a) if dx else QColor(base_hex)
                if not dx: col.setAlpha(a)
                p.setPen(QPen(col, 2.5))
                path = QPainterPath()
                if need_up or on_target:
                    path.moveTo(ax - aw + dx, cy_i + ch + dy); path.lineTo(ax + dx, cy_i + dy); path.lineTo(ax + aw + dx, cy_i + ch + dy)
                else:
                    path.moveTo(ax - aw + dx, cy_i + dy); path.lineTo(ax + dx, cy_i + ch + dy); path.lineTo(ax + aw + dx, cy_i + dy)
                p.drawPath(path)
        p.setFont(font)
        p.setPen(QPen(QColor(0, 0, 0, 90)))
        p.drawText(QRectF(text_rect.x() + 1, text_rect.y() + 1, text_rect.width(), text_rect.height()), text_flags, deg_text)
        p.setPen(QPen(QColor(base_hex)))
        p.drawText(text_rect, text_flags, deg_text)
        p.end()


class InclinationOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setFixedSize(76, 58)
        self._canvas = InclinationCanvas(self)
        self._canvas.setGeometry(0, 0, 76, 58)
        self._first_show = True
        screen = QApplication.primaryScreen()
        if screen:
            sg = screen.availableGeometry()
            self._initial_pos = QPoint(sg.left() + (sg.width() // 2) - 76 - 160, sg.top() + int(sg.height() * 0.42))
            self.move(self._initial_pos)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            QTimer.singleShot(200, lambda: self.move(self._initial_pos))
        QTimer.singleShot(200, self._apply_click_through)

    def update_nav(self, nav: NavResult, has_target: bool) -> None:
        self._canvas.update_nav(nav, has_target)

    def _apply_click_through(self) -> None:
        try:
            from Xlib import display as xlib_display
            from Xlib.ext import shape
            d = xlib_display.Display()
            win = d.create_resource_object("window", int(self.winId()))
            win.shape_combine_rectangles(shape.SO.Set, shape.SK.Input, 0, 0, [], shape.Ordering.Unsorted)
            d.sync()
        except Exception:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

