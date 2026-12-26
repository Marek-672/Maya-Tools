"""0.9.0b35 (Marek, 2026-12-16): drawings belong to the shot, not a camera;
version numbers and "drawn over" on every save, a version dropdown per
person; the red count is an inbox for the sequence (who drew on which
shots, tick what to see, the rest dismissed); coloured ticks with red dots;
the grey pencil on continuity cards; the Draw strip folds instead of
squeezing the layer list."""
import os, sys, types, json, time
TESTS = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(TESTS, "test_drawer.py")).read()
exec(src.split("shot_root = os.path.join")[0])          # stand-in Qt, drawui imported
import _source  # noqa: E402
from bgcache import profile, drawui_news

class Rect:
    def __init__(s, x, y, w, h): s._x, s._y, s._w, s._h = x, y, w, h
    def x(s): return s._x
    def y(s): return s._y
    def width(s): return s._w
class Pt:
    def __init__(s, x, y): s._x, s._y = x, y
    def x(s): return s._x
    def y(s): return s._y

jobs = os.path.join(root, "jobs")
profile.use({"shot_folder": jobs + "/{show}/{shot}", "drawings_folder": "{shot_folder}/maya/bgcache",
             "sequence_from_shot": "{sequence}_*"})
scene = os.path.join(jobs, "BIRDS", "sq050_0472", "maya", "scenes", "a.mb")
def shot_root(shot):
    return os.path.join(jobs, "BIRDS", shot, "maya", "bgcache")
def write(path, frames, rev=1, over=""):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w") as handle:
        json.dump({"rev": rev, "frame_size": [960, 540], "saved": time.time(), "over": over, "layers": [
            {"id": "l1", "name": "Layer 1", "frames": dict((str(f), [{"c": "#f00", "w": 3, "p": [[f % 900, 1, 1], [f % 900, 9, 1]]}])
                                                         for f in frames)}]}, handle)

# ---------------------------------------------------------------- storage
r = shot_root("sq050_0472")
write(drawing.layers_path(r, "abby", "camera"), [1010], rev=3)
write(drawing.layers_path(r, "abby", "noise_camera"), [1020], rev=5)
data = drawing.merged_data(drawing.old_camera_files(r, "abby"))
assert [l["name"] for l in data["layers"]] == ["Layer 1 (camera)", "Layer 1 (noise_camera)"] and data["rev"] == 5
assert len({l["id"] for l in data["layers"]}) == 2
merged = drawing.person_file(r, "abby")
assert merged.startswith(os.path.expanduser("~")) and json.load(open(merged))["merged_from"] == ["camera", "noise_camera"]
assert drawing.person_file(r, "abby") == merged                     # made again only when an old file changes
write(drawing.layers_path(r, "abby"), [1030], rev=6)
assert drawing.person_file(r, "abby") == drawing.layers_path(r, "abby")
assert drawing.person_file(r, "nobody") is None
print("ok: drawings belong to the shot; someone's old camera files show merged (layers named after their "
      "camera) until they save on b35; their old files are never changed")

# ---------------------------------------------------------------- the player stand-in
flashes, staged_calls, jumps = [], [], []
segments = [{"kind": "before", "shot": "sq050_0471", "n": 24, "first": 1001},
            {"kind": "live", "shot": "sq050_0472", "n": 48}]
def _offsets():
    o = 0
    for s in segments:
        yield o, s
        o += s["n"]
def _locate(pos):
    for o, s in _offsets():
        if pos < o + s["n"]:
            return s, pos - o
    return segments[-1], segments[-1]["n"] - 1
