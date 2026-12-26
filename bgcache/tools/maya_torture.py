"""bgcache torture test: run a build through what users do, and do by accident,
in a real Maya, start to finish, and write down what happened.

Run it in an interactive Maya that is on an EMPTY, UNSAVED scene (it refuses
otherwise: it never touches a saved scene), from the Script Editor's Python tab:

    TORTURE_DIR = r"C:\\temp\\bgcache_torture"            # where the report goes (made if missing)
    BUILD = r"C:\\temp\\bgcache-windows-full.zip"         # optional: a download to test
    exec(open(r"C:\\temp\\maya_torture.py").read())

Without BUILD it tests the bgcache that's installed in this Maya.
It runs in a background thread, so Maya stays usable (don't use it meanwhile:
the test selects, keys, hides and deletes things in its own throwaway scene).
Results: TORTURE_DIR/torture_report.json and torture_report.txt.
Takes about ten minutes. At the end Maya is back on an empty scene, the
build's code is unloaded, and only your Maya is left running.

Each scenario is one thing a user might do. It PASSES when bgcache did the
right thing; FAILS when it didn't, or when anything wrote a Python error
(the Script Editor's history and the background Maya's log are both read
after every scenario). OBSERVED scenarios have no right answer yet: what
happened is written down for a person to judge.
"""
import ctypes
import glob
import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile

import maya.cmds as cmds
import maya.utils

import tempfile
HERE = globals().get("TORTURE_DIR") or os.path.join(tempfile.gettempdir(), "bgcache_torture")
os.makedirs(HERE, exist_ok=True)
BUILD = globals().get("BUILD")                  # None: test the installed bgcache
ONLY = globals().get("ONLY")                    # a list of scenario names, to run just those
ROOT = os.path.join(HERE, "bgcache_under_test")
REPORT = os.path.join(HERE, "torture_report.json")
TEXT = os.path.join(HERE, "torture_report.txt")
HISTORY = os.path.join(HERE, "torture_script_editor.log")
CAM, CAM_B = "|shotCam", "|camB"
FIRST, LAST = 1001, 1024

report = {"started": time.time(), "build": BUILD, "results": []}

EYES_ONLY = """
Still to check by eye (the test can't press keys or look at the player):
  [ ] Zoom: hold your 2D Pan/Zoom key (\\) and middle-drag / right-drag in the player; tap it; the wheel
  [ ] Draw while zoomed in; zoom out: the drawing sits where you drew it
  [ ] Draw strip > Share > Send to Maya on your shot: the drawings appear in Blue Pencil
  [ ] Hide selected / Show selected buttons: the orange arrow and its list; click a name to put it back
  [ ] Type a number in the onion Before / After and brush size boxes; Enter; space still plays
  [ ] A prop (plug-in shape) shows in the cache; environ / digimatte / dressing don't
  [ ] Writing size in the player on your screen
"""
SCENARIOS = []


def scenario(fresh=False, observed=False):
    """fresh: stop bgcache first and let the scenario start it itself."""
    def wrap(fn):
        SCENARIOS.append((fn.__name__, fn, fresh, observed))
        return fn
    return wrap


def main(fn):
    return maya.utils.executeInMainThreadWithResult(fn)


def save():
    with open(REPORT, "w") as handle:
        json.dump(report, handle, indent=1, default=str)


# ------------------------------------------------------------------ bgcache
def controller():
    import bgcache.controller as c
    return c


def k():
    return controller().get()


def paths():
    import bgcache.common as common
    return common.paths(k().session)


def read(name):
    import bgcache.common as common
    try:
        return common.read_json(paths()[name]) or {}
    except Exception:
        return {}


def status():
    return read("status")


def dirty():
    return sum(len(c.get("dirty") or []) for c in (status().get("cameras") or {}).values())


def versions(cam=CAM):
    return dict(((status().get("cameras") or {}).get(cam) or {}).get("versions") or {})


def worker_alive():
    proc = getattr(k(), "worker_proc", None)
    return bool(proc) and proc.poll() is None


def player_alive():
    proc = getattr(k(), "player_proc", None)
    return bool(proc) and proc.poll() is None


def log_lines():
    try:
        return open(paths()["log"], errors="replace").read().splitlines()
    except Exception:
        return []


def wait(test, seconds, every=0.3):
    t0 = time.time()
    while time.time() - t0 < seconds:
        try:
            if test():
                return round(time.time() - t0, 1)
        except Exception:
            pass
        time.sleep(every)
    return None


def wait_ready(seconds=180):
    took = wait(lambda: status().get("state", "").startswith("ready") or status().get("state") == "rendering", seconds)
    assert took is not None, "not ready after %ds: state %r" % (seconds, status().get("state"))
    return took


def wait_clean(seconds=90, cams=(CAM,)):
    def clean():
        st = status()
        have = st.get("cameras") or {}
        # a camera counts once frames have been made for it (with one frame, "nothing dirty" can
        # come before the frame is even queued)
        return st.get("state") == "ready" and all(c in have and not have[c].get("dirty") and have[c].get("versions")
                                                  for c in cams)
    took = wait(clean, seconds)
    assert took is not None, "frames still out of date after %ds: state %r, %d dirty" % (
        seconds, status().get("state"), dirty())
    return took


def wait_log(text, seconds, after):
    return wait(lambda: any(text in l for l in log_lines()[after:]), seconds)


def redone(action, frame, seconds=40):
    """Do it, and wait for that frame to be rendered again and everything to settle."""
    before = versions().get(str(frame))
    main(action)
    assert wait(lambda: versions().get(str(frame)) != before, seconds) is not None, \
        "frame %s was not re-rendered within %ds" % (frame, seconds)
    return wait_clean(120)


def picture(name):
    """With PICTURES = True: a grab of the screen, to look at the player."""
    if not globals().get("PICTURES"):
        return
    def grab():
        try:
            from PySide6 import QtWidgets
        except ImportError:
            from PySide2 import QtWidgets
        QtWidgets.QApplication.primaryScreen().grabWindow(0).save(os.path.join(HERE, "torture_%s.png" % name))
    try:
        main(controller().shelf_click)      # the player to the front
        time.sleep(2.5)
        main(grab)
    except Exception as error:
        report.setdefault("pictures", []).append("%s: %r" % (name, error))


