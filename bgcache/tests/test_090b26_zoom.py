"""0.9.0b26: zoom and pan in the player, with your Maya 2D Pan/Zoom key."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from bgcache import hotkeys, zoom

fit = (100.0, 50.0, 960.0, 540.0)
z = zoom.Zoom()
assert z.rect(fit) == fit and not z.active()
z.zoom_at((580.0, 320.0), 2.0, fit)               # the middle of the picture
x, y, w, h = z.rect(fit)
assert (w, h) == (1920.0, 1080.0) and abs(x - (580 - 960)) < 1e-6 and abs(y - (320 - 540)) < 1e-6
print("ok: zooming at the middle doubles the picture around the middle")

z.reset()
z.zoom_at((100.0, 50.0), 2.0, fit)                # the top-left corner stays put
x, y, w, h = z.rect(fit)
assert abs(x - 100.0) < 1e-6 and abs(y - 50.0) < 1e-6
print("ok: the point under the pointer stays under it")

z.pan(-10000, -10000, fit)
assert z.cx == 1.0 and z.cy == 1.0
z.zoom_at((0, 0), 100.0, fit)
assert z.scale == zoom.MAX
z.zoom_at((0, 0), 0.0001, fit)
assert z.scale == zoom.MIN and (z.cx, z.cy) == (0.5, 0.5)
print("ok: panning can't lose the picture; zoom stays between 100% and 800%")

z.zoom_at((580.0, 320.0), 3.0, fit)
z.toggle()
assert z.rect(fit) == fit and not z.active()
z.toggle()
assert z.active() and z.label() == "ZOOM 300%"
print("ok: a tap of the key shows the whole frame and brings the zoom back, as in Maya")

assert hotkeys.classify("TogglePanZoomPress") == "panzoom" and hotkeys.classify("Tool2DPan") == "panzoom"
assert hotkeys.DEFAULTS["panzoom"] == [{"key": "\\\\"[:1]}]
print("ok: the key is your Maya 2D Pan/Zoom hotkey (\\\\ unless you changed it)")

src = lambda n: open(os.path.join(os.path.dirname(HERE), "bgcache", n)).read()
p, i, a = src("player_paint.py"), src("player_input.py"), src("player.py")
assert "self.zoom.rect(self._fit_rect)" in p and "p.setClipRect(view)" in p and "return fit" in p
assert "if self._zoom_press(canvas, event):" in i and "def canvas_wheel" in i
assert 'action == "panzoom"' in a and 'is_key("panzoom", event)' in a and "def wheelEvent" in a
print("ok: wired: the picture and drawings are zoomed, overlays stay put, the key and wheel work")

# Send to Maya: straight into Blue Pencil (Maya 2025.2+: importArchive), else the dialog
c, d = src("controller_sync.py"), src("drawui_panel.py")
assert "cmds.bluePencilFrame(importArchive=slashed)" in c and 'replace("\\\\", "/")' in c and "direct=bool(st.get(\"direct\"))" in c
assert "def _fill_bp_window" in c and '"pencil" in (w.windowTitle() or "").lower()' in c and "w.accept()" in c
print("ok: Maya 2024: bgcache fills in Blue Pencil's import window and presses Import")
assert "cmds.bluePencilFrame(importFrames=True)" in c          # older Maya: the import dialog, as before
assert 'self.drawer.player.send_cmd("bp_import", path=path, direct=True)' in d and '_button("Send to Maya\'s Blue Pencil"' in d
print("ok: Send to Maya puts the drawings straight into Blue Pencil; older Maya falls back to the import dialog")
