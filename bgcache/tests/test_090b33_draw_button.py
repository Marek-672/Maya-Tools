"""0.9.0b33: Draw | eye on the playback bar (design A), and the red count on
Draw for drawings other people saved on your shot since you last opened it."""
import os, sys, types, tempfile, json
from unittest import mock
TESTS = os.path.dirname(os.path.abspath(__file__))
root = tempfile.mkdtemp(); os.environ["HOME"] = os.environ["USERPROFILE"] = root
def qtmod(name):
    m = mock.MagicMock(); m.__name__ = name; return m
QtCore, QtGui, QtWidgets = qtmod("QtCore"), qtmod("QtGui"), qtmod("QtWidgets")
class Dummy(object):
    def __init__(self, *a, **k): pass
    def __getattr__(self, name): return mock.MagicMock()
for n in ("QWidget", "QFrame", "QLayout", "QSpinBox", "QLabel", "QToolButton"): setattr(QtWidgets, n, Dummy)
pyside = types.ModuleType("PySide2"); pyside.QtCore, pyside.QtGui, pyside.QtWidgets = QtCore, QtGui, QtWidgets
sys.modules.update({"PySide2": pyside, "PySide2.QtCore": QtCore, "PySide2.QtGui": QtGui, "PySide2.QtWidgets": QtWidgets})
sys.path.insert(0, os.path.dirname(TESTS))
import _source  # noqa: E402
from bgcache import drawui, drawing

# --- the plain parts
a = os.path.join(root, "a.json")
def write(path, frames, layer="l1"):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w") as handle:
        json.dump({"rev": 1, "frame_size": [960, 540], "layers": [
            {"id": layer, "name": "Layer 1", "frames": dict((str(f), [{"c": "#f00", "w": 3, "p": [[f, 1, 1], [f, 9, 1]]}])
                                                         for f in frames)}]}, handle)
write(a, [1012, 1013])
seen = drawing.frame_digests(a)
assert sorted(seen) == ["1012", "1013"] and drawing.frame_digests(os.path.join(root, "none.json")) == {}
write(a, [1012, 1013, 1020])
assert drawing.new_drawings(seen, drawing.frame_digests(a)) == [1020]
with open(a) as handle:
    data = json.load(handle)
data["layers"][0]["frames"]["1012"][0]["p"].append([5, 5, 1]); data["layers"][0]["name"] = "renamed"
with open(a, "w") as handle:
    json.dump(data, handle)
assert drawing.new_drawings(seen, drawing.frame_digests(a)) == [1012, 1020]
write(a, [1012])
assert drawing.new_drawings(seen, drawing.frame_digests(a)) == []          # wiped frames don't count
assert drawing.frames_text([1012, 1018, 1019, 1020, 1031]) == "1012, 1018–1020, 1031"
assert drawing.frames_text(range(1, 30, 2), most=3).endswith(", …")
print("ok: a frame counts as new when its strokes are new or changed (not names, not wiped frames); "
      "frames read as runs (1018-1020)")

from bgcache import player_draw_button
assert [player_draw_button.badge_text(n) for n in (0, 1, 9, 10, 99, 100, 250)] == ["", "1", "9", "10", "99", "99+", "99+"]
print("ok: the red pill: nothing at 0, the number up to 99, then 99+")

# --- the Drawer with a stub player
shot_root = os.path.join(root, "jobs", "BIRDS", "sq050_0472", "maya", "bgcache")
drawui.drawing.drawings_root = lambda scene: shot_root
saved, flashes, told = [], [], []
player = types.SimpleNamespace(
    cfg={"user": "artist", "original_scene": "/projects/BIRDS/sq050_0472/maya/scenes/a.mb", "cameras": []},
    prefs={}, shot_ids=("BIRDS", "sq050_0472", "sq050"), live_shot="sq050_0472", view="|Assets|renderCam|camera",
    canvas=mock.MagicMock(), frame=1012, _flash_message=lambda text, seconds=3.0: flashes.append(text),
    _save_prefs=lambda: saved.append(1), update_draw_buttons=lambda: told.append("buttons"),
    update_news=lambda: told.append("news"), send_cmd=lambda *a, **k: None)
player.current_live_frame = lambda: player.frame
d = drawui.Drawer(player)
assert d.cam() == "shot"

# Draw always shows drawings; b34: the eye is its own switch
d.show = False
d.set_on(True)
assert d.on and d.show
d.set_show(False)
assert d.on and not d.show and player.prefs["drawing"]["show"] is False      # tools stay up
d.set_show(True)
assert d.show and d.on
d.set_on(False)
d.set_show(False)
assert not d.on and not d.show
d.set_show(True)
strokes = _source.source("drawui_strokes")
press = strokes[strokes.index("    def press(self"):]
assert press.index("if not self.show:") < press.index("self.set_show(True)") < press.index("if self.selected is not None:")
assert "drawings hidden" in _source.source("player_paint")
assert "QToolButton#drawEye:checked { background: #3d6a8f; border-color: #8fc0e8; }" in _source.source("player_common")
print("ok: opening Draw turns the drawings on; b34: hiding them keeps the tools up (DRAW tag says drawings hidden), "
      "a stroke opens the eye again; the open eye is lit blue like Loop and Sound")

# the red count: b35 made it an inbox for the sequence (test_090b35_drawings.py)

# --- the player: Draw | eye on the playback bar, left of the picture size
p = _source.source("player")
tr = p[p.index("    def _build_transport(self):"):]
assert tr.index("self._build_draw_button(row)") < tr.index("self._build_picture_size(row)")
main = open(os.path.join(os.path.dirname(TESTS), "bgcache", "player.py")).read()
assert '"Show drawings"' not in p and "self.b_draw = _tool" not in main
b = _source.source("player_draw_button")
assert 'self.b_eye.clicked.connect(lambda c: self.drawer.set_show(c))' in b
assert 'self.b_draw.clicked.connect(lambda c: self.drawer.set_on(c))' in b
paint = _source.source("player_paint")
assert "self.drawn_marks()" in paint
print("ok: Draw | eye sits on the playback bar left of the picture size; ticks in each person's colour on the bar")