def hidden_mayas():
    """How many background Mayas are running on this machine (any session):
    programs whose command line starts bgcache's worker."""
    try:
        if os.name == "nt":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"],
                                 stdout=subprocess.PIPE, universal_newlines=True, creationflags=0x08000000).stdout
        else:
            out = subprocess.run(["ps", "-eo", "args"], stdout=subprocess.PIPE, universal_newlines=True).stdout
    except Exception:  # can't list processes here: unknown
        return None
    return sum(1 for line in out.splitlines() if "bgcache.worker" in line and "maya" in line.lower()
               and "ps -eo" not in line)


def no_leftover_hidden_maya(seconds=60):
    """The background Mayas count is back to what it was before the test."""
    base = report.get("hidden_mayas_before")
    if base is None:
        return True
    return wait(lambda: (hidden_mayas() or 0) <= base, seconds, every=2) is not None


def start(wait_for_clean=True):
    main(controller().shelf_click)
    wait(lambda: getattr(k(), "worker_proc", None) is not None and k().running, 20)
    assert k().running, "Start did not start"
    took = wait_ready()
    if wait_for_clean and (status().get("cameras") or {}):
        wait_clean(120)
    return took


def stop(seconds=25):
    proc = getattr(k(), "worker_proc", None)
    player = getattr(k(), "player_proc", None)
    if k().running:
        main(controller().shelf_stop)
    assert wait(lambda: not k().running, 10) is not None, "Stop did not stop"
    for name, p in (("background Maya", proc), ("player", player)):
        if p is not None:
            assert wait(lambda: p.poll() is not None, seconds) is not None, "%s still running %ds after Stop" % (name, seconds)


def pick_cameras(checked, view=None):
    """What the player's camera menu writes."""
    import bgcache.common as common
    cur = read("cameras")
    cur.update({"checked": list(checked), "view": view or (checked[0] if checked else None)})
    common.write_json_atomic(paths()["cameras"], cur)


# ------------------------------------------------------------------ the scene
def build_scene(cameras=True, first=FIRST, last=LAST):
    cmds.file(new=True, force=True)
    cmds.playbackOptions(minTime=first, maxTime=last, animationStartTime=first, animationEndTime=last)
    cmds.currentTime(first)
    cube = cmds.polyCube(name="hero", w=4, h=4, d=4)[0]
    cmds.setKeyframe(cube, at="translateX", t=first, v=-8)
    cmds.setKeyframe(cube, at="translateX", t=last, v=8)
    cmds.polySphere(name="prop", r=2)
    cmds.setAttr("prop.translate", 6, 4, 0)
    if cameras:
        for name, pos in (("shotCam", (0, 3, 40)), ("camB", (25, 10, 35))):
            cam = cmds.rename(cmds.camera(name=name)[0], name)
            cmds.setAttr(cam + ".translate", *pos)
        cmds.setAttr("camB.rotateY", 35)
        panel = [p for p in cmds.getPanel(visiblePanels=True) if cmds.getPanel(typeOf=p) == "modelPanel"][0]
        cmds.lookThru(panel, "shotCam")
    cmds.select(clear=True)


def model_panel():
    return [p for p in cmds.getPanel(visiblePanels=True) if cmds.getPanel(typeOf=p) == "modelPanel"][0]


# ------------------------------------------------------------------ scenarios
@scenario(fresh=True)
def start_on_an_unsaved_scene():
    main(build_scene)
    took = start()
    frames = glob.glob(os.path.join(__import__("bgcache.common", fromlist=["x"]).frames_dir(k().session, CAM), "f.*.jpg"))
    assert len(frames) == LAST - FIRST + 1, "%d frames cached, expected %d" % (len(frames), LAST - FIRST + 1)
    assert player_alive() and worker_alive()
    return "ready in %ss, %d frames" % (took, len(frames))


@scenario()
def press_the_shelf_button_again_while_running():
    session, pid = k().session, k().worker_proc.pid
    main(controller().shelf_click)
    time.sleep(2)
    assert k().session == session and k().worker_proc.pid == pid, "a second session was started"
    return "same session, same background Maya"


@scenario()
def move_a_key():
    before = versions().get("1012")
    main(lambda: cmds.setKeyframe("hero", at="translateY", t=1012, v=6))
    assert wait(lambda: versions().get("1012") != before, 30) is not None, "frame 1012 was not re-rendered"
    return "re-rendered, clean again in %ss" % wait_clean()


@scenario()
def forty_key_edits_in_a_row():
    def edits():
        for i in range(40):
            cmds.setKeyframe("hero", at="translateY", t=1001 + (i * 7) % 24, v=random.uniform(-3, 8))
    return "re-rendered, clean again in %ss" % redone(edits, 1001)


@scenario()
def undo_and_redo():
    def go():
        for _ in range(5):
            cmds.undo()
        for _ in range(3):
            cmds.redo()
    return "re-rendered, clean again in %ss" % redone(go, 1010)


@scenario()
def delete_all_keys_of_a_channel():
    return "re-rendered, clean again in %ss" % redone(lambda: cmds.cutKey("hero", attribute="translateY", clear=True), 1001)


@scenario()
def scrub_the_timeline_fast():
    def go():
        for i in range(80):
            cmds.currentTime(FIRST + (i * 5) % (LAST - FIRST + 1))
    main(go)
    time.sleep(1)
    assert worker_alive() and player_alive()
    return "clean in %ss" % wait_clean(60)


@scenario()
def change_a_value_without_a_key_then_refresh():
    main(lambda: cmds.select("hero"))
    time.sleep(0.8)
    main(lambda: cmds.setAttr("hero.scaleZ", 3.0))
    main(lambda: cmds.select(clear=True))
    n = len(log_lines())
    said = []
    tell = k()._tell_player
    k()._tell_player = lambda text: (said.append(text), tell(text))
    try:
        main(k().refresh_display)
    finally:
        k()._tell_player = tell
    assert wait_log("message statics", 10, n) is not None, "Refresh sent nothing; it said %r" % said
    wait_clean()
    return said[-1] if said else "sent"


@scenario()
def refresh_eight_times_in_a_row():
    def go():
        for _ in range(8):
            k().refresh_display()
    main(go)
    time.sleep(1)
    return "clean in %ss" % wait_clean(60)


@scenario()
def refresh_with_nothing_changed_sends_nothing():
    n = len(log_lines())
    main(k().refresh_display)
    time.sleep(2.5)
    assert not any("message statics" in l for l in log_lines()[n:]), "Refresh re-rendered though nothing changed"
    return "nothing sent"


