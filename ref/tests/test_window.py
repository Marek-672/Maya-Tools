"""Runs the real MKReference window (PySide2 or PySide6) on a stand-in Maya and a made-up movie."""
import faulthandler
import os
import sys
import tempfile
import time

faulthandler.enable()
for out in (sys.stdout, sys.stderr):
    out.reconfigure(encoding="utf-8", line_buffering=True)
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="ref_test_")
os.environ["HOME"] = os.environ["USERPROFILE"] = TMP
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [os.path.join(HERE, "fake_maya"), HERE, os.path.dirname(HERE)]

import maya.cmds as cmds                                      # noqa: E402
from ref_tool import settings, takes as tk, ui_window as uw, apply as ap   # noqa: E402
from ref_tool.qt import QtCore, QtWidgets, Qt, QT6            # noqa: E402
import media as made                                          # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
if os.environ.get("REF_TEST_WIDE"):                           # a system whose font is much wider
    from ref_tool.qt import QtGui
    wide = app.font()
    wide.setLetterSpacing(QtGui.QFont.PercentageSpacing, float(os.environ["REF_TEST_WIDE"]))
    app.setFont(wide)
ERR = []
sys.excepthook = lambda t, v, tb: (ERR.append("%s: %s" % (t.__name__, v)), sys.__excepthook__(t, v, tb))
SHOTS = os.environ.get("REF_TEST_SHOTS")


def pump(sec=0.15, until=None, limit=60):
    t0 = time.time()
    while (time.time() - t0 < sec) if until is None else (not until() and time.time() - t0 < limit):
        app.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, 52)    # DeferredDelete, as Maya's event loop does
        time.sleep(0.005)


def click(w, button=Qt.LeftButton):
    if QT6:
        from PySide6.QtTest import QTest
    else:
        from PySide2.QtTest import QTest
    QTest.mouseClick(w, button)
    pump(0.05)


def snap(w, name):
    if SHOTS:
        pump(0.1)
        w.grab().save(os.path.join(SHOTS, "%s_%s.png" % (name, "qt6" if QT6 else "qt5")))


