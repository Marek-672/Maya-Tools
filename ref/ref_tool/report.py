"""Short text report for machines Claude can't reach. Run:  import ref_tool; ref_tool.selftest()"""
import os
import sys
import time

from . import VERSION, settings


def run(save=True):
    lines = ["MKReference %s self-test  %s" % (VERSION, time.strftime("%Y-%m-%d %H:%M"))]

    def ok(name, good, detail=""):
        lines.append("%s %s%s" % ("OK  " if good else "FAIL", name, (": " + detail) if detail else ""))

    try:
        import maya.cmds as cmds
        ok("Maya", True, "%s, Python %s, scene fps %s" % (cmds.about(version=True), sys.version.split()[0], cmds.currentUnit(q=True, time=True)))
    except Exception as e:
        ok("Maya", False, str(e))
    try:
        from .qt import QtCore, QT6
        ok("Qt", True, "%s %s" % ("PySide6" if QT6 else "PySide2", QtCore.qVersion()))
    except Exception as e:
        ok("Qt", False, str(e))
    try:
        import numpy
        ok("numpy", True, numpy.__version__)
    except Exception as e:
        ok("numpy", False, "%s (sound matching needs it)" % e)
    try:
        from .sound import QtMultimedia
        ok("Qt Multimedia", QtMultimedia is not None, "" if QtMultimedia else "playback will be silent")
    except Exception as e:
        ok("Qt Multimedia", False, str(e))
    try:
        from .sound import Player
        pl = Player()
        good = pl._sink is not None or pl._pipe is not None
        det = ("%s, %d Hz, %d ch" % (pl.backend, pl._rate, pl._ch)) if pl._sink is not None else (pl.backend or pl.reason)
        ok("sound output", good, det)
        pl.stop()
        pl.deleteLater()
    except Exception as e:
        ok("sound output", False, str(e))
    try:
        b = settings._bgcache_ffmpeg()
        if b:
            lines.append("     bgcache profile names ffmpeg: %s" % b[0])
    except Exception:
        pass
    ff, fp = settings.find_ffmpeg()
    ok("ffmpeg", bool(ff), ff or "not found: set \"ffmpeg\" in %s" % os.path.join(settings.HOME, "settings.json"))
    ok("ffprobe", bool(fp), fp or "not found next to ffmpeg")
    if ff:
        try:
            import subprocess
            r = subprocess.run([ff, "-version"], capture_output=True, text=True,
                               creationflags=0x08000000 if sys.platform.startswith("win") else 0)
            ok("ffmpeg runs", r.returncode == 0, (r.stdout.splitlines() or [""])[0][:60])
        except Exception as e:
            ok("ffmpeg runs", False, str(e))
    try:
        import numpy as np
        from . import sync
        rng = np.random.RandomState(1)
        line = (rng.randn(sync.SR * 3) * np.repeat(rng.rand(30) > 0.5, sync.SR // 10)).astype(np.float32)
        ref = np.concatenate([rng.randn(sync.SR * 2) * 0.05, line, rng.randn(sync.SR) * 0.05, line,
                              rng.randn(sync.SR) * 0.05]).astype(np.float32)
        import tempfile
        import wave
        d = tempfile.mkdtemp()

        def wr(p, a):
            w = wave.open(p, "wb")
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sync.SR)
            w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
            w.close()
        wr(os.path.join(d, "r.wav"), ref * 0.5)
        wr(os.path.join(d, "s.wav"), line * 0.5)
        found = sync.Matcher(os.path.join(d, "r.wav"), os.path.join(d, "s.wav")).find_takes()
        ts = [round(f["t"], 2) for f in found]
        ok("sound matching", ts == [2.0, 6.0], "found %s (expected [2.0, 6.0])" % ts)
    except Exception as e:
        ok("sound matching", False, str(e))
    for p in (settings.HOME, settings.CACHE):
        try:
            os.makedirs(p, exist_ok=True)
            t = os.path.join(p, ".w")
            open(t, "w").write("x")
            os.remove(t)
            ok("writable " + p, True)
        except Exception as e:
            ok("writable " + p, False, str(e))
    text = "\n".join(lines)
    print(text)
    if save:
        try:
            os.makedirs(settings.LOGS, exist_ok=True)
            with open(os.path.join(settings.LOGS, "selftest.txt"), "w") as f:
                f.write(text + "\n")
        except Exception:
            pass
    return text


def stress(n=30):
    """Crash test for Maya 2024 (PySide2): opens, closes and refreshes the MKReference window many times,
    makes and removes take cards, plane rows and menus, and forces garbage collection after each
    round. If Maya survives and this prints 'stress test OK', the crash pattern from b8 is gone.
    Run:  import ref_tool; ref_tool.stress()"""
    import gc
    from .qt import QtWidgets
    from . import takes as tk
    from . import ui_window as uw
    from .ui_widgets import TakeCard, DeletedArea
    app = QtWidgets.QApplication.instance()
    lines = ["MKReference %s stress test, %d rounds" % (VERSION, n)]
    w = uw.show()
    fake = [tk.Take(str(i + 1), t=float(i), base=i * 300, first=1001, last=1096) for i in range(12)]
    for r in range(n):
        w.close()
        app.processEvents()
        w = uw.show()
        w._refresh_takes()
        w._refresh_planes()
        w._refresh_middle()
        cards = []
        for t in fake:
            c = TakeCard(t, w)
            c.set_hidden_mode(r % 2 == 0)
            c.set_chips(("cam", "1080") if r % 3 else None)
            cards.append(c)
        da = DeletedArea(w)
        da.set_takes(fake[:4])
        da.toggle()
        da.set_takes(fake[:2])
        m = QtWidgets.QMenu(w)
        for t in fake[:3]:
            wa = QtWidgets.QWidgetAction(m)
            wa.setDefaultWidget(QtWidgets.QLabel(t.label()))
            m.addAction(wa)
        app.processEvents()
        for c in cards:
            w._drop_widget(c)
        w._drop_widget(da)
        m.deleteLater()
        cards = da = m = None
        app.processEvents()
        gc.collect()
        app.processEvents()
        w._help()
        w._help()
    gc.collect()
    lines.append("stress test OK: %d rounds, no crash" % n)
    text = "\n".join(lines)
    print(text)
    return text
