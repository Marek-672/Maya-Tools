# bgcache cache-size test. Paste into Maya's Script Editor, PYTHON tab, and run.
#
# What it does: with your shot open, it runs your installed bgcache once per
# size below (today's 960x540 first, then bigger), lets each one cache the
# whole shot, and measures what the bigger picture costs: start-up, render
# time per frame, disk and memory per frame, and how fast the player can
# unpack a frame (which decides smooth playback). The last size is left
# running so you can zoom in (\ and the wheel) and judge sharpness and
# playback yourself.
#
# Nothing is installed or changed on disk: the size is only passed to this
# one Start, in memory. Drawings during the test go to a scratch folder, so
# your real drawings are never opened at the bigger size. Your scene is not
# saved. When you Stop, the next normal Start is back to 960x540.
#
# It takes a while: one full hidden-Maya start plus a whole-shot cache per
# size. Maya stays usable while it runs (don't edit the shot meanwhile).
# Results: the Script Editor, and a text file in your home folder
# (bgcache_size_test_<date>.txt).

SIZES = [(960, 540, 85), (1920, 1080, 85)]      # (width, height, JPEG quality); first = today's size
READY_WAIT_S = 900          # longest wait for the hidden Maya to start
CACHE_WAIT_S = 3600         # longest wait for a whole-shot cache
DECODE_SAMPLE = 48          # frames used to time the player's unpacking

import glob
import os
import re
import sys
import tempfile
import threading
import time

import maya.cmds as cmds
import maya.utils

RENDERED = re.compile(r"rendered (\d+) frames in ([\d.]+)s")


def _main(fn, *args):
    return maya.utils.executeInMainThreadWithResult(fn, *args)


def _say(text):
    _main(lambda: sys.stdout.write("bgcache size test: %s\n" % text))


def _wait(test, seconds, every=1.0):
    t0 = time.time()
    while time.time() - t0 < seconds:
        try:
            if test():
                return time.time() - t0
        except Exception:
            pass
        time.sleep(every)
    return None