@scenario()
def change_the_viewport_then_refresh():
    n = len(log_lines())
    main(lambda: cmds.modelEditor(model_panel(), edit=True, wireframeOnShaded=True))
    main(k().refresh_display)
    assert wait_log("viewport settings refreshed", 10, n) is not None, "the viewport change did not arrive"
    main(lambda: cmds.modelEditor(model_panel(), edit=True, wireframeOnShaded=False))
    main(k().refresh_display)
    return "clean in %ss" % wait_clean(60)


@scenario()
def hide_and_show_an_object_then_refresh():
    for on in (False, True):
        n = len(log_lines())
        main(lambda: cmds.setAttr("prop.visibility", on))
        main(k().refresh_display)
        assert wait_log("message statics", 10, n) is not None, "hiding/showing did not arrive (visible=%s)" % on
    return "clean in %ss" % wait_clean(60)


@scenario()
def ctrl_h_and_shift_h_are_followed_without_refresh():
    said = []
    for what, act in (("hidden", lambda: (cmds.select("prop"), cmds.hide("prop"))),
                      ("shown", lambda: (cmds.showHidden("prop"), cmds.select(clear=True)))):
        main(lambda: cmds.select("prop"))
        time.sleep(0.6)
        n = len(log_lines())
        main(act)
        took = wait_log("message statics", 8, n)
        assert took is not None, "%s with the hotkey's command: nothing reached the background Maya" % what
        said.append("%s followed in %ss" % (what, took))
        wait_clean(60)
    return "; ".join(said)


@scenario()
def a_display_layer_switched_off_and_on_is_followed_without_refresh():
    main(lambda: (cmds.select("prop"), cmds.createDisplayLayer(name="tortureLayer", noRecurse=True), cmds.select(clear=True)))
    main(k().refresh_display)                 # a layer made after Start: Refresh sends it once
    time.sleep(2.5)
    wait_clean(60)
    said = []
    for on in (False, True):
        n = len(log_lines())
        main(lambda: cmds.setAttr("tortureLayer.visibility", on))
        took = wait_log("message statics", 8, n)
        assert took is not None, "layer visibility %s: nothing reached the background Maya" % on
        said.append("%s in %ss" % ("on" if on else "off", took))
        wait_clean(60)
    main(lambda: cmds.delete("tortureLayer"))
    return "layer " + ", ".join(said)


@scenario()
def shrink_and_grow_the_playback_range():
    main(lambda: cmds.playbackOptions(minTime=1006, maxTime=1015))
    time.sleep(1.5)
    main(lambda: cmds.playbackOptions(minTime=FIRST, maxTime=LAST))
    time.sleep(1.5)
    main(lambda: cmds.playbackOptions(maxTime=LAST + 8, animationEndTime=LAST + 8))      # past the shot
    time.sleep(3)
    grown = status().get("end")
    main(lambda: cmds.playbackOptions(maxTime=LAST, animationEndTime=LAST))
    time.sleep(3)
    wait_clean(90)
    return "shot end went to %s and back to %s" % (grown, status().get("end"))


@scenario()
def pause_edit_resume():
    main(lambda: k().toggle_pause(True))
    time.sleep(1)
    main(lambda: cmds.setKeyframe("hero", at="rotateY", t=1008, v=45))
    time.sleep(4)
    held = dirty()
    main(lambda: k().toggle_pause(False))
    took = wait_clean(90)
    assert held > 0, "frames were re-rendered while paused"
    return "%d frames waited while paused; clean %ss after resume" % (held, took)


@scenario()
def re_render_all():
    before = versions().get("1001")
    main(k().rerender_all)
    assert wait(lambda: versions().get("1001") != before, 30) is not None, "frame 1001 was not redone"
    return "clean in %ss" % wait_clean(90)


@scenario()
def tick_a_second_camera_in_the_player():
    pick_cameras([CAM, CAM_B], CAM)
    took = wait_clean(120, cams=(CAM, CAM_B))
    import bgcache.common as common
    frames = glob.glob(os.path.join(common.frames_dir(k().session, CAM_B), "f.*.jpg"))
    assert len(frames) == LAST - FIRST + 1, "camB has %d frames" % len(frames)
    return "both cameras cached in %ss" % took


@scenario()
def move_a_cached_camera_without_keys():
    n = len(log_lines())
    main(lambda: cmds.setAttr("camB.translateY", 14))
    assert wait_log("message statics", 10, n) is not None, "the camera move was not sent"
    return "sent by itself; clean in %ss" % wait_clean(90, cams=(CAM, CAM_B))


@scenario(observed=True)
def rename_a_cached_camera():
    main(lambda: cmds.rename("camB", "camB_renamed"))
    time.sleep(3)
    main(k().refresh_display)
    time.sleep(3)
    out = "state %r; background Maya %s; note %r; question %r" % (
        status().get("state"), "alive" if worker_alive() else "DEAD", read("refresh_note").get("note"),
        (read("refresh_note").get("ask") or {}).get("changes"))
    main(lambda: cmds.rename("camB_renamed", "camB"))
    assert worker_alive() and player_alive()
    return out


@scenario(observed=True)
def delete_a_cached_camera():
    main(lambda: cmds.delete("camB"))
    time.sleep(3)
    main(k().refresh_display)
    time.sleep(3)
    ask = (read("refresh_note").get("ask") or {}).get("changes")
    assert worker_alive() and player_alive(), "something died after deleting a cached camera"
    pick_cameras([CAM], CAM)
    return "state %r; Refresh asked about: %r" % (status().get("state"), ask)


@scenario()
def add_a_reference_refresh_asks_then_reload():
    ref = os.path.join(HERE, "torture_ref.ma").replace("\\", "/")
    def make():
        ball = cmds.polyTorus(name="refThing", r=3)[0]
        cmds.select(ball)
        cmds.file(ref, force=True, type="mayaAscii", exportSelected=True)
        cmds.delete(ball)
        cmds.file(ref, reference=True, namespace="extra")
        cmds.select(clear=True)
    main(make)
    assert wait(lambda: "reference" in (read("refresh_note").get("note") or ""), 8) is not None, \
        "no note next to Refresh after adding a reference: %r" % read("refresh_note")
    main(k().refresh_display)
    assert wait(lambda: (read("refresh_note").get("ask") or {}).get("changes"), 8) is not None, "Refresh did not ask to reload"
    asked = read("refresh_note")["ask"]["changes"]
    n = len(log_lines())
    main(k().reload_scene)
    assert wait_log("scene reloaded", 90, n) is not None, "the reload did not finish"
    wait_clean(120)
    assert not read("refresh_note").get("note") and not read("refresh_note").get("ask"), "the note stayed after the reload"
    return "asked about %s; reloaded; note cleared" % ", ".join(asked)


