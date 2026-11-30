"""Zoom and pan in the player's picture (0.9.0b26), like Maya's 2D Pan/Zoom.
No Qt here: rectangles are (x, y, w, h) tuples, points (x, y).

Hold your Maya 2D Pan/Zoom key (\\ unless you changed it) and drag: middle
(or left) button pans, right button zooms. Tap the key to switch the zoom off
and on again, as in Maya. The mouse wheel zooms at the pointer. Drawings go
where the picture goes, so you can zoom in and draw a detail.
"""
import math

MIN, MAX = 1.0, 8.0
WHEEL_STEP = 1.15          # one wheel notch
DRAG_PIXELS = 200.0        # dragging this far right doubles the zoom


class Zoom(object):
    def __init__(self):
        self.scale = 1.0
        self.cx, self.cy = 0.5, 0.5        # the picture point at the middle of the view (0..1)
        self.on = True                     # False: switched off with a tap; the values are kept

    def active(self):
        return self.on and self.scale > MIN + 1e-6

    def rect(self, fit):
        """Where the picture goes when it would fill `fit` unzoomed."""
        if not self.active():
            return fit
        x, y, w, h = fit
        zw, zh = w * self.scale, h * self.scale
        return (x + w / 2.0 - self.cx * zw, y + h / 2.0 - self.cy * zh, zw, zh)

    def _clamp(self):
        self.scale = min(MAX, max(MIN, self.scale))
        if self.scale <= MIN + 1e-6:
            self.cx, self.cy = 0.5, 0.5
        self.cx = min(1.0, max(0.0, self.cx))
        self.cy = min(1.0, max(0.0, self.cy))

    def zoom_at(self, point, factor, fit):
        """Zoom by factor keeping the picture point under `point` where it is."""
        if not self.on:
            self.on, self.scale, self.cx, self.cy = True, 1.0, 0.5, 0.5
        x, y, w, h = self.rect(fit)
        u, v = (point[0] - x) / w, (point[1] - y) / h
        self.scale *= factor
        self.scale = min(MAX, max(MIN, self.scale))
        zw, zh = fit[2] * self.scale, fit[3] * self.scale
        nx, ny = point[0] - u * zw, point[1] - v * zh
        self.cx = (fit[0] + fit[2] / 2.0 - nx) / zw
        self.cy = (fit[1] + fit[3] / 2.0 - ny) / zh
        self._clamp()

    def drag_zoom(self, anchor, dx, fit):
        """A zoom drag: right doubles every DRAG_PIXELS, left halves."""
        self.zoom_at(anchor, math.pow(2.0, dx / DRAG_PIXELS), fit)

    def pan(self, dx, dy, fit):
        if not self.active():
            return
        self.cx -= dx / (fit[2] * self.scale)
        self.cy -= dy / (fit[3] * self.scale)
        self._clamp()

    def toggle(self):
        """A tap of the key: off shows the whole frame, on brings the zoom back."""
        self.on = not self.on

    def reset(self):
        self.scale, self.cx, self.cy, self.on = 1.0, 0.5, 0.5, True

    def label(self):
        return "ZOOM %d%%" % int(round(self.scale * 100))