player = types.SimpleNamespace(
    cfg={"width": 960, "height": 540, "user": "artist", "original_scene": scene, "cameras": []},
    prefs={}, shot_ids=("BIRDS", "sq050_0472", "sq050"), live_shot="sq050_0472", view="|sq050_0472_cam",
    canvas=mock.MagicMock(), last_target=Rect(0, 0, 960, 540), start=1001, end=1048, pos=24 + 9,
    segments=segments, _offsets=_offsets, _locate=_locate, playing=0,
    shots=["sq050_0471", "sq050_0472", "sq050_0473"], staged={"before": [], "after": []},
    infos={"sq050_0471": {"department": "P", "version": 8}}, live_ref=None,
    _footage_label=lambda info: "%s v%03d" % (info["department"], info["version"]),
    _flash_message=lambda text, seconds=3.0: flashes.append(text), _save_prefs=lambda: None,
    update_draw_buttons=lambda: None, update_news=lambda: None, send_cmd=lambda *a, **k: None)
def stage(shot, on):
    staged_calls.append((shot, on))
    player.staged["before" if shot < player.live_shot else "after"].append(shot)
player.stage = stage
player._jump = lambda pos: (jumps.append(pos), setattr(player, "pos", pos))
d = drawui.Drawer(player)
d.root = profile.drawings_root(scene)
assert d.cam() == "shot" and d.place()["frame"] == 1010

# your own old camera files come together on your first b35 save
write(drawing.layers_path(r, "artist", "camera"), [1003], rev=2)
write(drawing.layers_path(r, "artist", "noise_camera"), [1004], rev=4)
mine = d.mine_now()
assert sorted(mine.drawn_frames()) == [1003, 1004] and not os.path.isfile(mine.path)
assert d.press(Pt(100, 100)); d.move(Pt(200, 120)); d.release(Pt(200, 120))
assert mine.over == "live"                               # drawn over the live cache
assert d.save_now() and os.path.isfile(mine.path)
saved = json.load(open(mine.path))
assert saved["over"] == "live" and saved["rev"] == 5 and len(saved["layers"]) == 2, (saved["rev"], [l["name"] for l in saved["layers"]], saved["over"])
assert os.path.isfile(drawing.layers_path(r, "artist", "camera"))      # untouched
print("ok: your old camera files show together; your first save writes them into the shot file "
      "(version number carries on), with what you drew over")

# ---------------------------------------------------------------- versions
player.pos = 5                                            # the shot before yours: P v008
assert d.over_now() == "P v008"
player.pos = 24 + 9
for n in range(3):
    time.sleep(0.002)
    d.press(Pt(300 + n, 100)); d.move(Pt(320 + n, 140)); d.release(Pt(320 + n, 140)); d.save_now()
versions = d.my_versions()
assert [v["number"] for v in versions] == [8, 7, 6, 5] and versions[0]["current"], [v["number"] for v in versions]
text = drawing.version_text(versions[0])
assert text.startswith("v8 · today ") and text.endswith(" · over live"), text
old = {"number": 3, "saved": time.time() - 3 * 86400, "over": "P v008"}
assert drawing.version_text(old).startswith("v3 · ") and "today" not in drawing.version_text(old)
print("ok: each save has a version number (v8) and what it was drawn over; the dropdown line reads "
      "v8 · today 10:42 · over live")

d.set_on(True)
d.view_my_version(versions[2]["path"])                    # v6
assert d.viewing_old() == 6 and d.old_versions_text() == "you v6"
assert len(d.my_layers().layers[0]["frames"]) < len(mine.layers[0]["frames"]) or d.my_layers() is not mine
d.set_on(False)                                            # leaving Draw: back to the current one
assert d.viewing_old() is None
d.set_on(True)
d.view_my_version(versions[2]["path"])
before = mine.rev
assert d.press(Pt(400, 200)); d.release(Pt(400, 200))      # drawing on v6: it becomes your newest
assert d.viewing_old() is None and mine.rev == before + 1 and any("v6 is your newest again" in f for f in flashes)
d.save_now()
d.set_on(False)
print("ok: an older save of yours is view-only (OLD VERSION tag); leaving Draw goes back to the newest; "
      "drawing on it copies it forward as your newest")