@scenario()
def reload_scene_twice_at_once():
    n = len(log_lines())
    main(lambda: (k().reload_scene(), k().reload_scene()))
    assert wait_log("scene reloaded", 120, n) is not None, "no reload finished"
    time.sleep(3)
    took = wait_clean(150)
    assert worker_alive()
    return "%d reloads done; clean in %ss" % (sum("scene reloaded" in l for l in log_lines()[n:]), took)


@scenario()
def refresh_while_reloading():
    n = len(log_lines())
    main(lambda: (k().reload_scene(), k().refresh_display()))
    assert wait_log("scene reloaded", 120, n) is not None, "the reload did not finish"
    return "clean in %ss" % wait_clean(150)


@scenario()
def select_five_hundred_things():
    def go():
        made = [cmds.spaceLocator()[0] for _ in range(500)]
        cmds.select(made)
        return made
    made = main(go)
    time.sleep(2)
    main(lambda: (cmds.select(clear=True), cmds.delete(made)))
    time.sleep(2)
    assert worker_alive() and player_alive()
    return "selected and deleted 500 locators; state %r" % status().get("state")


@scenario()
def show_selected_in_the_cache_with_nothing_selected():
    main(lambda: cmds.select(clear=True))
    main(lambda: k().cache_selected(True))
    time.sleep(1)
    assert worker_alive()
    return "asked to select something first"


@scenario()
def remove_and_show_selected_in_the_cache():
    n = len(log_lines())
    main(lambda: (cmds.select("prop"), k().cache_selected(False)))
    assert wait_log("removed: prop", 10, n) is not None, "Remove selected did not reach the background Maya"
    wait_clean(60)
    n = len(log_lines())
    main(lambda: (cmds.select("prop"), k().cache_selected(True)))
    assert wait_log("message assets", 10, n) is not None
    main(lambda: cmds.select(clear=True))
    return "removed, then shown again; clean in %ss" % wait_clean(60)


@scenario()
def hide_in_the_player_lists_it_and_a_click_puts_it_back():
    lists = lambda: read("cache_lists")
    n = len(log_lines())
    main(lambda: (cmds.select("prop"), k().cache_selected(False), cmds.select(clear=True)))
    assert wait(lambda: lists().get("hidden") == ["|prop"], 8) is not None, "the Hidden list has %r" % lists().get("hidden")
    assert wait_log("removed: prop", 10, n) is not None
    picture("hidden_list")
    n = len(log_lines())
    main(lambda: k().cache_forget(["|prop"]))
    assert wait(lambda: lists().get("hidden") == [], 8) is not None, "still listed after putting it back"
    assert wait_log("message assets", 10, n) is not None
    return "listed as hidden, then put back; clean in %ss" % wait_clean(60)


@scenario()
def restart_keeps_what_was_hidden_and_stop_forgets_it():
    main(lambda: (cmds.select("prop"), k().cache_selected(False), cmds.select(clear=True)))
    assert wait(lambda: read("cache_lists").get("hidden") == ["|prop"], 8) is not None
    old = k().worker_proc
    main(controller().shelf_restart)
    assert wait(lambda: k().running and getattr(k(), "worker_proc", None) not in (None, old), 40) is not None
    wait_ready()
    kept = read("cache_lists").get("hidden")
    assert kept == ["|prop"], "after Restart the Hidden list is %r" % kept
    stop()
    start()
    after = read("cache_lists").get("hidden")
    assert after == [], "after Stop and Start the Hidden list is %r" % after
    return "Restart kept it; Stop forgot it"


@scenario()
def two_hundred_random_actions():
    random.seed(7)
    def act(i):
        what = random.choice(("key", "key", "key", "time", "hide", "refresh", "select", "unkeyed", "range"))
        if what == "key":
            cmds.setKeyframe("hero", at=random.choice(("translateY", "rotateZ", "scaleX")),
                             t=random.randint(FIRST, LAST), v=random.uniform(-5, 5))
        elif what == "time":
            cmds.currentTime(random.randint(FIRST, LAST))
        elif what == "hide":
            cmds.setAttr("prop.visibility", random.random() > 0.5)
        elif what == "refresh":
            k().refresh_display()
        elif what == "select":
            cmds.select(random.choice(("hero", "prop", "shotCam")))
        elif what == "unkeyed":
            cmds.setAttr("prop.translateZ", random.uniform(-4, 4))
        elif what == "range":
            a = random.randint(FIRST, LAST - 4)
            cmds.playbackOptions(minTime=a, maxTime=random.randint(a + 2, LAST))
    for i in range(200):
        main(lambda: act(i))
        time.sleep(0.03)
    main(lambda: (cmds.playbackOptions(minTime=FIRST, maxTime=LAST), cmds.setAttr("prop.visibility", True),
                  cmds.select(clear=True), k().refresh_display()))
    time.sleep(2)
    took = wait_clean(180)
    assert worker_alive() and player_alive()
    return "all 200 done; clean in %ss" % took


@scenario()
def the_player_is_closed_then_the_shelf_button_pressed():
    old = k().player_proc
    old.terminate()
    assert wait(lambda: old.poll() is not None, 10) is not None
    time.sleep(1)
    main(controller().shelf_click)
    assert wait(lambda: player_alive() and k().player_proc is not old, 20) is not None, "the player did not reopen"
    assert worker_alive(), "the background Maya went with the player"
    return "player reopened; background Maya kept running"


@scenario()
def the_background_maya_dies_then_restart():
    proc = k().worker_proc
    pid = proc.pid
    common_ = __import__("bgcache.common", fromlist=["x"])
    common_.kill_tree(proc)                  # as a crash would: the launcher and the Maya it started
    assert wait(lambda: proc.poll() is not None, 10) is not None, "the background Maya didn't end when killed"
    assert no_leftover_hidden_maya(20), "the killed background Maya is still running (%s left)" % hidden_mayas()
    assert wait(lambda: "error" in (status().get("state") or ""), 15) is not None, \
        "nothing said the background Maya had gone: state %r" % status().get("state")
    said = status().get("state")
    main(controller().shelf_restart)
    assert wait(lambda: k().running and getattr(k(), "worker_proc", None) not in (None, proc), 40) is not None, \
        "Restart did not start a new background Maya"
    wait_ready()
    wait_clean(150)
    return "player was told (%s); Restart worked" % said