def ok(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        ERR.append(what)


def cards(w, what):
    pump()
    bad = w.check_cards()
    ok(not bad, "cards match the takes: " + what + ("  " + "; ".join(bad) if bad else ""))


def load(w, path):
    w._load(path)
    pump(until=lambda: w.sess.status in ("ready", "error") and getattr(w, "_shown_load", None) == w.sess.load_id)
    pump(until=lambda: w.sess.proxy_job is None or w.sess.proxy_job.done)
    pump(0.2)


def update(w):
    w._update_scene()
    pump(until=lambda: w._update is None)
    pump()


def main():
    print("PySide6" if QT6 else "PySide2", QtCore.qVersion(), sys.version.split()[0])
    ff = settings.find_ffmpeg()[0]
    a, shot = made.make(os.path.join(TMP, "m"), ff, "clipA")
    b, _ = made.make(os.path.join(TMP, "m"), ff, "clipB", starts=(1.0, 6.0, 11.0, 16.0), total=21.0, seed=2)
    cmds.STATE["project"] = os.path.join(TMP, "proj")
    cmds._add_audio("shotAudio", shot, 1001.0)

    w = uw.show()
    w.resize(1440, 900)
    load(w, a)
    s = w.sess
    ok([t.id for t in s.takes] == ["1", "2", "3"], "three takes found by sound: %s" % [(t.id, t.t) for t in s.takes])
    cards(w, "first clip")

    # a take made by hand, added as a plane, then the other clip: what went wrong at work
    off = s.takes[1].base + 72
    s.add_manual_at(off, 1001, 1040)
    w._refresh_takes()
    cards(w, "after making 2a by hand")
    click(w._cards["2a"].addb)
    ok(w.sess.planes and w.sess.planes[0].take_id == "2a", "Add makes a pending plane")
    load(w, b)
    ok([t.id for t in w.sess.takes] == ["1", "2", "3", "4"], "second clip has its own four takes")
    cards(w, "after switching to another clip")
    ok(all(c.kind_chip.isHidden() for c in w._cards.values()), "no boxes left over from the other clip's plane")
    for t in ("3", "1", "4"):
        w._pick_take(t)
        cards(w, "selecting take " + t)
    snap(w, "1_second_clip")
    load(w, a)
    cards(w, "back to the first clip")
    ok("2a" in w._cards, "the hand-made take is back with its clip")

    # delete, undo, restore, hide
    w._delete_take("1")
    cards(w, "after deleting take 1")
    w._undo_take()
    cards(w, "after undo")
    w._delete_take("2a")
    ok(s.take("2a") is not None, "a take with a plane isn't deleted")
    w._delete_take("9z")
    ok("isn't in this clip" in w.load_msg.text(), "deleting a take that's gone says so")
    click(w._cards["3"].hideb)
    ok("3" in s.hidden, "the eye hides a take")
    click(w._cards["3"].hideb)
    ok("3" not in s.hidden, "the eye shows it again")

    # the layer row: camera first, then Constrained | Free, then size
    it = w.sess.planes[0]
    r = w._rows[it.uid]
    r.setup.emit(r.uid, r.kind, "shotCam2")
    ok((it.kind, it.camera) == ("cam", "shotCam2"), "picking a camera keeps Constrained")
    click(r.freeb)
    ok((it.kind, it.camera) == ("free", "shotCam2"), "Free keeps the camera")
    click(r.conb)
    ok((it.kind, it.camera) == ("cam", "shotCam2"), "Constrained keeps the camera")
    r._fill_cam_menu()
    names = [x.text() for x in r.cam_menu.actions() if x.data()]
    ok(names == ["shotCam1", "shotCam2", "persp", "top"], "shot cameras first in the menu: %s" % names)
    ok(w._cards["2a"].kind_chip.text() == "Constrained", "the take's box says Constrained")
    click(w._cards["1"].addb)
    ok(w._item().camera == "shotCam2", "Add uses the last setup")
    click(w._rows[w.sel_uid].freeb)
    update(w)
    ok(not w.update_note.text(), "Update scene without problems " + w.update_note.text())
    ok(sorted(p.state for p in w.sess.planes) == ["live", "live"], "both planes are in the scene")
    bad = w.check_layout()
    ok(bad[0].startswith("ok"), "layout with planes and boxes: " + "; ".join(bad))
    snap(w, "4_small_with_planes")
    w.resize(1440, 860)
    snap(w, "2_planes")
    p1 = [p for p in w.sess.planes if p.take_id == "1"][0]
    t1 = s.take("1")
    ks = cmds.keyframe(p1.shape + ".frameExtension", q=True, valueChange=True)
    ok(ks == [t1.first, t1.last], "Image Number keyed frame to frame: %s" % ks)
    click(w._rows[p1.uid].conb)
    ok(p1.state == "changed", "switching a live plane waits for Update scene")
    update(w)
    ok(p1.kind == "cam" and p1.camera == "shotCam2" and p1.state == "live", "rebuilt as Constrained")
    w._trash(p1.uid)
    update(w)
    ok(len(w.sess.planes) == 1 and len(w._rows) == 1, "a removed plane's row goes")
    rows = [x for x in w.row_list.findChildren(uw.PlaneRow) if not x.isHidden()]
    ok(len(rows) == 1, "one row on screen")

    # close and reopen: the same window
    w.close()
    pump()
    w2 = uw.show()
    pump()
    ok(w2 is w and w2.isVisible(), "reopening brings the same window back")
    cards(w, "after reopening")
    bad = w.check_layout()
    ok(bad[0].startswith("ok"), "layout: " + "; ".join(bad))
    snap(w, "3_minimum")
    from ref_tool import report
    ok("stress test OK" in report.stress(5), "stress test")
    cards(w, "after the stress test")
    w.close()
    pump()
    return ERR


if __name__ == "__main__":
    e = main()
    print("\n%d problem(s)" % len(e))
    sys.stdout.flush()
    os._exit(1 if e else 0)