# ---------------------------------------------------------------- the inbox
r71, r73 = shot_root("sq050_0471"), shot_root("sq050_0473")
d.inbox_check(every_shot=True)                              # first look at each shot: what's there is seen
assert d.news_count() == 0
assert set(player.prefs["drawing_inbox_shots"]) == {"sq050_0471", "sq050_0472", "sq050_0473"}
time.sleep(0.01)
write(drawing.layers_path(r, "abby"), [1030, 1040], rev=7)            # abby: your shot
write(drawing.layers_path(r71, "abby"), [1005, 1012], rev=1)          # abby: the shot before (new person there)
write(drawing.layers_path(r73, "raj"), [1002], rev=1)                 # raj: the shot after
d.inbox_check(every_shot=True)
assert d.news == {"abby": {"sq050_0472": [1040], "sq050_0471": [1005, 1012]}, "raj": {"sq050_0473": [1002]}}, d.news
assert d.news_count() == 2                                   # people, not frames
items = d.inbox_list()
assert [i["user"] for i in items] == ["abby", "raj"]
assert [(s["shot"], s["live"], s["staged"]) for s in items[0]["shots"]] == \
    [("sq050_0471", False, False), ("sq050_0472", True, True)]
assert "abby: sq050_0471, sq050_0472" in d.news_text()
assert d.who_drew("sq050_0473") == ["raj"] and d.who_drew("sq050_0472") == ["abby"]
print("ok: the red count = people with new drawings in your sequence; the list gives each person's shots in "
      "order, yours marked live, shots not in your continuity marked (+); the grey pencil knows who drew where")

# sam's on your shot is shown already? No: nothing changes until you take it
d.set_linked("abby", True)
d.set_person_visible("abby", True)
assert 1040 not in d.ticks()                       # you see the save you had
# Show with sam's two shots ticked, raj's not
d.take_news([("abby", "sq050_0472"), ("abby", "sq050_0471")])
assert staged_calls == [("sq050_0471", True)]       # into your continuity (it wasn't there)
assert d.news_count() == 0 and d.news == {}
row = d.person("abby", "shot")
assert d.person_visible(row) and 1040 in d.ticks("shot") and row["new"] == [1040]
row71 = d.person("abby", "shot@sq050_0471")
assert row71 is not None and d.person_visible(row71) and row71["new"] == [1005, 1012]
assert jumps and jumps[-1] == 4                     # the first new drawing in play order: 0471 frame 1005
assert any("Showing new drawings by abby" in f for f in flashes) and d.on      # Show opens the Draw strip
d.inbox_check(every_shot=True)
assert d.news == {}                                  # raj was dismissed (for you only)
print("ok: Show: the ticked shots go into your continuity, their new drawings show (layers on), and the player "
      "goes to the first one in play order; what wasn't ticked is dismissed")

# red dots: on the ticks until you land on that frame
marks = d.tick_marks("shot@sq050_0471")
assert marks[1005] == drawui_news.person_color("abby", "artist") and d.new_frames("shot@sq050_0471") == {1005, 1012}
mine_marks = d.tick_marks("shot")
assert mine_marks[1003] == drawui_news.MY_COLOR
player.pos = 4
d.follow_place()
assert d.new_frames("shot@sq050_0471") == {1012}
player.playing = 1; player.pos = 11
d.follow_place()                                     # playing through: nothing changes (no flicker)
assert d.new_frames("shot@sq050_0471") == {1012}
player.playing = 0
d.follow_place()
assert d.new_frames("shot@sq050_0471") == set()
d.show = False
assert d.tick_marks("shot") == {}                    # eye shut: no ticks
d.show = True
print("ok: ticks in each person's colour (yours blue), a red dot on new ones until you stop on that frame; "
      "the strip follows the shot you stop on, not while playing; no ticks with the eye shut")

# someone you show saves again: you keep their old save until you take it
time.sleep(0.01)
write(drawing.layers_path(r, "abby"), [1030, 1040, 1044], rev=8)
d.inbox_check()
assert d.news == {"abby": {"sq050_0472": [1044]}} and 1044 not in d.ticks("shot")
d.take_news([("abby", "sq050_0472")])
assert 1044 in d.ticks("shot") and d.cam() == "shot"
print("ok: someone you already show saves again: you stay on the save you had until you click the red count")

