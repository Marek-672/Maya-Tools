"""0.9.0b30: picture size (1080p / 720p / 540p), one bgcache menu, the other
open Mayas told about an update, a renamed camera noticed."""
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(TESTS, "test_sync.py")).read().split("sys.path.insert")[0])
sys.path.insert(0, os.path.dirname(TESTS))
from bgcache import common, controller, refreshing, update, __version__

src = lambda name: open(os.path.join(os.path.dirname(TESTS), "bgcache", name)).read()
ctl = controller.Controller()
ctl.session = common.new_session()
p = common.paths(ctl.session)

# ---------------------------------------------------------------- picture size
assert [n for n, _w, _h, _hint in common.PICTURE_SIZES] == ["1080p", "720p", "540p"]
assert common.picture_size("1080p") == (1920, 1080) and common.picture_size("720p") == (1280, 720)
assert common.picture_size("540p") == (960, 540)
assert common.picture_size(None) == (1920, 1080) and common.picture_size("8K") == (1920, 1080)
assert common.picture_name(1920, 1080) == "1080p" and common.picture_name(960, 540) == "540p"
assert common.picture_name(1000, 600) == "600p"
print("ok: 540p (960x540), 720p (1280x720), 1080p (1920x1080); unknown names: 1080p, the default")

old_prefs = common.PREFS_PATH
common.PREFS_PATH = os.path.join(os.environ["BGCACHE_ROOT"], "prefs.json")
assert common.picture_from_prefs() == (1920, 1080)
common.save_prefs({"picture_size": "720p"})
assert common.picture_from_prefs() == (1280, 720)
common.PREFS_PATH = old_prefs
c = src("controller.py")
assert "def start(self, width=None, height=None," in c
assert "width, height = (width, height) if width and height else common.picture_from_prefs()" in c
print("ok: Start uses the size you last picked in the player (remembered per person); a size passed in still wins")

assert common.DRAW_SPACE == (960, 540)
d = src("drawui.py")
assert "self.W, self.H = DRAW_SPACE" in d and 'cfg.get("width")' not in d
assert "W, H = self.drawer.W, self.drawer.H" in src("player_input.py")
assert "self.height_px = common.DRAW_SPACE[1]" in src("player.py")
print("ok: drawings stay in their own 960x540 space at any picture size (old drawings and Blue Pencil line up); "
      "neighbouring shots' movies stay 540 high")

s = src("controller_sync.py")
assert 'elif cmd == "picture_size":' in s and "def set_picture_size(self, name):" in s
assert '"op": "size", "width": width, "height": height' in s
assert 'common.write_json_atomic(common.paths(self.session)["config"], self.cfg)' in s
sent = []
ctl.cfg = {"width": 960, "height": 540, "start": 1001, "end": 1048}
real_post = common.post_message
common.post_message = lambda session, msg: sent.append(msg)
ctl.set_picture_size("1080p")
ctl.set_picture_size("1080p")                       # the same again: nothing sent
common.post_message = real_post
assert len(sent) == 1 and sent[0]["op"] == "size" and (sent[0]["width"], sent[0]["height"]) == (1920, 1080)
assert sent[0]["ranges"] == [[1001, 1048]] and (ctl.cfg["width"], ctl.cfg["height"]) == (1920, 1080)
assert common.read_json(p["config"])["width"] == 1920
print("ok: picking a size mid-session: your Maya tells the background Maya once, redoes the whole shot, and "
      "keeps it in config.json for Restart and Reload")

w = open(os.path.join(os.path.dirname(TESTS), "bgcache", "worker.py")).read()
assert 'elif op == "size":' in w and "def set_picture_size(self, width, height):" in w
assert 'cmds.window("bgcacheRenderWin", edit=True, widthHeight=(self.cfg["width"], self.cfg["height"]))' in w
assert '"picture": [self.cfg.get("width"), self.cfg.get("height")]' in w
assert "self._size_render_window()          # b30" in w
print("ok: the background Maya renders at the new size (its render view follows) and says which in its status")