@scenario(fresh=True)
def stop_while_it_is_still_starting():
    main(build_scene)
    main(controller().shelf_click)
    wait(lambda: getattr(k(), "worker_proc", None) is not None, 20)
    proc = k().worker_proc
    time.sleep(4)
    main(controller().shelf_stop)
    assert wait(lambda: not k().running, 10) is not None
    assert wait(lambda: proc.poll() is not None, 60) is not None, "the half-started background Maya was left running"
    assert no_leftover_hidden_maya(), "a background Maya is still running after Stop (%s)" % hidden_mayas()
    return "stopped cleanly 4s into the start"


@scenario(fresh=True)
def stop_and_start_again_straight_away():
    main(build_scene)
    start()
    stop()
    took = start()
    return "second start ready in %ss" % took


@scenario()
def file_new_while_running():
    proc, player = k().worker_proc, k().player_proc
    main(lambda: cmds.file(new=True, force=True))
    assert wait(lambda: not k().running, 15) is not None, "bgcache kept running after File > New"
    assert wait(lambda: proc.poll() is not None, 30) is not None, "the background Maya was left running after File > New"
    wait(lambda: player.poll() is not None, 30)
    return "stopped by itself; player %s" % ("closed" if player.poll() is not None else "LEFT OPEN")


def make_layer(name):
    cmds.select("hero")
    cmds.animLayer(name, addSelectedObjects=True)
    cmds.setKeyframe("hero", attribute="translateY", animLayer=name, time=FIRST, value=0)
    cmds.setKeyframe("hero", attribute="translateY", animLayer=name, time=1012, value=5)
    cmds.select(clear=True)


def skipped_curves(after):
    return [l for l in log_lines()[after:] if "no curve for" in l]


@scenario(fresh=True)
def an_animation_layer_that_was_there_at_start():
    main(build_scene)
    main(lambda: make_layer("tortureLayerA"))
    start()
    n = len(log_lines())
    took = redone(lambda: cmds.setKeyframe("hero", attribute="translateY", animLayer="tortureLayerA",
                                           time=1012, value=9), 1012)
    assert not skipped_curves(n), "the layer's key was skipped: %s" % skipped_curves(n)[:2]
    said = ["a key on the layer re-rendered (clean in %ss)" % took]
    for flag, value in (("mute", True), ("mute", False), ("weight", 0.5)):
        n = len(log_lines())
        before = versions().get("1012")
        main(lambda: cmds.animLayer("tortureLayerA", edit=True, **{flag: value}))
        assert wait_log("animation layer tortureLayerA: ", 8, n) is not None, "%s %s was not followed" % (flag, value)
        assert wait(lambda: versions().get("1012") != before, 30) is not None, "no re-render after %s %s" % (flag, value)
        wait_clean(90)
        said.append("%s %s followed" % (flag, value))
    return "; ".join(said)


@scenario()
def an_animation_layer_made_after_start_asks_for_a_reload():
    main(lambda: make_layer("tortureLayerB"))
    assert wait(lambda: "animation layer" in (read("refresh_note").get("note") or ""), 8) is not None, \
        "no note next to Refresh after making a layer: %r" % read("refresh_note")
    main(k().refresh_display)
    assert wait(lambda: (read("refresh_note").get("ask") or {}).get("changes"), 8) is not None, "Refresh did not ask to reload"
    asked = read("refresh_note")["ask"]["changes"]
    assert any("animation layer" in c for c in asked), "asked about %s" % asked
    n = len(log_lines())
    main(k().reload_scene)
    assert wait_log("scene reloaded", 90, n) is not None, "the reload did not finish"
    wait_clean(120)
    n = len(log_lines())
    took = redone(lambda: cmds.setKeyframe("hero", attribute="translateY", animLayer="tortureLayerB",
                                           time=1012, value=-6), 1012)
    assert not skipped_curves(n), "after the reload the layer's key was still skipped"
    return "asked about %s; after the reload its keys follow (clean in %ss)" % (", ".join(asked), took)


@scenario()
def zoom_in_the_player_draws_the_picture_bigger():
    """The player's zoom (0.9.0b26), drawn with this Maya's own Qt: the
    picture and drawings grow, the overlays and the cache bar stay put."""
    def check():
        from bgcache import player_paint, player_input, zoom as Z
        from bgcache.player_common import QtGui, QtCore
        Fake = type("Fake", (player_paint.PaintMixin, player_input.InputMixin), {})
        f = Fake()
        f.zoom, f.gate_mask, f.paused = Z.Zoom(), False, False
        f.drawer = type("D", (object,), {"on": False, "paint_paper": lambda s, p, t: None,
                                         "paint": lambda s, p, t, fr: None})()
        img = QtGui.QImage(960, 540, QtGui.QImage.Format_RGB32)
        img.fill(QtGui.QColor(200, 0, 0))
        pp = QtGui.QPainter(img)
        pp.fillRect(430, 220, 100, 100, QtGui.QColor(255, 255, 255))
        pp.end()

        def render():
            canvas = QtGui.QImage(1000, 600, QtGui.QImage.Format_RGB32)
            canvas.fill(QtGui.QColor(0, 0, 0))
            p = QtGui.QPainter(canvas)
            fit = f._paint_frame(p, QtCore.QRect(0, 0, 1000, 560), img, True, 1001, False)
            p.end()
            return canvas, fit
        c1, fit1 = render()
        probe = (fit1.center().x() + 80, fit1.center().y())
        before = QtGui.QColor(c1.pixel(*probe)).green() < 60
        f.zoom.zoom_at((fit1.center().x(), fit1.center().y()), 2.0, f._fit_rect)
        c2, fit2 = render()
        after = QtGui.QColor(c2.pixel(*probe)).green() > 200
        bar = all(QtGui.QColor(c2.pixel(x, 580)).name() == "#000000" for x in (5, 500, 995))
        return before, after, (fit1.width(), fit1.height()) == (fit2.width(), fit2.height()), bar, \
            f.last_target.width() == 2 * fit1.width()
    before, after, overlays, bar, drawings = main(check)
    assert before and after, "the zoomed picture isn't bigger (before %s, after %s)" % (before, after)
    assert overlays and bar, "the overlays or the cache bar moved while zoomed"
    assert drawings, "drawings aren't zoomed with the picture"
    return "picture and drawings 2x, overlays and cache bar in place"


