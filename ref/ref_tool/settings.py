"""Paths and settings. Studio specifics live in a settings file, never in code.

Looked up in order: $REF_TOOL_SETTINGS, ~/.ref_tool/settings.json, built-in defaults.
"""
import json
import os
import shutil
import sys

HOME = os.path.join(os.path.expanduser("~"), ".ref_tool")
CACHE = os.path.join(HOME, "cache")
LOGS = os.path.join(HOME, "logs")
CLIPS = os.path.join(HOME, "clips")          # per clip: takes, edits, hidden, deleted (never pruned)
SCENES = os.path.join(HOME, "scenes.json")   # clip list per saved scene

DEFAULTS = {
    "ffmpeg": "",                 # full path; empty = search PATH and common places
    "images_folder": "",          # empty = <project>/sourceimages/ref/<scene>
    "frame_size": "1080",         # actual | 1080 | 540
    "save_wav": True,
    "proxy_height": 360,          # scrubbing frames
    "jpeg_quality": 2,            # ffmpeg -q:v (2 = high)
    "audio_name_prefer": ["_dx_", "dialog", "dlg"],   # which audio node to use when several
    "cache_keep": 12,             # movies kept in the preview cache
}


def _settings_path():
    env = os.environ.get("REF_TOOL_SETTINGS")
    if env and os.path.isfile(env):
        return env
    return os.path.join(HOME, "settings.json")


def load():
    s = dict(DEFAULTS)
    p = _settings_path()
    try:
        if os.path.isfile(p):
            with open(p, "r") as f:
                s.update(json.load(f))
    except Exception:
        pass
    return s


def save(values):
    """Save user-level settings (only keys that differ from the defaults)."""
    os.makedirs(HOME, exist_ok=True)
    out = {k: v for k, v in values.items() if DEFAULTS.get(k) != v}
    p = os.path.join(HOME, "settings.json")
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, p)


def _exe(name):
    return name + (".exe" if sys.platform.startswith("win") else "")


def _bgcache_ffmpeg():
    """ffmpeg named in bgcache's studio profile, so one setting covers both tools.
    Read only: $BGCACHE_PROFILE, else profile.json in an installed bgcache, else ~/.bgcache."""
    out = []
    files = []
    if os.environ.get("BGCACHE_PROFILE"):
        files.append(os.path.expanduser(os.environ["BGCACHE_PROFILE"]))
    try:
        import importlib.util
        spec = importlib.util.find_spec("bgcache")
        if spec and spec.submodule_search_locations:
            for d in spec.submodule_search_locations:
                files.append(os.path.join(d, "profile.json"))
    except Exception:
        pass
    files.append(os.path.join(os.path.expanduser("~"), ".bgcache", "profile.json"))
    for f in files:
        try:
            if os.path.isfile(f):
                with open(f) as h:
                    d = json.load(h)
                for k in ("ffmpeg", "ffmpeg_path"):
                    v = d.get(k)
                    if v:
                        v = os.path.expanduser(v)
                        if os.path.isdir(v):
                            v = os.path.join(v, _exe("ffmpeg"))
                        out.append(v)
        except Exception:
            pass
    return out


def find_ffmpeg(s=None):
    """Return (ffmpeg, ffprobe) full paths, or (None, None)."""
    s = s or load()
    cands = []
    if s.get("ffmpeg"):
        cands.append(s["ffmpeg"])
    if os.environ.get("REF_TOOL_FFMPEG"):
        cands.append(os.environ["REF_TOOL_FFMPEG"])
    cands += _bgcache_ffmpeg()
    w = shutil.which("ffmpeg")
    if w:
        cands.append(w)
    if sys.platform.startswith("win"):
        for root in [r"C:\ffmpeg\bin", r"C:\Program Files\ffmpeg\bin", r"D:\Program Files\ffmpeg\bin"]:
            cands.append(os.path.join(root, "ffmpeg.exe"))
    else:
        cands += ["/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/opt/homebrew/bin/ffmpeg"]
    for c in cands:
        if c and os.path.isfile(c):
            d = os.path.dirname(c)
            probe = os.path.join(d, _exe("ffprobe"))
            if not os.path.isfile(probe):
                probe = shutil.which("ffprobe")
            if probe:
                return c, probe
    return None, None