pp = src("player_picture.py")
pl = src("player.py")
assert "self._build_picture_size(row)" in pl and pl.index("self._build_picture_size(row)") < pl.index("self.range_label = FitLabel")
assert "class PictureMixin" in pp and 'b.setPopupMode(QtWidgets.QToolButton.InstantPopup)' in pp
assert 'self.prefs["picture_size"] = name' in pp and 'self.send_cmd("picture_size", size=name)' in pp
assert '"%s \u2192 %s  %d%%"' in pp and 'text == "1080p"' in pp and '"HD"' in pp
assert "self._track_picture(st)" in src("player_session.py")
print("ok: the pull-down sits on the playback bar left of the frame range, shows only your size (1080p with an HD "
      "badge), lists 1080p / 720p / 540p, and shows '720p -> 1080p 34%' while it switches")


# ---------------------------------------------------------------- one bgcache menu
assert '_menu_word(row, "View"' not in pl and '_menu_word(row, "Help"' not in pl
assert 'self.help_menu = app_menu' in pl and 'self.b_help = self.b_app' in pl
print("ok: one bgcache menu (View, Sound, Scene, Help are sections of it); Check for updates answers in it")

# ---------------------------------------------------------------- update in another Maya
u = src("player_update_note.py")
assert "class UpdateNoteMixin" in u and '_tool("Restart bgcache"' in u and '_tool("Not now"' in u
assert '"maya_version": __version__' in c
assert 'mine == __version__' in u and "close and reopen" in u
assert "self._check_installed()" in src("player_session.py") and "installed" in common.paths("x")
print("ok: the player shows a bar when your Maya runs another bgcache (backstop, any older Maya) or a newer one "
      "was installed meanwhile (Restart bgcache / Not now)")

ctl._installed_checked = 0.0
real_version_of = update._version_of
update._version_of = lambda package_dir: "9.9.9b1"
ctl._check_installed_version()
note = common.read_json(p["installed"])
assert note["version"] == "9.9.9b1" and note["running"] == __version__
os.remove(p["installed"])
ctl._check_installed_version()                      # within the minute: not looked at again
assert not os.path.exists(p["installed"])
ctl._installed_checked = 0.0
update._version_of = lambda package_dir: __version__
ctl._check_installed_version()
assert not os.path.exists(p["installed"])
update._version_of = real_version_of
print("ok: your Maya looks at the installed version about once a minute and tells the player only when it's newer")

assert 'elif cmd == "reload_code":' in s and "update.reload_and_restart" in s
assert "def reload_and_restart():" in src("update.py") and "def _load_new_and_start(" in src("update.py")
warned = []
om.MGlobal = type("G", (), {"displayWarning": staticmethod(lambda m: warned.append(m))})
common.write_json_atomic(p["player_cmd"], {"cmd": "teleport", "ts": time.time() + 100})
ctl._poll_player_cmd()
assert warned and "teleport" in warned[0] and "doesn't know" in warned[0]
print("ok: Restart bgcache loads the installed bgcache and starts again; a request your Maya doesn't know is "
      "reported, never dropped")

# ---------------------------------------------------------------- renamed camera
base = {"references": {}, "constraints": 0, "objects": 10, "cameras": ["|shotCam", "|camB"]}
assert refreshing.structure_changes(base, dict(base, cameras=["|shotCam", "|camB_renamed"])) == \
    ["camera camB renamed to camB_renamed"]
assert refreshing.structure_changes(base, dict(base, cameras=["|shotCam"], objects=8)) == \
    ["2 objects removed", "1 camera renamed or deleted (camB)"]
assert refreshing.structure_changes(base, dict(base)) == []
assert refreshing.structure_changes(dict(base, cameras=None), dict(base)) == []
assert refreshing.EVENTS["camera-renamed"] == "a camera was renamed"
sc = src("controller_scene.py")
assert '"cameras": sorted(c["name"] for c in scene.list_cameras())' in sc
assert "om.MNodeMessage.addNameChangedCallback" in sc and '"camera-renamed"' in sc
print("ok: renaming a camera shows the orange note, and Refresh asks to reload (the copy has the old name)")