@scenario()
def send_to_maya_puts_drawings_in_blue_pencil():
    """Send to Maya (0.9.0b26-27): straight into Blue Pencil; on Maya 2024 by
    filling in its import window. A window left open is closed after 12 s
    so the test can't hang, and counts as a failure."""
    zpath = os.path.join(HERE, "torture_blue_pencil.zip")

    def make_zip():
        from bgcache import drawing
        from bgcache.player_common import QtGui, QtCore
        stem = "torture_blue_pencil"
        png = QtGui.QImage(drawing.BP_SIZE, drawing.BP_SIZE, QtGui.QImage.Format_ARGB32_Premultiplied)
        png.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(png)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 120, 0), 12))
        p.drawLine(100, 100, 900, 700)
        p.end()
        data = QtCore.QByteArray()
        buf = QtCore.QBuffer(data)
        buf.open(QtCore.QIODevice.WriteOnly)
        png.save(buf, "PNG")
        buf.close()
        cam = CAM.strip("|")
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("%s/%s_ink_%d.png" % (stem, cam, FIRST), bytes(data.data()))
            z.writestr("%s/%s.xml" % (stem, stem), drawing.bp_xml(cam, [("ink", True, [(FIRST, "%s_ink_%d.png" % (cam, FIRST))])]))
    main(make_zip)
    told, closed = [], []

    def send():
        from bgcache.player_common import QtWidgets, QtCore

        def safety():
            for w in QtWidgets.QApplication.topLevelWidgets():
                if w.isVisible() and isinstance(w, QtWidgets.QFileDialog) and "pencil" in (w.windowTitle() or "").lower():
                    closed.append(w.windowTitle())
                    w.reject()
        QtCore.QTimer.singleShot(12000, safety)
        tell = k()._tell_player
        k()._tell_player = lambda text: (told.append(text), tell(text))
        try:
            k().blue_pencil_import(zpath, direct=True)
        finally:
            k()._tell_player = tell
    main(send)
    nodes = main(lambda: [n for n in cmds.ls() if "luePencil" in n])
    version = main(lambda: cmds.about(version=True))
    assert not closed, "Blue Pencil's import window stayed open (closed by the test after 12 s); Maya %s" % version
    assert told and told[-1] == "Sent to Blue Pencil in your Maya", "the player was told: %r" % told
    return "in Blue Pencil (Maya %s): %s" % (version, ", ".join(nodes[:3]) or "no nodes listed")


@scenario(fresh=True)
def start_with_only_mayas_own_cameras():
    main(lambda: build_scene(cameras=False))
    main(controller().shelf_click)
    wait(lambda: k().running, 20)
    took = wait(lambda: (status().get("state") or "").startswith("ready"), 180)
    assert took is not None, "never got ready: %r" % status().get("state")
    assert worker_alive() and player_alive()
    return "ready in %ss; state %r; cameras offered: %s" % (
        took, status().get("state"), [c.get("label") for c in (k().cfg.get("cameras") or [])])


@scenario(fresh=True)
def a_one_frame_shot():
    main(lambda: build_scene(first=1001, last=1001))
    start()
    assert "1001" in versions(), "frame 1001 was not cached: %s" % sorted(versions())
    return "state %r, frames %s" % (status().get("state"), sorted(versions()))


@scenario(fresh=True)
def a_shot_that_starts_before_frame_zero():
    main(lambda: build_scene(first=-10, last=5))
    start()
    wait(lambda: len(versions()) >= 16, 60)      # start() can return before the camera is in the status
    got = sorted(int(f) for f in versions())
    assert got == list(range(-10, 6)), "frames cached: %s" % got
    return "16 frames, -10 to 5"



