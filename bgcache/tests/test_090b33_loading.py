"""0.9.0b33: the loading bar for Start and Reload scene (mock-up "BGCache
Loading Bar"): paced by the last time, moved on by references loaded, creeps
near 90%, says when it's late, full only when done; times remembered."""
import os, sys, time, types
TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS))
import _source  # noqa: E402
from bgcache import loadbar

assert loadbar.fraction(0, 100) == 0.0
assert abs(loadbar.fraction(50, 100) - 0.5) < 1e-9
assert 0.9 < loadbar.fraction(120, 100) < 0.98 and loadbar.fraction(10000, 100) <= 0.98
assert loadbar.fraction(95, 100) < loadbar.fraction(130, 100) < loadbar.fraction(300, 100)
assert loadbar.fraction(5, 100, done=True) == 1.0
print("ok: fills at the last time's speed, creeps past 90% (never full), 100% only when done")
assert abs(loadbar.fraction(10, 100, (6, 12)) - 0.5) < 1e-9          # references ahead of the clock
assert abs(loadbar.fraction(80, 100, (1, 12)) - 0.8) < 1e-9          # ... never hold it back
assert loadbar.fraction(5, 100, (99, 12)) <= 0.98
print("ok: references loaded (N of M) move the bar on when they're ahead")
first = [loadbar.fraction(t) for t in (0, 30, 120, 600, 6000)]
assert first == sorted(first) and first[-1] <= 0.9
print("ok: the first time (nothing remembered) it fills slowly and stops short of 90%")
assert loadbar.late(101, 100) and not loadbar.late(99, 100) and not loadbar.late(500, None)
assert loadbar.clock_text(40, 175) == "0:40 of about 2:55" and loadbar.clock_text(40) == "0:40"
assert loadbar.step_text((3, 12)) == "references 3 of 12" and loadbar.step_text((12, 12)).startswith("setting up")
assert loadbar.step_text(None, "copying scene") == "copying your Maya scene"
times = loadbar.remember({}, "shot.mb", "start", 100)
times = loadbar.remember(times, "shot.mb", "start", 140)
times = loadbar.remember(times, "shot.mb", "reload", 60)
assert times == {"shot.mb": {"start": 120.0, "reload": 60.0}}
print("ok: '0:40 of about 2:55', late after the usual time; the step line; times smoothed per scene and kind")

# --- the player side, with a stand-in player
from unittest import mock
qt = types.ModuleType("PySide2")
for n in ("QtCore", "QtGui", "QtWidgets"):
    setattr(qt, n, mock.MagicMock())
class W(object):
    def __init__(self, *a, **k): pass
qt.QtWidgets.QWidget = W
sys.modules.update({"PySide2": qt, "PySide2.QtCore": qt.QtCore, "PySide2.QtGui": qt.QtGui,
                    "PySide2.QtWidgets": qt.QtWidgets})
from bgcache import player_loading

class P(player_loading.LoadingMixin):
    def __init__(self):
        self.cfg = {"original_scene": "/x/shot.mb", "launched_at": time.time() - 30, "usual_startup": 90}
        self.prefs, self.state, self._reload_asked, self._reloads_done, self.saved = {}, "opening scene", None, 0, 0
    def _loading(self):
        return self.state in ("starting", "opening scene", "reloading scene")
    def _save_prefs(self):
        self.saved += 1
p = P()
p._track_loading({"state": "opening scene", "steps": [2, 0]})
info = p.load_info()
assert info["kind"] == "start" and info["usual"] == 90 and 29 < info["elapsed"] < 32 and info["steps"] is None
assert abs(info["frac"] - info["elapsed"] / 90.0) < 0.01
print("ok: Start before the player has a time of its own uses the one your Maya noted")
p._track_loading({"state": "opening scene", "steps": [7, 0]})
p.state = "ready"
p._track_loading({"state": "ready"})
entry = p.prefs["load_times"]["shot.mb"]
assert 29 < entry["start"] < 32 and entry["refs"] == 7 and p.saved == 1
assert p.load_info()["kind"] == "start" and p.load_info()["done"]
print("ok: at the end the start's time and its reference count are remembered; the bar shows done")
p._load_done = ("start", time.time() - 5)
assert p.load_info() is None
# next start: the references from last time give the total
p.cfg["launched_at"] = time.time() - 3
p.state = "opening scene"
p._track_loading({"state": "opening scene", "steps": [5, 0]})
info = p.load_info()
assert info["steps"] == [5, 7] and info["usual"] == entry["start"]
assert abs(info["frac"] - (0.1 + 0.8 * 5 / 7.0)) < 1e-6
print("ok: the next start uses its own time, with 'references 5 of 7' from the count last time")

# reload: started from the player
p.state = "ready"; p._track_loading({"state": "ready"})
p._reload_asked = (time.time() - 10, 1, 0)
p._track_loading({"state": "ready"})
assert p.load_info()["kind"] == "reload" and p.reload_status_text() == "Reloading"
p.state = "reloading scene"
p._track_loading({"state": "reloading scene", "steps": [3, 7]})
assert p.load_info()["steps"] == [3, 7]
p.state, p._reload_asked, p._reloads_done = "rendering", None, 1
p._track_loading({"state": "rendering"})
assert 9 < p.prefs["load_times"]["shot.mb"]["reload"] < 12 and p.reload_status_text() == "Scene reloaded"
print("ok: Reload scene shows 'Reloading' with its bar, then 'Scene reloaded'; its time is remembered")
# a reload that never happened (gave up) isn't remembered
before = dict(p.prefs["load_times"]["shot.mb"])
p._load_done = None
p._reload_asked = (time.time() - 50, 1, 1)
p._track_loading({"state": "ready"})
p._reload_asked = None
p._track_loading({"state": "ready"})
assert p.prefs["load_times"]["shot.mb"] == before and p.load_info() is None
print("ok: a reload that didn't happen leaves the remembered time alone")

src = _source.source("player")
assert "self._build_reload_bar(row)" in src and "self._paint_load_box(p, view)" in src
assert "banner = None" in src and "self._track_loading(st)" in src
worker = _source.source("worker")
assert 'status["steps"] = list(self.load_steps)' in worker and 'self._open(self.cfg["scene"], "reloading scene")' in worker
print("ok: the Start box in the picture, Reload's bar on the playback bar (no banner over the picture); "
      "the background Maya writes references loaded to the status")
