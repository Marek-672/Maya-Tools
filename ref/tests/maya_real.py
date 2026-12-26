"""Runs in mayapy (a real Maya, no window): planes, keys, undo and redo of Update scene.
    mayapy tests/maya_real.py <folder with clipA.mp4 and shot_line.wav> <report.txt>"""
import os
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA, REPORT = sys.argv[1], sys.argv[2]
OUT = []


def say(t):
    OUT.append(t)
    with open(REPORT, "w") as f:
        f.write("\n".join(OUT) + "\n")


def ok(c, what):
    say(("ok    " if c else "FAIL  ") + what)


def main():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    sys.path.insert(0, os.path.dirname(HERE))
    try:
        from PySide6 import QtWidgets
    except ImportError:
        from PySide2 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["ref"])
    say("Qt up, starting Maya")
    import maya.standalone
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds
    cmds.undoInfo(state=True, infinity=True)
    say("Maya %s, Python %s" % (cmds.about(version=True), sys.version.split()[0]))
    proj = tempfile.mkdtemp(prefix="ref_proj_")
    cmds.workspace(proj, openWorkspace=True) if os.path.isfile(os.path.join(proj, "workspace.mel")) else cmds.workspace(directory=proj)
    for n in ("shotCam1", "shotCam2"):
        c = cmds.camera()[0]
        c = cmds.rename(c, n)
        cmds.setAttr(c + ".translate", 3, 2, 20)
        cmds.setAttr(c + ".rotateY", 12)
    cmds.currentUnit(time="film")
    snd = cmds.createNode("audio", name="shotAudio")
    cmds.setAttr(snd + ".filename", os.path.join(MEDIA, "shot_line.wav").replace("\\", "/"), type="string")
    cmds.setAttr(snd + ".offset", 1001)
    os.environ["HOME"] = os.environ["USERPROFILE"] = tempfile.mkdtemp(prefix="ref_home_")    # never the real ~/.ref_tool
    from ref_tool import ui_window as uw, scene, settings
    ok(settings.HOME.startswith(os.environ["HOME"]), "own settings folder")

    def pump(until=lambda: False, limit=0.3):
        t0 = time.time()
        while time.time() - t0 < limit and not until():
            app.processEvents()
            time.sleep(0.01)

    w = uw.show()
    w._load(os.path.join(MEDIA, "clipA.mp4"))
    pump(lambda: getattr(w, "_shown_load", None) == w.sess.load_id and w.sess.status != "loading", 90)
    ok([t.id for t in w.sess.takes] == ["1", "2", "3"], "takes %s %s" % ([t.id for t in w.sess.takes], w.sess.error))
    w.last_camera, w.last_kind = "shotCam1", "cam"
    for t in "123":
        w._add_plane(t)

    def update():
        w._update_scene()
        pump(lambda: w._update is None, 90)
        pump()

    def state():
        out = []
        for shp, m in sorted(scene.ref_planes(), key=lambda x: x[1]["take"]["id"]):
            plug = shp + ".frameExtension"
            out.append((m["take"]["id"], m["kind"], m["camera"], scene._transform(shp).split("|")[-1].split("->")[-1],
                        tuple(cmds.keyframe(plug, q=True, valueChange=True) or ()),
                        cmds.getAttr(shp + ".imageName").split("/")[-2:],
                        round(cmds.getAttr(shp + (".depth" if m["kind"] == "cam" else ".width")), 3)))
        return out
    say("history before: undo=%s redo=%s" % (cmds.undoInfo(q=True, undoName=True), cmds.undoInfo(q=True, redoName=True)))
    update()
    A = state()
    ok(all(x[6] == 100.0 for x in A), "sensible depth with only the audio node selected")
    ok(len(A) == 3 and all(x[1] == "cam" and len(x[4]) == 2 for x in A), "three camera planes with two keys: %s %s" % (A, w.update_note.text()))
    cmds.undo(); pump()
    ok(state() == [], "undo removes them (%d left)" % len(state()))
    cmds.redo(); pump()
    ok(state() == A, "redo brings them back: %s" % (state(),))

    for it, (kind, cam) in zip(sorted(w.sess.planes, key=lambda p: p.take_id),
                               (("free", "shotCam1"), ("cam", "shotCam2"), ("free", "shotCam2"))):
        w._plane_setup(it.uid, kind, cam)
    update()
    B = state()
    ok([(x[1], x[2]) for x in B] == [("free", "shotCam1"), ("cam", "shotCam2"), ("free", "shotCam2")], "three rebuilt: %s %s" % (B, w.update_note.text()))
    ok([x[3] for x in B] == [x[3] for x in A], "names kept")
    for i in range(3):
        say("undo is next: %s" % cmds.undoInfo(q=True, undoName=True))
        cmds.undo(); pump()
        ok(state() == A, "round %d: undo brings the old planes back" % i)
        say("redo is next: %s" % cmds.undoInfo(q=True, redoName=True))
        try:
            cmds.redo()
        except Exception as e:
            say("redo raised %s" % e)
        pump()
        got = state()
        ok(got == B, "round %d: redo brings the change back%s" % (i, "" if got == B else ": %s" % (got,)))
        if got != B:
            break
    # a slip only moves the key values
    it = sorted(w.sess.planes, key=lambda p: p.take_id)[1]
    w._select_plane(it.uid)
    w._slip_by(3)
    ok(it.state == "changed", "a slip waits for Update scene")
    update()
    C = state()
    ok(C[1][4] == (998.0, 1069.0) and C[1][5] == B[1][5], "slip +3 re-keys without a new export: %s" % (C[1],))
    cmds.undo(); pump()
    ok(state() == B, "undo the slip")
    cmds.redo(); pump()
    ok(state() == C, "redo the slip")
    for it in list(w.sess.planes):
        w._trash(it.uid)
    update()
    ok(state() == [], "all removed")
    ok(cmds.objExists("time1"), "time1 is still there")
    say("DONE")


try:
    main()
except Exception:
    say("FAIL  " + traceback.format_exc())
os._exit(0)