# ------------------------------------------------------------------ image planes (b33) and edit order
def _png(path, rgb=(200, 120, 40), w=64, h=36):
    import struct, zlib
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    with open(path, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def _refresh():
    main(lambda: k().refresh_display())


@scenario()
def a_free_image_plane_made_after_start():
    img = _png(os.path.join(HERE, "torture_card.png"))
    n = len(log_lines())
    def make():
        tr = cmds.rename(cmds.imagePlane(fileName=img)[0], "tortureCard")
        cmds.setAttr(tr + ".translate", 0, 2, -5)
        return tr
    main(make)
    _refresh()
    assert wait_log("image plane tortureCard added (free", 60, n) is not None, "the free plane was not copied"
    took = wait_clean(90)
    n = len(log_lines())
    main(lambda: cmds.delete("tortureCard"))
    _refresh()
    assert wait_log("image plane tortureCard removed", 60, n) is not None, "deleting it was not followed"
    return "copied by Refresh, clean in %ss; deleting it followed" % took


@scenario()
def a_free_image_plane_under_a_group():
    img = _png(os.path.join(HERE, "torture_card2.png"), (40, 120, 200))
    n = len(log_lines())
    def make():
        grp = cmds.group(empty=True, name="tortureCards")
        cmds.setAttr(grp + ".translateY", 3)
        tr = cmds.rename(cmds.imagePlane(fileName=img)[0], "tortureCard2")
        cmds.parent(tr, grp)
    main(make)
    _refresh()
    line = wait_log("image plane tortureCard2 added (free, under", 60, n)
    assert line is not None, "the grouped free plane was not copied under its group: %s" % [
        l for l in log_lines()[n:] if "image plane" in l or "tortureCard" in l][-3:]
    took = wait_clean(90)
    main(lambda: cmds.delete("tortureCards"))
    _refresh()
    return "copied under its group, clean in %ss" % took


@scenario()
def a_camera_image_plane_made_after_start():
    img = _png(os.path.join(HERE, "torture_plate.png"), (90, 160, 90))
    n = len(log_lines())
    def make():
        shape = cmds.listRelatives("shotCam", shapes=True, type="camera", fullPath=True)[0]
        cmds.rename(cmds.imagePlane(camera=shape, fileName=img)[0], "torturePlate")
    main(make)
    _refresh()
    assert wait_log("image plane torturePlate added on", 60, n) is not None, "the camera plane was not copied"
    took = wait_clean(90)
    n = len(log_lines())
    main(lambda: cmds.delete("torturePlate"))
    _refresh()
    assert wait_log("image plane torturePlate removed", 60, n) is not None, "deleting it was not followed"
    return "copied by Refresh, clean in %ss; deleting it followed" % took


EDL = """TITLE: torture
FCM: NON-DROP FRAME

001  A030_C002 V     C        01:00:00:00 01:00:02:00 00:00:00:00 00:00:02:00
* FROM CLIP NAME: sq010_0030_anim_v012.mov
002  A010_C001 V     C        01:00:00:00 01:00:02:00 00:00:02:00 00:00:04:00
* FROM CLIP NAME: sq010_0010_anim_v003.mov
003  AX       AA     C        00:00:00:00 00:00:04:00 00:00:00:00 00:00:04:00
004  A020_C005 V     C        01:00:00:00 01:00:01:12 00:00:04:00 00:00:05:12
* FROM CLIP NAME: sq010_0020_layout_v001.mov
005  A030_C002 V     C        01:00:02:00 01:00:03:00 00:00:05:12 00:00:06:12
* FROM CLIP NAME: sq010_0030_anim_v012.mov
"""


def _xmeml(names):
    items = "".join('<clipitem id="c%d"><name>%s</name><start>%d</start><end>%d</end><in>0</in><out>%d</out>'
                    '<file id="f%d"><name>%s</name><pathurl>file:///E:/movies/%s</pathurl></file></clipitem>'
                    % (i, n, i * 48, i * 48 + 48, 48, i, n, n) for i, n in enumerate(names))
    audio = '<clipitem id="a1"><name>sq010_0099_temp_music.wav</name><start>0</start><end>200</end></clipitem>'
    return ('<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE xmeml><xmeml version="4"><sequence id="s1">'
            '<name>torture cut</name><rate><timebase>24</timebase></rate><media>'
            '<video><track>%s</track></video><audio><track>%s</track></audio></media></sequence></xmeml>'
            % (items, audio))


def _fcpxml(names):
    clips = "".join('<asset-clip ref="r%d" name="%s" offset="%d/24s" duration="48/24s"/>' % (i, n, i * 48)
                    for i, n in enumerate(names))
    return ('<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE fcpxml><fcpxml version="1.10"><library><event>'
            '<project name="torture"><sequence><spine>%s</spine></sequence></project></event></library></fcpxml>'
            % clips)


@scenario()
def edit_order_from_edl_premiere_resolve_and_fcpx():
    from bgcache.continuity import edit_order
    pattern = r"(?P<shot>sq\d+_\d{4})"
    shots = ["sq010_0010", "sq010_0020", "sq010_0030", "sq010_0040"]
    folder = os.path.join(HERE, "edits")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    cut = ["sq010_0030_anim_v012.mov", "sq010_0010_anim_v003.mov", "sq010_0020_layout_v001.mov",
           "sq010_0030_anim_v012.mov"]
    files = {"torture.edl": EDL, "premiere.xml": _xmeml(cut), "resolve.xml": _xmeml(cut).replace(
        '<xmeml version="4">', '<xmeml version="5">'), "fcpx.fcpxml": _fcpxml(cut)}
    want = ["sq010_0030", "sq010_0010", "sq010_0020", "sq010_0040"]
    got = {}
    for name, text in files.items():
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        got[name] = edit_order.sort_shots(list(shots), path, pattern)
    bad = dict((n, g) for n, g in got.items() if g != want)
    assert not bad, "wrong order: %s" % bad
    time.sleep(1.1)                                  # a newer export of the same file is read again
    path = os.path.join(folder, "premiere.xml")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(_xmeml(["sq010_0040_anim_v001.mov"] + cut))
    again = edit_order.sort_shots(list(shots), path, pattern)
    assert again[0] == "sq010_0040", "a changed export was not read again: %s" % again
    broken = os.path.join(folder, "broken.xml")
    with open(broken, "w") as handle:
        handle.write("<xmeml><sequence>")
    fallback = edit_order.sort_shots(list(shots), broken, pattern)
    assert fallback == shots, "a broken export did not fall back to name order: %s" % fallback
    return "EDL, Premiere XML, Resolve XML, FCPX all %s; re-read on change; broken file falls back" % (
        " > ".join(s[-4:] for s in want))



@scenario(fresh=True)
def repainted_skin_weights_ask_for_a_reload():
    def make():
        build_scene()
        cyl = cmds.polyCylinder(name="tortureArm", h=8, sy=8)[0]
        cmds.select(clear=True)
        j1 = cmds.joint(name="tortureJ1", p=(0, -4, 0))
        j2 = cmds.joint(name="tortureJ2", p=(0, 4, 0))
        cmds.skinCluster(j1, j2, cyl, name="tortureSkin", toSelectedBones=True)
        cmds.select(clear=True)
    main(make)
    start()
    def paint():
        cmds.skinPercent("tortureSkin", "tortureArm.vtx[0:20]", transformValue=[("tortureJ2", 1.0)])
    main(paint)
    assert wait(lambda: "skin weights" in (read("refresh_note").get("note") or ""), 15) is not None, \
        "no note: %r" % read("refresh_note")
    asked = main(lambda: k().changed_structure())
    assert "skin weights repainted" in asked, asked
    t0 = time.time()
    main(lambda: [cmds.skinPercent("tortureSkin", "tortureArm.vtx[%d]" % i, transformValue=[("tortureJ1", 0.5)])
                  for i in range(60)])
    took = time.time() - t0
    return "note %r; Refresh would ask: %s; 60 more weight edits took %.2fs" % (
        read("refresh_note").get("note"), asked, took)


# ------------------------------------------------------------------ running
def errors_since(marks):
    """New Python errors in the Script Editor's history and the background Maya's log."""
    found = []
    try:
        text = open(HISTORY, errors="replace").read()
        new, marks["history"] = text[marks.get("history", 0):], len(text)
        for line in new.splitlines():
            if ("# Error" in line or "Traceback (most recent" in line) and "torture" not in line:
                found.append("your Maya: " + line.strip()[:220])
    except Exception:
        pass
    try:
        path = paths()["log"]
        text = open(path, errors="replace").read()
        key = "log:" + path
        new, marks[key] = text[marks.get(key, 0):], len(text)
        for line in new.splitlines():
            if "Traceback (most recent" in line or line.startswith("# Error") or "Error: line" in line:
                found.append("background Maya: " + line.strip()[:220])
    except Exception:
        pass
    return found[:6]


def setup():
    if cmds.file(q=True, sceneName=True):
        raise RuntimeError("a saved scene is open: this test only runs on an empty, unsaved scene")
    if BUILD:
        for m in sorted(m for m in sys.modules if m == "bgcache" or m.startswith("bgcache.")):
            del sys.modules[m]
        shutil.rmtree(ROOT, ignore_errors=True)
        with zipfile.ZipFile(BUILD) as z:
            z.extractall(ROOT)
        found = glob.glob(os.path.join(ROOT, "**", "bgcache", "__init__.py"), recursive=True)
        if not found:
            raise RuntimeError("no bgcache/ folder in %s" % BUILD)
        sys.path[:] = [p for p in sys.path if os.path.normcase(HERE) not in os.path.normcase(p)]
        sys.path.insert(0, os.path.dirname(os.path.dirname(sorted(found, key=len)[0])))
    import bgcache
    init = os.path.join(os.path.dirname(bgcache.__file__), "__init__.py")
    try:
        on_disk = [l.split('"')[1] for l in open(init) if l.startswith("__version__")][0]
    except Exception:  # a .pyc-only install: nothing to compare
        on_disk = bgcache.__version__
    if on_disk != bgcache.__version__:
        raise RuntimeError("this Maya is running bgcache %s but %s is installed: quit Maya, open it again, "
                           "and run this test again" % (bgcache.__version__, on_disk))
    if controller().get().running:
        raise RuntimeError("bgcache is running: Stop it first (shelf button, right-click > Stop), then run this again")
    controller().get()        # made here, on Maya's main thread: its timers only run when made there
    report["version"] = bgcache.__version__
    report["package"] = os.path.dirname(bgcache.__file__)
    report["edition"] = "Full" if os.path.isdir(os.path.join(os.path.dirname(bgcache.__file__), "continuity")) else "Simple"
    report["hidden_mayas_before"] = hidden_mayas()
    report["was"] = {"history": cmds.scriptEditorInfo(query=True, writeHistory=True),
                     "file": cmds.scriptEditorInfo(query=True, historyFilename=True)}
    open(HISTORY, "w").close()
    cmds.scriptEditorInfo(historyFilename=HISTORY, writeHistory=True)


def cleanup():
    said = []
    try:
        if k().running:
            controller().shelf_stop()
    except Exception as error:
        said.append("stop: %r" % error)
    try:
        was = report.get("was") or {}
        cmds.scriptEditorInfo(writeHistory=bool(was.get("history")))
        if was.get("file"):
            cmds.scriptEditorInfo(historyFilename=was["file"])
    except Exception as error:
        said.append("history: %r" % error)
    cmds.file(new=True, force=True)
    if BUILD:
        sys.path[:] = [p for p in sys.path if os.path.normcase(HERE) not in os.path.normcase(p)]
        for m in sorted(m for m in sys.modules if m == "bgcache" or m.startswith("bgcache.")):
            del sys.modules[m]
    return "; ".join(said) or "empty scene%s" % (", test code unloaded" if BUILD else "")


def write_text():
    rows = report["results"]
    count = lambda what: sum(1 for r in rows if r["result"] == what)
    out = ["bgcache %s (%s) torture test, %s" % (report.get("version"), report.get("edition"), time.strftime("%Y-%m-%d %H:%M")),
           "%d passed, %d failed, %d observed, in %d min" % (count("PASS"), count("FAIL"), count("OBSERVED"),
                                                              round((time.time() - report["started"]) / 60.0)), ""]
    for r in rows:
        out.append("%-8s %-52s %5.1fs  %s" % (r["result"], r["name"].replace("_", " "), r["seconds"], r.get("said", "")))
        for e in r.get("errors") or []:
            out.append("           ! " + e)
    out += ["", "background Mayas running: %s before the test, %s after" % (report.get("hidden_mayas_before"),
                                                                       report.get("hidden_mayas_after")),
            "left running at the end: %s" % ", ".join(report.get("left_running") or ["?"]), report.get("cleanup", "")]
    with open(TEXT, "w") as handle:
        handle.write("\n".join(out) + "\n")


def run():
    marks = {}
    try:
        main(setup)
        for name, fn, fresh, observed in SCENARIOS:
            if ONLY and name not in ONLY:
                continue
            row = {"name": name, "result": "PASS", "seconds": 0.0}
            t0 = time.time()
            try:
                if fresh and k().running:
                    stop()
                elif not fresh and not k().running:
                    main(build_scene)
                    start()
                errors_since(marks)                      # only this scenario's errors count
                row["said"] = fn() or ""
                if observed:
                    row["result"] = "OBSERVED"
            except AssertionError as error:
                row["result"], row["said"] = "FAIL", str(error)
            except Exception:
                row["result"], row["said"] = "FAIL", traceback.format_exc()[-700:]
            time.sleep(1.0)
            row["errors"] = errors_since(marks)
            if row["errors"] and row["result"] == "PASS":
                row["result"] = "FAIL"
                row["said"] = (row.get("said") or "") + " (but Python errors were written, below)"
            row["seconds"] = round(time.time() - t0, 1)
            report["results"].append(row)
            save()
        try:
            stop()
        except AssertionError as error:
            report["final_stop"] = str(error)
        time.sleep(3)
        tl = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], stdout=subprocess.PIPE, universal_newlines=True,
                            creationflags=0x08000000).stdout if os.name == "nt" else \
            subprocess.run(["ps", "-eo", "comm"], stdout=subprocess.PIPE, universal_newlines=True).stdout
        report["hidden_mayas_after"] = hidden_mayas()
        report["left_running"] = sorted(l.split(",")[0].strip('"') for l in tl.splitlines() if "maya" in l.lower())
    except Exception:
        report["crashed"] = traceback.format_exc()[-1500:]
    finally:
        try:
            report["cleanup"] = main(cleanup)
        except Exception as error:
            report["cleanup"] = "cleanup failed: %r" % error
        report["finished"] = True
        save()
        try:
            write_text()
            with open(TEXT) as handle:
                text = handle.read() + EYES_ONLY
            maya.utils.executeDeferred(lambda: print("\n" + text))
        except Exception as error:
            report["text_error"] = repr(error)
            save()


if os.path.isfile(REPORT):
    os.remove(REPORT)
threading.Thread(target=run, daemon=True).start()
print("bgcache torture test started (%d scenarios): results in %s" % (len(SCENARIOS), TEXT))
