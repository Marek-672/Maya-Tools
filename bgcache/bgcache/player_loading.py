"""Player: the loading bar for Start and Reload scene (b33; mock-up "BGCache
Loading Bar", approved by Marek 2026-12-09).

Start: a box in the middle of the empty picture: what's happening, the time
("0:40 of about 2:55"), a bar, and the step ("references 12 of 30") with
the percentage. Reload scene: nothing over the picture (you keep watching
the old frames); "Reloading" on the playback bar with a small bar and the
percentage, "done" for a moment at the end.

How the bar moves is in loadbar.py. The times are the player's own: how
long the last start and reload of this scene took, kept in
~/.bgcache_player.json ("load_times"), with the reference count; before
there's a start of its own, the start time your Maya noted is used.
"""
import os
import time

from bgcache import loadbar
from bgcache.player_common import *  # noqa: F401,F403 (Qt, helpers)

ORANGE_TEXT = "#f0a35c"


def _num(value):
    """A number from the preferences or status, else 0."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0
DONE_SHOW_S = 1.5


class LoadingMixin(object):
    # ---------------------------------------------------------------- what's loading
    def _load_key(self):
        return os.path.basename(self.cfg.get("original_scene") or "") or "untitled"

    def _load_times(self):
        times = self.prefs.setdefault("load_times", {}) if isinstance(self.prefs, dict) else {}
        return times if isinstance(times, dict) else {}

    def _load_kind(self):
        """"reload", "start" or None."""
        if getattr(self, "_reload_asked", None) or self.state == "reloading scene":
            return "reload"
        if self._loading():
            return "start"
        return None

    def _track_loading(self, st):
        """On every status read: note when a start / reload began and ended;
        at the end remember how long it took (and how many references)."""
        kind = self._load_kind()
        steps = st.get("steps") if isinstance(st, dict) else None
        if not (isinstance(steps, list) and len(steps) == 2 and all(isinstance(n, int) for n in steps)):
            steps = None
        now = self.__dict__.get("_load_now")
        if kind and (now is None or now["kind"] != kind):
            if kind == "reload":
                asked = getattr(self, "_reload_asked", None)
                since = asked[0] if asked else (self.cfg.get("reloaded_at") or time.time())
            else:
                since = self.cfg.get("launched_at") or time.time()
            now = self._load_now = {"kind": kind, "since": since, "refs": 0,
                                    "reloads": _num(getattr(self, "_reloads_done", None))}
        if now is not None and steps:
            now["refs"] = max(now["refs"], int(steps[0] or 0))
        if now is not None and not kind:
            self._load_now = None
            finished = not self.state.startswith("error") and (
                now["kind"] == "start" or _num(getattr(self, "_reloads_done", None)) > now["reloads"])
            if finished:
                took = time.time() - now["since"]
                times = loadbar.remember(self._load_times(), self._load_key(), now["kind"], took)
                if now["refs"]:
                    times[self._load_key()]["refs"] = now["refs"]
                self._save_prefs()
                self._load_done = (now["kind"], time.time())
        self._load_steps = steps

    def _load_usual(self, kind):
        entry = self._load_times().get(self._load_key()) or {}
        usual = _num(entry.get(kind))
        if not usual and kind == "start":
            usual = _num(self.cfg.get("usual_startup"))   # what your Maya noted (before b33)
        return usual or None

    def load_info(self):
        """{"kind", "elapsed", "usual", "steps", "frac", "late", "done"} while
        a start / reload is going on (or just finished), else None."""
        now = self.__dict__.get("_load_now")
        if now is None:
            done = self.__dict__.get("_load_done")
            if done and time.time() - done[1] < DONE_SHOW_S:
                return {"kind": done[0], "elapsed": 0, "usual": None, "steps": None, "frac": 1.0,
                        "late": False, "done": True}
            return None
        elapsed = time.time() - now["since"]
        usual = self._load_usual(now["kind"])
        steps = self.__dict__.get("_load_steps")
        if steps and not steps[1]:
            known = _num((self._load_times().get(self._load_key()) or {}).get("refs"))
            steps = [steps[0], int(known)] if known else None
        return {"kind": now["kind"], "elapsed": elapsed, "usual": usual, "steps": steps,
                "frac": loadbar.fraction(elapsed, usual, steps), "late": loadbar.late(elapsed, usual),
                "done": False}

    # ---------------------------------------------------------------- Start: the box
    def _paint_load_box(self, p, view):
        """The Start box in the middle of the empty picture. Returns False
        when there's nothing to show (the old spinner is used)."""
        info = self.load_info()
        if not info or info["kind"] != "start":
            return False
        width = min(440, max(200, view.width() - 60))
        x = view.center().x() - width // 2
        y = view.center().y() - 30
        font = p.font()
        font.setPixelSize(15)
        p.setFont(font)
        title = "Taking longer than usual…" if info["late"] else \
            ("Launching background Maya…" if self.state.startswith("starting") else "Loading scene…")
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(QtCore.QRect(x, y, width, 22), Qt.AlignLeft | Qt.AlignVCenter, title)
        p.setPen(QtGui.QColor(ORANGE_TEXT if info["late"] else "#cccccc"))
        p.drawText(QtCore.QRect(x, y, width, 22), Qt.AlignRight | Qt.AlignVCenter,
                   loadbar.clock_text(info["elapsed"], info["usual"]))
        self._paint_load_bar(p, QtCore.QRect(x, y + 30, width, 8), info)
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QtGui.QColor(168, 168, 168))
        p.drawText(QtCore.QRect(x, y + 44, width, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   loadbar.step_text(info["steps"], self.state))
        p.drawText(QtCore.QRect(x, y + 44, width, 18), Qt.AlignRight | Qt.AlignVCenter,
                   "%d%%" % round(info["frac"] * 100))
        return True

    @staticmethod
    def _paint_load_bar(p, rect, info):
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        radius = rect.height() / 2.0
        p.setBrush(QtGui.QColor(46, 46, 46))
        p.drawRoundedRect(QtCore.QRectF(rect), radius, radius)
        fill = QtCore.QRectF(rect.x(), rect.y(), max(rect.height(), rect.width() * info["frac"]), rect.height())
        p.setBrush(QtGui.QColor("#3d8a5a" if info["done"] else ("#b5651d" if info["late"] else "#d9822b")))
        p.drawRoundedRect(fill, radius, radius)
        p.setBrush(Qt.NoBrush)

    # ---------------------------------------------------------------- Reload: on the playback bar
    def _build_reload_bar(self, row):
        """Beside the status text: a small bar and the percentage, shown
        while Reload scene runs."""
        self.reload_bar = LoadStrip()
        self.reload_bar.setVisible(False)
        row.addWidget(self.reload_bar)

    def _show_reload_bar(self):
        """Called with the status text: True while a reload is shown there."""
        bar = getattr(self, "reload_bar", None)
        info = self.load_info()
        on = bool(info and info["kind"] == "reload")
        if bar is not None:
            if on:
                bar.set_info(info)
            if bar.isVisible() != on:
                bar.setVisible(on)
        return on

    def reload_status_text(self):
        info = self.load_info()
        if not info or info["kind"] != "reload":
            return None
        if info["done"]:
            return "Scene reloaded"
        return "Reloading, taking longer than usual" if info["late"] else "Reloading"


class LoadStrip(QtWidgets.QWidget):
    """The small reload bar (120 x 6) with the percentage beside it."""

    def __init__(self):
        super(LoadStrip, self).__init__()
        self.setFixedSize(160, 20)
        self.info = {"frac": 0.0, "late": False, "done": False}

    def set_info(self, info):
        self.info = info
        self.setToolTip("" if info["done"] else "%s · %s" % (
            loadbar.clock_text(info["elapsed"], info["usual"]), loadbar.step_text(info["steps"], "reloading scene")))
        self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        LoadingMixin._paint_load_bar(p, QtCore.QRect(0, 7, 120, 6), self.info)
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QtGui.QColor(204, 204, 204))
        p.drawText(QtCore.QRect(126, 0, 34, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   "done" if self.info["done"] else "%d%%" % round(self.info["frac"] * 100))
        p.end()