# Dismiss all; remembered across Stop / Start; removed people never count
time.sleep(0.01)
write(drawing.layers_path(r73, "raj"), [1002, 1009], rev=2)
d.inbox_check(every_shot=True)
assert d.news == {"raj": {"sq050_0473": [1009]}}
d.dismiss_all()
assert d.news == {}
d2 = drawui.Drawer(player); d2.root = d.root
d2.inbox_check(every_shot=True)
assert d2.news == {}
d.set_linked("raj", False, "shot@sq050_0473")
time.sleep(0.01)
write(drawing.layers_path(r73, "raj"), [1002, 1009, 1011], rev=3)
d.inbox_check(every_shot=True)
assert d.news == {}
print("ok: Dismiss all clears it for you; what you've seen is remembered across Stop / Start; "
      "someone you took off a shot's list never counts there")

# other people's versions: pick an older one, view only; leaving Draw puts it back
row = d.person("abby")
vs = d.person_versions(row)
assert [v["number"] for v in vs][:1] == [8]
d.set_on(True)
write(os.path.join(os.path.dirname(drawing.layers_path(r, "abby")), "history", "layers_20260101_000000_000.json"),
      [1030], rev=6)
vs = d.person_versions(row)
d.view_person_version("abby", vs[-1]["path"])
assert d.person("abby")["old"] == 6 and d.old_versions_text() == "abby v6" and 1040 not in d.ticks()
assert d.shown_number(d.person("abby")) == 6
d.set_on(False)
assert d.person("abby").get("old") is None and 1040 in d.ticks()
print("ok: anyone's last saves are in their row's dropdown; an older one shows view-only until you leave Draw")

# ---------------------------------------------------------------- the strip and the player
panel_src = _source.source("drawui_panel")
init = panel_src[panel_src.index("    def __init__(self, drawer, keymap):"):panel_src.index("    def _section(")]
assert init.index("_build_colours") < init.index("_build_layers") < init.index('"Show"') < init.index('"Share"')
assert "setMinimumHeight(self.LAYERS_MIN_H)" in panel_src and "b_history" not in panel_src
assert "scroller.setWidget(inner)" in panel_src and "self.setMinimumHeight(self.MIN_H)" in panel_src
print("ok: b37: the strip never holds the window open (its contents scroll; it asks for 320 px and folds to fit)")
panel = drawui.DrawPanel(d, drawui.KeyMap({}))
assert panel._fit_height(1000) == [] and panel._fit_height(850) == []      # Share is folded to start with
panel.share_section["wanted"] = True
assert panel._fit_height(850) == ["share"] and sorted(panel._fit_height(700)) == ["share", "show"]
calls = []
panel.show_section["head"].setChecked = lambda v: calls.append(v)
panel._fit_height(700)
assert calls and all(type(v) is bool for v in calls), calls       # b37: PySide6 refuses None (found in the real player)
panel.share_section["forced"] = True
assert panel._fit_height(700) == ["show"]                                  # opened by hand: stays open
print("ok: the strip: people and layers under the pen and colours (never squeezed: three rows at least); "
      "Share folds first, then Show, when the window is short; a section you open by hand stays open")

b = _source.source("player_draw_button")
assert "QPushButton#inboxShow { background: #2f7fc1; color: #ffffff; font-weight: bold" in b
assert "QPushButton#inboxDismiss { background: #3a3d44; color: #f2f2f2" in b
assert "self.drawer.take_news(picks)" in b and "self.drawer.dismiss_all()" in b
assert "box.setChecked(shot[\"live\"])" in b
c = open(os.path.join(os.path.dirname(TESTS), "bgcache", "continuity", "ui.py")).read()
assert "def set_pencil(self, users)" in c and '"Drawings by %s"' in c
paint = _source.source("player_paint")
assert "OLD VERSION · %s · view only" in paint
print("ok: the list's Show (solid blue) and Dismiss all (light, bordered) are easy to see; your shot is ticked "
      "already; the grey pencil and the OLD VERSION tag are wired up")
profile.use(None)
