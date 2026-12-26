"""The tool's state between the window and the scene.

Loading runs in a background thread (ffmpeg + sound matching); the window polls
`status`. Planes added in the window stay pending until Update scene, and pending
work is kept for the Maya session if the window is closed (module-level SESSION).
"""
import hashlib
import json
import os
import threading
import time

import numpy as np

from . import media, settings, sync, takes as tk

FPS = 24
SESSION = None


def get():
    global SESSION
    if SESSION is None:
        SESSION = Session()
    return SESSION


class PlaneItem(object):
    _n = 0

    def __init__(self, take_id, kind, state="new", shape=None, meta=None, camera=None, size_choice="1080", wav=True):
        PlaneItem._n += 1
        self.uid = PlaneItem._n
        self.take_id = take_id
        self.kind = kind              # cam | free
        self.new_setup = None         # (kind, camera) waiting for Update scene on a plane already in the scene
        self.state = state            # new | live | changed | remove
        self.shape = shape
        self.meta = meta or {}
        self.camera = camera
        self.size_choice = size_choice
        self.wav = wav
        self.movie = None
        self.take = None              # Take snapshot for new/changed planes

    @property
    def name(self):
        if self.shape:
            try:
                import maya.cmds as cmds
                if cmds.objExists(self.shape):
                    return cmds.listRelatives(self.shape, parent=True)[0]
            except Exception:
                pass
        return "ref_take" + str(self.take_id)


