"""Movie handling with ffmpeg: probe, 24 fps preview frames, sound, take export.

Frame numbering rule (used everywhere): movie frame m (24 fps) is the picture at
time m / 24 seconds from the start of the movie, as ffmpeg's fps filter picks it.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading

from . import settings

FPS = 24
SR_MATCH = 16000      # sound used for matching
SR_PLAY = 48000       # sound used for playback

_NOWIN = 0x08000000 if sys.platform.startswith("win") else 0


def _run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, creationflags=_NOWIN, **kw)


def tools():
    ff, fp = settings.find_ffmpeg()
    if not ff:
        raise RuntimeError("MKReference needs ffmpeg (free, from ffmpeg.org) and couldn't find it. Install it, or put its "
                           "full path in ~/.ref_tool/settings.json as \"ffmpeg\".")
    return ff, fp


def probe(path):
    """Duration, fps, upright display size, rotation, sound present."""
    _, fp = tools()
    r = _run([fp, "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    if r.returncode != 0:
        raise RuntimeError("Couldn't read the movie: " + (r.stderr.strip() or "unknown ffprobe error"))
    j = json.loads(r.stdout or "{}")
    info = {"path": path, "duration": float(j.get("format", {}).get("duration") or 0.0),
            "has_audio": False, "has_video": False, "width": 0, "height": 0, "rotation": 0, "fps": 0.0, "sar": 1.0}
    for st in j.get("streams", []):
        if st.get("codec_type") == "audio":
            info["has_audio"] = True
        if st.get("codec_type") == "video" and not info["width"]:
            info["has_video"] = True
            w, h = int(st.get("width") or 0), int(st.get("height") or 0)
            rot = 0
            for sd in st.get("side_data_list") or []:
                if "rotation" in sd:
                    rot = int(float(sd["rotation"]))
            if st.get("tags", {}).get("rotate"):
                rot = int(float(st["tags"]["rotate"]))
            sar = st.get("sample_aspect_ratio") or "1:1"
            try:
                a, b = sar.split(":")
                sarv = float(a) / float(b) if float(b) else 1.0
            except Exception:
                sarv = 1.0
            sarv = sarv or 1.0
            w = int(round(w * sarv))
            if abs(rot) % 180 == 90:
                w, h = h, w
            fr = st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1"
            try:
                n, d = fr.split("/")
                fps = float(n) / float(d) if float(d) else 0.0
            except Exception:
                fps = 0.0
            info.update(width=w, height=h, rotation=rot, fps=fps, sar=sarv)
    info["frames24"] = int(info["duration"] * FPS)
    return info


def file_key(path):
    st = os.stat(path)
    return hashlib.sha1(("%s|%d|%d" % (os.path.abspath(path), st.st_size, int(st.st_mtime))).encode()).hexdigest()[:16]


def cache_dir(path):
    d = os.path.join(settings.CACHE, file_key(path))
    os.makedirs(d, exist_ok=True)
    try:
        os.utime(d, None)          # recently used: kept by prune_cache
    except Exception:
        pass
    return d


def prune_cache(keep):
    try:
        ds = [os.path.join(settings.CACHE, x) for x in os.listdir(settings.CACHE)]
        ds = sorted([d for d in ds if os.path.isdir(d)], key=os.path.getmtime, reverse=True)
        for d in ds[keep:]:
            shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass


def extract_audio(src, dst, rate, mono=True, trim=None):
    """trim = [start_seconds, end_seconds or None]: the part Maya plays (sourceStart/sourceEnd)."""
    ff, _ = tools()
    tmp = dst + ".part.wav"
    cut = []
    if trim:
        if trim[0] > 0:
            cut += ["-ss", "%.4f" % trim[0]]
        if trim[1] and trim[1] > trim[0]:
            cut += ["-t", "%.4f" % (trim[1] - trim[0])]
    args = [ff, "-y", "-v", "error"] + cut + ["-i", src, "-vn", "-ac", "1" if mono else "2",
            "-ar", str(rate), "-c:a", "pcm_s16le", tmp]
    r = _run(args)
    if r.returncode != 0 or not os.path.isfile(tmp):
        raise RuntimeError("Couldn't read the sound: " + (r.stderr.strip()[-300:] or "no audio"))
    os.replace(tmp, dst)
    return dst


def _square():
    # ffmpeg turns the picture upright by itself (autorotate); this makes pixels square
    return "scale=trunc(iw*sar/2)*2:ih,setsar=1"


class Job(object):
    """A running ffmpeg with progress (0..1) read from -progress."""

    def __init__(self, args, total_seconds, on_done=None):
        self.args = args
        self.total = max(0.001, float(total_seconds))
        self.progress = 0.0
        self.done = False
        self.error = None
        self.cancelled = False
        self._p = None
        self._on_done = on_done
        self._t = threading.Thread(target=self._go)
        self._t.daemon = True
        self._t.start()

    def _go(self):
        try:
            self._p = subprocess.Popen(self.args + ["-progress", "pipe:1", "-nostats"], stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, universal_newlines=True, creationflags=_NOWIN)
            for line in self._p.stdout:
                m = re.match(r"out_time_(?:ms|us)=(\d+)", line.strip())
                if m:
                    self.progress = min(1.0, int(m.group(1)) / 1e6 / self.total)
            err = self._p.stderr.read()
            self._p.wait()
            if self._p.returncode != 0 and not self.cancelled:
                self.error = (err or "").strip()[-400:] or "ffmpeg failed"
        except Exception as e:
            self.error = str(e)
        self.progress = 1.0
        if self._on_done:
            try:
                self._on_done(self)
            except Exception as e:
                self.error = self.error or str(e)
        self.done = True

    def wait(self, timeout=None):
        self._t.join(timeout)
        return self.done

    def cancel(self):
        self.cancelled = True
        try:
            if self._p:
                self._p.kill()
        except Exception:
            pass


def start_proxy(src, out_dir, height, duration):
    """24 fps preview frames: 00000.jpg = movie frame 0, upright, `height` tall."""
    ff, _ = tools()
    os.makedirs(out_dir, exist_ok=True)
    vf = "fps=%d,%s,scale=-2:%d" % (FPS, _square(), int(height))
    args = [ff, "-y", "-v", "error", "-i", src, "-an", "-vf", vf, "-q:v", "5",
            "-start_number", "0", os.path.join(out_dir, "%05d.jpg")]
    marker = os.path.join(out_dir, "done.txt")

    def _done(job):
        if not job.error and not job.cancelled:
            with open(marker, "w") as f:
                f.write("ok")
    return Job(args, duration, _done)


def proxy_ready(out_dir):
    return os.path.isfile(os.path.join(out_dir, "done.txt"))


def size_filter(choice, src_h):
    if choice in ("1080", "540"):
        h = int(choice)
        if src_h and src_h <= h:
            return ""
        return ",scale=-2:%d" % h
    return ""


def out_size(choice, w, h):
    """Upright output size for a frame-size choice (never enlarged)."""
    if choice in ("1080", "540") and h > int(choice):
        nh = int(choice)
        nw = int(round(w * nh / float(h) / 2.0)) * 2
        return nw, nh
    return w - (w % 2), h - (h % 2)


def estimate_mb(w, h, frames):
    # JPEG at -q:v 2 lands near 0.17 bytes per pixel for live-action reference
    return w * h * 0.17 * frames / 1e6


def start_export(src, out_dir, base_name, movie_first, count, shot_first, size_choice, src_h, quality=2):
    """Export `count` movie frames starting at movie frame `movie_first` (24 fps),
    numbered from shot frame `shot_first`: <out_dir>/<base_name>.<frame>.jpg"""
    ff, _ = tools()
    os.makedirs(out_dir, exist_ok=True)
    t0 = max(0.0, movie_first / float(FPS))
    vf = "fps=%d,%s%s" % (FPS, _square(), size_filter(size_choice, src_h))
    pattern = os.path.join(out_dir, base_name + ".%04d.jpg")
    args = [ff, "-y", "-v", "error", "-ss", "%.4f" % t0, "-i", src, "-an", "-vf", vf,
            "-frames:v", str(int(count)), "-q:v", str(int(quality)), "-start_number", str(int(shot_first)), pattern]
    return Job(args, count / float(FPS))


def export_wav(src, dst, t_start, seconds):
    ff, _ = tools()
    r = _run([ff, "-y", "-v", "error", "-ss", "%.4f" % max(0.0, t_start), "-t", "%.4f" % seconds, "-i", src,
              "-vn", "-ac", "2", "-ar", str(SR_PLAY), "-c:a", "pcm_s16le", dst])
    return r.returncode == 0


def written_frames(out_dir, base_name):
    pat = re.compile(re.escape(base_name) + r"\.(\d+)\.jpg$")
    got = []
    for n in os.listdir(out_dir) if os.path.isdir(out_dir) else []:
        m = pat.match(n)
        if m:
            got.append(int(m.group(1)))
    return sorted(got)