class SizeTest(object):
    def __init__(self):
        import bgcache
        import bgcache.common as common
        import bgcache.controller as controller
        self.version = getattr(bgcache, "__version__", "?")
        self.common, self.controller = common, controller
        self.rows, self.notes = [], []
        stamp = time.strftime("%Y-%m-%d_%H%M")
        self.report = os.path.join(os.path.expanduser("~"), "bgcache_size_test_%s.txt" % stamp)

    # ---------------------------------------------------------- bgcache state
    def k(self):
        return self.controller.get()

    def paths(self):
        return self.common.paths(self.k().session)

    def status(self):
        try:
            return self.common.read_json(self.paths()["status"]) or {}
        except Exception:
            return {}

    def ready(self):
        state = self.status().get("state", "")
        return state.startswith("ready") or state == "rendering"

    def clean(self):
        st = self.status()
        cams = st.get("cameras") or {}
        return (st.get("state") == "ready" and bool(cams)
                and all(c.get("versions") and not c.get("dirty") for c in cams.values()))

    def dirty(self):
        return sum(len(c.get("dirty") or []) for c in (self.status().get("cameras") or {}).values())

    # ---------------------------------------------------------- measuring
    def render_times(self):
        frames, seconds = 0, 0.0
        try:
            for line in open(self.paths()["log"], errors="replace"):
                m = RENDERED.search(line)
                if m:
                    frames += int(m.group(1))
                    seconds += float(m.group(2))
        except Exception:
            pass
        return frames, seconds

    def frame_files(self):
        return [p for p in glob.glob(os.path.join(self.paths()["frames"], "*", "*.jpg"))]

    def decode_ms(self, files):
        def run():
            try:
                from PySide6 import QtCore, QtGui
            except ImportError:
                from PySide2 import QtCore, QtGui
            sample = sorted(files)[:DECODE_SAMPLE]
            blobs = [open(p, "rb").read() for p in sample]
            if not blobs:
                return None
            t0 = time.time()
            for b in blobs:
                img = QtGui.QImage.fromData(QtCore.QByteArray(b))
                if img.isNull():
                    return None
            return (time.time() - t0) * 1000.0 / len(blobs)
        return _main(run)

    def hidden_maya_mb(self):
        """Linux: memory of the hidden Maya and everything it started."""
        proc = getattr(self.k(), "worker_proc", None)
        if proc is None or not os.path.isdir("/proc"):
            return None
        total = 0
        for stat in glob.glob("/proc/[0-9]*/stat"):
            try:
                fields = open(stat).read().rsplit(")", 1)[1].split()
                if int(fields[2]) != proc.pid:          # process group (b28 starts it in its own)
                    continue
                for line in open(stat[:-4] + "status"):
                    if line.startswith("VmRSS:"):
                        total += int(line.split()[1])
            except Exception:
                continue
        return total / 1024.0 if total else None

    # ---------------------------------------------------------- one size
    def start(self, width, height, quality, scratch):
        c, prof = self.controller, self.controller.profile
        real_root = prof.drawings_root
        c._start_kwargs = {"width": width, "height": height, "quality": quality}
        prof.drawings_root = lambda *a, **kw: scratch
        try:
            _main(c.shelf_click)
            ok = _wait(lambda: self.k().running and getattr(self.k(), "cfg", None), 30, 0.3)
        finally:
            prof.drawings_root = real_root      # only this one Start sees the scratch folder
        if ok is None:
            raise RuntimeError("bgcache didn't start")

    def stop(self):
        k = self.k()
        procs = [p for p in (getattr(k, "worker_proc", None), getattr(k, "player_proc", None)) if p]
        if k.running:
            _main(self.controller.shelf_stop)
        _wait(lambda: not self.k().running and all(p.poll() is not None for p in procs), 60)

    def one(self, width, height, quality, keep):
        label = "%dx%d q%d" % (width, height, quality)
        _say("%s: starting (the hidden Maya opens your shot)..." % label)
        scratch = tempfile.mkdtemp(prefix="bgcache_size_test_drawings_")
        t0 = time.time()
        self.start(width, height, quality, scratch)
        took = _wait(self.ready, READY_WAIT_S, 2)
        if took is None:
            raise RuntimeError("%s: the hidden Maya wasn't ready after %ds" % (label, READY_WAIT_S))
        start_s = time.time() - t0
        _say("%s: ready after %.0fs, caching the whole shot..." % (label, start_s))
        t1, last = time.time(), 0
        while not self.clean():
            if time.time() - t1 > CACHE_WAIT_S:
                raise RuntimeError("%s: still %d frames to make after %ds" % (label, self.dirty(), CACHE_WAIT_S))
            if time.time() - last > 60:
                _say("%s: %d frames still to make" % (label, self.dirty()))
                last = time.time()
            time.sleep(2)
        cache_s = time.time() - t1
        files = self.frame_files()
        sizes = [os.path.getsize(p) for p in files]
        frames, render_s = self.render_times()
        row = {"label": label, "start_s": start_s, "cache_s": cache_s, "frames": len(files),
               "render_per_frame": render_s / frames if frames else None,
               "kb_per_frame": sum(sizes) / 1024.0 / len(sizes) if sizes else None,
               "mb_total": sum(sizes) / 1048576.0,
               "decode_ms": self.decode_ms(files),
               "hidden_mb": self.hidden_maya_mb()}
        self.rows.append(row)
        _say("%s: done. %s" % (label, self.line(row)))
        if not keep:
            self.stop()

    # ---------------------------------------------------------- report
    @staticmethod
    def line(r):
        f = lambda v, fmt: (fmt % v) if v is not None else "?"
        fps = (1000.0 / r["decode_ms"]) if r.get("decode_ms") else None
        return ("start %s s | whole shot %s s (%d frames) | render %s s/frame | %s KB/frame, %s MB in all "
                "(the player holds this in memory) | unpack %s ms/frame (up to %s fps) | hidden Maya %s MB"
                % (f(r["start_s"], "%.0f"), f(r["cache_s"], "%.0f"), r["frames"], f(r["render_per_frame"], "%.3f"),
                   f(r["kb_per_frame"], "%.0f"), f(r["mb_total"], "%.0f"), f(r["decode_ms"], "%.1f"),
                   f(fps, "%.0f"), f(r["hidden_mb"], "%.0f")))

    def write(self, ended):
        out = ["bgcache size test, bgcache %s, %s" % (self.version, time.strftime("%Y-%m-%d %H:%M")),
               "scene: %s" % (_main(lambda: cmds.file(query=True, sceneName=True)) or "untitled"), ""]
        out += ["%-18s %s" % (r["label"], self.line(r)) for r in self.rows]
        if len(self.rows) > 1:
            a, b = self.rows[0], self.rows[-1]
            ratio = lambda x, y: ("x%.1f" % (b[x] / a[x])) if a.get(x) and b.get(x) else "?"
            out += ["", "%s against %s: render time %s, disk/memory %s, unpack %s, whole-shot cache %s"
                    % (b["label"], a["label"], ratio("render_per_frame", "render_per_frame"),
                       ratio("kb_per_frame", "kb_per_frame"), ratio("decode_ms", "decode_ms"), ratio("cache_s", "cache_s"))]
        out += ["", ended] + self.notes
        text = "\n".join(out)
        try:
            with open(self.report, "w") as handle:
                handle.write(text + "\n")
        except Exception as error:
            text += "\n(couldn't write %s: %s)" % (self.report, error)
        _main(lambda: sys.stdout.write("\n" + text + "\n\n"))

    def run(self):
        try:
            for i, (w, h, q) in enumerate(SIZES):
                self.one(w, h, q, keep=(i == len(SIZES) - 1))
            self.controller._start_kwargs = {}       # Restart or the next Start: normal size again
            self.notes += ["%s is still running: zoom in (\\ and the wheel) and play, and judge sharpness and "
                           "smoothness. Stop as usual when done; the next Start is normal size." % self.rows[-1]["label"],
                           "Drawings made now go to a scratch folder and won't be kept."]
            self.write("ENDED: all sizes measured. Report: %s" % self.report)
        except Exception as error:
            self.controller._start_kwargs = {}
            try:
                self.stop()
            except Exception:
                pass
            self.write("NOT DONE: %s. bgcache was stopped. Report: %s" % (error, self.report))


def _go():
    try:
        import bgcache.controller as controller
        import bgcache
    except ImportError:
        print("bgcache size test: NOT DONE: bgcache isn't installed in this Maya.")
        return
    if controller.get().running:
        print("bgcache size test: NOT DONE: bgcache is running. Stop it first (shelf button, right-click > Stop).")
        return
    print("bgcache size test: bgcache %s, sizes %s. Running in the background; progress prints here."
          % (getattr(bgcache, "__version__", "?"), ", ".join("%dx%d" % s[:2] for s in SIZES)))
    threading.Thread(target=SizeTest().run, name="bgcache_size_test").start()


_go()