class Session(object):
    def __init__(self):
        self.s = settings.load()
        self.movie = None             # probe info
        self.cache = None
        self.proxy_dir = None
        self.proxy_job = None
        self.sound = None             # {"kind","node","file","start"}
        self.matcher = None
        self.takes = []
        self.ref_peaks = None
        self.shot_peaks = None
        self.ref48 = None
        self.shot48 = None
        self.status = "idle"          # idle | loading | ready | error
        self.message = ""
        self.error = ""
        self.planes = []              # pending + live, refreshed from the scene
        self._thread = None
        self.line_frames = 0
        self.load_id = 0              # goes up with every load; the window redraws when a newer one is ready
        self.hidden = set()           # take ids hidden by the user, remembered per clip
        self.deleted = []             # Take objects in the Deleted takes area (newest last)
        self.skey = "nosound"         # which shot sound the takes were found against
        self._mem = {}                # (movie, skey) -> loaded clip, for instant switching
        self.results = None           # raw listening results (cached on disk)
        self.untitled_clips = []      # clips opened in a scene that has no file name yet
        self.untitled_hidden = []     # clips taken off the list there

    # ------------------------------------------------------------ clips
    @staticmethod
    def sound_key(sound):
        if not sound or not sound.get("file"):
            return "nosound"
        txt = "%s|%s|%s" % (os.path.normcase(os.path.abspath(sound["file"])), int(round(sound.get("start", 1001))),
                            sound.get("trim"))
        return hashlib.sha1(txt.encode()).hexdigest()[:12]

    def _mem_key(self, path, skey):
        return (os.path.normcase(os.path.abspath(path)), skey)

    def _stash(self):
        """Keep the clip that's loaded now in memory, so switching back is instant."""
        if self.movie and self.status == "ready":
            self.save_state()
            self._mem[self._mem_key(self.movie["path"], self.skey)] = dict(
                movie=self.movie, cache=self.cache, proxy_dir=self.proxy_dir, proxy_job=self.proxy_job,
                sound=self.sound, matcher=self.matcher, takes=self.takes, ref_peaks=self.ref_peaks,
                shot_peaks=self.shot_peaks, ref48_path=getattr(self, "ref48_path", None),
                shot48_path=getattr(self, "shot48_path", None), line_frames=self.line_frames,
                hidden=self.hidden, deleted=self.deleted, skey=self.skey, results=self.results,
                message=self.message)
            while len(self._mem) > 8:
                self._mem.pop(next(iter(self._mem)))

    def _state_path(self, path=None, skey=None):
        try:
            key = media.file_key(path or self.movie["path"])
        except Exception:
            return None
        return os.path.join(settings.CLIPS, "%s_%s.json" % (key, skey or self.skey))

    def save_state(self):
        """Takes (with their In/Out and slips), hidden and deleted takes, for this clip and shot sound."""
        p = self._state_path() if self.movie else None
        if not p or self.status != "ready":
            return
        try:
            os.makedirs(settings.CLIPS, exist_ok=True)
            d = {"v": 1, "movie": self.movie["path"], "sound_start": self.sound_start,
                 "takes": [t.to_dict() for t in self.takes], "hidden": sorted(self.hidden),
                 "deleted": [t.to_dict() for t in self.deleted]}
            tmp = p + ".tmp"
            with open(tmp, "w") as f:
                json.dump(d, f)
            os.replace(tmp, p)
        except Exception:
            pass

    def _read_state(self):
        p = self._state_path()
        try:
            if p and os.path.isfile(p):
                d = json.load(open(p))
                self.takes = sorted([tk.Take.from_dict(x) for x in d.get("takes", [])], key=tk.sort_key)
                self.hidden = set(d.get("hidden", []))
                self.deleted = [tk.Take.from_dict(x) for x in d.get("deleted", [])]
                return True
        except Exception:
            pass
        return False

    def clip_summary(self, path, sound):
        """(takes, deleted) counts for the clip dropdown, without loading it; None if unknown."""
        skey = self.sound_key(sound)
        if self.movie and self._mem_key(self.movie["path"], self.skey) == self._mem_key(path, skey):
            return len(self.takes), len(self.deleted)
        m = self._mem.get(self._mem_key(path, skey))
        if m:
            return len(m["takes"]), len(m["deleted"])
        p = self._state_path(path, skey)
        try:
            if p and os.path.isfile(p):
                d = json.load(open(p))
                return len(d.get("takes", [])), len(d.get("deleted", []))
        except Exception:
            pass
        return None

    def forget_mem(self, path):
        for k in [k for k in self._mem if k[0] == os.path.normcase(os.path.abspath(path))]:
            self._mem.pop(k, None)

    def unload(self):
        """Back to the start-up state. The clip's takes stay saved on disk (save_state), so
        opening it again brings them back."""
        self.save_state()
        if self.proxy_job and not self.proxy_job.done:
            self.proxy_job.cancel()
        if self.movie:
            self.forget_mem(self.movie["path"])
        self.load_id += 1
        self.movie = self.cache = self.proxy_dir = self.proxy_job = None
        self.matcher = None
        self.takes, self.deleted, self.hidden = [], [], set()
        self.ref_peaks = self.shot_peaks = self.ref48 = self.shot48 = None
        self.ref48_path = self.shot48_path = None
        self.results = None
        self.status, self.message, self.error = "idle", "", ""

    # ------------------------------------------------------------ take edits (undo-able)
    def snapshot(self):
        return json.dumps({"takes": [t.to_dict() for t in self.takes], "hidden": sorted(self.hidden),
                           "deleted": [t.to_dict() for t in self.deleted]}, sort_keys=True)

    def restore_snapshot(self, snap):
        d = json.loads(snap)
        self.takes = sorted([tk.Take.from_dict(x) for x in d["takes"]], key=tk.sort_key)
        self.hidden = set(d["hidden"])
        self.deleted = [tk.Take.from_dict(x) for x in d["deleted"]]
        self.save_state()

    def delete_take(self, tid):
        t = self.take(tid)
        if t is None:
            return None
        self.takes.remove(t)
        self.hidden.discard(tid)
        self.deleted.append(t)
        self.save_state()
        return t

    def restore_take(self, tid):
        for t in list(self.deleted):
            if t.id == tid:
                self.deleted.remove(t)
                if self.take(tid) is None:
                    self.takes.append(t)
                    self.takes.sort(key=tk.sort_key)
                self.save_state()
                return t
        return None

    def empty_deleted(self):
        n = len(self.deleted)
        self.deleted = []
        self.save_state()
        return n

    def listen_again(self):
        """Find the takes again: every found take comes back fresh (also hidden or deleted
        ones); takes made by hand are kept as they are."""
        if self.matcher is None:
            return None
        res = self.matcher.find_takes()
        self.results = res
        self._save_results(res)
        autos = tk.auto_takes(res, self.sound_start, self.line_frames, self.movie["frames24"])
        manual = [t for t in self.takes if t.manual]
        self.takes = sorted(autos + manual, key=tk.sort_key)
        auto_ids = set(t.id for t in autos)
        self.hidden = set(h for h in self.hidden if h not in auto_ids and self.take(h) is not None)
        self.deleted = [t for t in self.deleted if t.manual]
        self.save_state()
        return len(autos)

    def _results_path(self):
        return os.path.join(self.cache, "match_%s.json" % self.skey) if self.cache else None

    def _save_results(self, res):
        p = self._results_path()
        try:
            with open(p, "w") as f:
                json.dump({"v": 1, "results": res}, f)
        except Exception:
            pass

    def _cached_results(self):
        p = self._results_path()
        try:
            if p and os.path.isfile(p):
                return json.load(open(p))["results"]
        except Exception:
            pass
        return None

    # ------------------------------------------------------------ loading
    def load(self, movie_path, sound):
        """Start loading in the background. sound = {"kind": "node"|"file", "file", "start", "node"}."""
        skey = self.sound_key(sound)
        same = bool(self.movie) and self._mem_key(self.movie["path"], self.skey) == self._mem_key(movie_path, skey)
        if not same:
            self._stash()
        m = self._mem.pop(self._mem_key(movie_path, skey), None)
        if m is not None and not same:
            # instant switch back to a clip loaded earlier in this Maya session
            for k, v in m.items():
                setattr(self, k, v)
            self.ref48 = self.shot48 = None
            self.load_id += 1
            self.status = "ready"
            self.error = ""
            return
        if self.proxy_job and not self.proxy_job.done and \
                not any(v.get("proxy_job") is self.proxy_job for v in self._mem.values()):
            self.proxy_job.cancel()
        self.load_id += 1
        self.status = "loading"
        self.message = "Reading the movie…"
        self.error = ""
        self._thread = threading.Thread(target=self._load, args=(movie_path, sound, self.load_id))
        self._thread.daemon = True
        self._thread.start()

    def _load(self, movie_path, sound, lid=None):
        class _Stale(Exception):
            pass

        def check():
            if lid is not None and lid != self.load_id:
                raise _Stale()
        try:
            info = media.probe(movie_path)
            check()
            if not info["has_video"]:
                raise RuntimeError("That file has no picture.")
            cache = media.cache_dir(movie_path)
            self.movie, self.cache = info, cache
            self.proxy_dir = os.path.join(cache, "proxy")
            if not media.proxy_ready(self.proxy_dir):
                self.proxy_job = media.start_proxy(movie_path, self.proxy_dir, self.s["proxy_height"], info["duration"])
            else:
                self.proxy_job = None
            self.takes = []
            self.deleted = []
            self.hidden = set()
            self.results = None
            self.skey = self.sound_key(sound)
            self.matcher = None
            self.ref_peaks = self.shot_peaks = None
            self.ref48 = self.shot48 = None
            if not info["has_audio"]:
                self.sound = sound
                self.skey = "nosound"
                if not self._read_state():
                    self._read_hidden()
                    self._read_manual()
                self.message = "No sound in this clip: line it up by eye in the editor."
                self.status = "ready"
                return
            self.message = "Reading the movie's sound…"
            ref16 = os.path.join(cache, "ref16.wav")
            if not os.path.isfile(ref16):
                media.extract_audio(movie_path, ref16, sync.SR)
            ref48 = os.path.join(cache, "ref48.wav")
            if not os.path.isfile(ref48):
                media.extract_audio(movie_path, ref48, media.SR_PLAY, mono=False)
            self.ref48_path = ref48
            check()
            self.ref_peaks = sync.frame_peaks(sync.read_wav(ref16))
            self.sound = sound
            if not sound or not sound.get("file") or not os.path.isfile(sound["file"]):
                self.skey = "nosound"
                self._read_state()
                self.message = "Pick the shot's sound to find the takes."
                self.status = "ready"
                return
            self.message = "Listening for takes…"
            sc = media.cache_dir(sound["file"])
            trim = sound.get("trim")
            tag = ""
            if trim and (trim[0] > 0.0005 or trim[1]):
                tag = "_%d_%s" % (int(round(trim[0] * 1000)), "end" if not trim[1] else int(round(trim[1] * 1000)))
            else:
                trim = None
            s16 = os.path.join(sc, "shot16%s.wav" % tag)
            s48 = os.path.join(sc, "shot48%s.wav" % tag)
            if not os.path.isfile(s16):
                media.extract_audio(sound["file"], s16, sync.SR, trim=trim)
            if not os.path.isfile(s48):
                media.extract_audio(sound["file"], s48, media.SR_PLAY, mono=False, trim=trim)
            self.shot48_path = s48
            check()
            self.matcher = sync.Matcher(ref16, s16)
            self.shot_peaks = sync.frame_peaks(self.matcher.shot)
            self.line_frames = int(round(self.matcher.line_seconds * FPS))
            res = self._cached_results()
            if res is None:
                res = self.matcher.find_takes()
                self._save_results(res)
            check()
            self.results = res
            if not self._read_state():
                # first time with this sound (or a clip from b6 or earlier)
                self.takes = tk.auto_takes(res, self.sound_start, self.line_frames, info["frames24"])
                self._read_hidden()
                self._read_manual()
            n = len([t for t in self.takes if not t.manual])
            self.message = "" if n else "No match with this sound: try another sound, or use the whole clip."
            self.status = "ready"
            self.save_state()
            media.prune_cache(self.s.get("cache_keep", 12))
        except _Stale:
            return
        except Exception as e:
            if lid is not None and lid != self.load_id:
                return
            self.status = "error"
            self.error = str(e)
            self.message = "Couldn't load: %s" % e

    def _hidden_path(self):
        return os.path.join(self.cache, "hidden_takes.json") if self.cache else None

    def _read_hidden(self):
        self.hidden = set()
        p = self._hidden_path()
        try:
            if p and os.path.isfile(p):
                import json
                self.hidden = set(json.load(open(p)))
        except Exception:
            pass

    def set_hidden(self, tid, hidden):
        (self.hidden.add if hidden else self.hidden.discard)(tid)
        self.save_state()

    @property
    def sound_start(self):
        return int(round((self.sound or {}).get("start", 1001)))

    @property
    def proxy_progress(self):
        if self.proxy_job is None:
            return 1.0 if self.proxy_dir and media.proxy_ready(self.proxy_dir) else 0.0
        return self.proxy_job.progress

    def proxy_frame(self, m):
        if not self.proxy_dir:
            return None
        m = max(0, min(int(m), (self.movie or {}).get("frames24", 1) - 1))
        p = os.path.join(self.proxy_dir, "%05d.jpg" % m)
        return p if os.path.isfile(p) else None

    def take(self, tid):
        for t in self.takes:
            if t.id == tid:
                return t
        return None

    def add_manual(self, movie_in, movie_out):
        match = None
        if self.matcher is not None:
            try:
                match = self.matcher.match_range(movie_in / float(FPS), movie_out / float(FPS))
            except Exception:
                match = None
        t = tk.manual_take(self.takes + self.deleted, movie_in, movie_out, self.sound_start, match)
        self.takes.append(t)
        self.takes.sort(key=tk.sort_key)
        self.save_state()
        return t

    def add_manual_at(self, off, f_in, f_out):
        """A hand-made take from shot frames f_in..f_out, lined up as it sits on screen
        (movie frame f + off under shot frame f)."""
        t = tk.manual_take(self.takes + self.deleted, f_in + off, f_out + off, self.sound_start, None)
        t.base, t.first, t.last, t.slip = int(off), int(f_in), int(f_out), 0
        self.takes.append(t)
        self.takes.sort(key=tk.sort_key)
        self.save_state()
        return t

    def whole_clip_take(self):
        """The whole clip as one hand-made take, starting at the shot's sound start."""
        n = (self.movie or {}).get("frames24", 0)
        if n < 2:
            return None
        return self.add_manual_at(-self.sound_start, self.sound_start, self.sound_start + n - 1)

    def restore_snapshot_for(self, path, skey, snap):
        """Undo for a clip that isn't the one loaded: update it in memory or on disk."""
        if self.movie and self._mem_key(self.movie["path"], self.skey) == self._mem_key(path, skey):
            self.restore_snapshot(snap)
            return
        d = json.loads(snap)
        m = self._mem.get(self._mem_key(path, skey))
        if m is not None:
            m["takes"] = sorted([tk.Take.from_dict(x) for x in d["takes"]], key=tk.sort_key)
            m["hidden"] = set(d["hidden"])
            m["deleted"] = [tk.Take.from_dict(x) for x in d["deleted"]]
        p = self._state_path(path, skey)
        if p:
            try:
                old = json.load(open(p)) if os.path.isfile(p) else {"v": 1, "movie": path}
                old.update(takes=d["takes"], hidden=d["hidden"], deleted=d["deleted"])
                with open(p, "w") as f:
                    json.dump(old, f)
            except Exception:
                pass

    def _manual_path(self):
        return os.path.join(self.cache, "manual_takes.json") if self.cache else None

    def _read_manual(self):
        """Hand-made takes are remembered per movie (and per sound start)."""
        p = self._manual_path()
        try:
            if p and os.path.isfile(p):
                import json
                d = json.load(open(p))
                if d.get("sound_start") == self.sound_start:
                    have = set(t.id for t in self.takes)
                    for td in d.get("takes", []):
                        if td.get("id") not in have:
                            self.takes.append(tk.Take.from_dict(td))
                    self.takes.sort(key=tk.sort_key)
        except Exception:
            pass

    def _save_manual(self):
        p = self._manual_path()
        if not p:
            return
        try:
            import json
            with open(p, "w") as f:
                json.dump({"sound_start": self.sound_start, "takes": [t.to_dict() for t in self.takes if t.manual]}, f)
        except Exception:
            pass

    # ------------------------------------------------------------ sound for playback
    def _stereo(self, which):
        if which == "ref":
            if self.ref48 is None and getattr(self, "ref48_path", None):
                from . import sound
                self.ref48 = sound.read_stereo(self.ref48_path)
            return self.ref48
        if self.shot48 is None and getattr(self, "shot48_path", None):
            from . import sound
            self.shot48 = sound.read_stereo(self.shot48_path)
        return self.shot48

    def mix(self, take, f0, f1, hear):
        """Stereo buffer for shot frames f0..f1 of a take (slip applied)."""
        return self.mix_off(take.base - take.slip, f0, f1, hear)

    def mix_off(self, off, f0, f1, hear):
        """Stereo buffer for shot frames f0..f1 with movie frame f + off under shot frame f."""
        spf = media.SR_PLAY // FPS
        n = (f1 - f0 + 1) * spf
        out = np.zeros((n, 2), np.float32)
        if hear in ("shot", "both"):
            a = self._stereo("shot")
            if a is not None:
                s = (f0 - self.sound_start) * spf
                _paste(out, a, s)
        if hear in ("ref", "both"):
            a = self._stereo("ref")
            if a is not None:
                s = (int(f0) + int(off)) * spf
                _paste(out, a, s, 0.9 if hear == "both" else 1.0)
        return out

    def mix_movie(self, m0, m1):
        spf = media.SR_PLAY // FPS
        out = np.zeros(((m1 - m0 + 1) * spf, 2), np.float32)
        a = self._stereo("ref")
        if a is not None:
            _paste(out, a, m0 * spf)
        return out


def _paste(out, src, start, gain=1.0):
    n = len(out)
    a0 = max(0, start)
    a1 = min(len(src), start + n)
    if a1 <= a0:
        return
    out[a0 - start:a1 - start] += src[a0:a1] * gain
