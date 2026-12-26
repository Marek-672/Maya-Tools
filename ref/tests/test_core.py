"""The maths and the packaging, without Maya or Qt windows."""
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(HERE, "fake_maya"), REPO, os.path.join(REPO, "tools")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BAD = []


def ok(c, what):
    print(("ok    " if c else "FAIL  ") + what)
    if not c:
        BAD.append(what)


def takes():
    from ref_tool import takes as tk
    t = tk.Take("1", t=2.0, base=48 - 1001, first=1001, last=1072)
    ok(t.movie_frame(1001) == 48, "the line's first frame is the shot's first frame")
    t.slip = 3
    ok(t.movie_frame(1004) == 48 and t.shot_frame(48) == 1004, "a slip of +3 shows it three frames later")
    ok(t.length == 72, "a slip doesn't change the length")
    m = tk.Take("2", t=8.0, base=192 - 1001)
    ok(tk.manual_name([t, m], 250) == "2a", "a take made after 2 is 2a")
    ok(tk.manual_name([t, m], 10) == "0a", "a take made before 1 is 0a")
    ok(tk.clamp_range(900, 2000, 48 - 1001, 0, 100) == (953, 1052), "In / Out stay inside the movie")


def media():
    from ref_tool import media as md
    ok(md.size_filter("1080", 2160) == ",scale=-2:1080", "4K to 1080")
    ok(md.size_filter("1080", 720) == "", "never enlarged")
    ok(md.out_size("540", 1920, 1080) == (960, 540), "540 keeps the shape")
    got = {}
    old, md.Job = md.Job, lambda args, secs, on_done=None: got.update(args=args)
    old_tools, md.tools = md.tools, lambda: ("ffmpeg", "ffprobe")
    try:
        md.start_export("in.mov", tempfile.mkdtemp(), "ref_take1", 48, 120, 977, "1080", 2160)
    finally:
        md.Job, md.tools = old, old_tools
    line = " ".join(got["args"])
    ok("-ss 2.0000 -i in.mov" in line and "fps=24," in line and "scale=-2:1080" in line and "-frames:v 120" in line
       and "-start_number 977" in line, "the export command")


def keys():
    import maya.cmds as cmds
    from ref_tool import scene, apply as ap
    cmds._reset()
    s = scene.create_plane("cam", "shotCam1", "/x/a.1001.jpg", "ref_take1", 16 / 9.0, depth=100.0)
    scene.key_image_number(s, 1001, 1001, 1072, 1072)
    scene.key_image_number(s, 1001, 998, 1060, 1057)
    p = s + ".frameExtension"
    ok(cmds.keyframe(p, q=True) == [1001, 1060] and cmds.keyframe(p, q=True, valueChange=True) == [998, 1057],
       "re-keying leaves exactly two keys")
    cmds._add_audio("shotAudio", "x.wav", 1001)
    cmds.select("shotAudio")
    ok(ap.distance_to_selection("shotCam1") is None, "a selected audio node gives no distance")


def code_rules():
    """Things that crashed or froze Maya 2024 on Linux, or that must never be public."""
    from check_signals import shadowed
    ok(shadowed(os.path.join(REPO, "ref_tool")) == [], "no signal covers a Qt method (PySide2)")
    for p in sorted(glob.glob(os.path.join(REPO, "ref_tool", "*.py"))):
        text = "\n".join(l.split("#")[0] for l in io.open(p, encoding="utf-8").read().splitlines())
        name = os.path.basename(p)
        for pat, why in ((r"Qt\.Popup\b", "Qt.Popup grabs the mouse on Linux"), (r"\.style\(\)\.\w", "widget.style() from Python"),
                         (r"setParent\(None\)[;\n]", "setParent(None) before deleteLater")):
            if re.search(pat, re.sub(r'""".*?"""', "", text, flags=re.S)):
                ok(False, "%s: %s" % (name, why))
    leaks = []
    for d, dirs, files in os.walk(REPO):
        dirs[:] = [x for x in dirs if x not in ("studio_private", "__pycache__", ".git", "dist")]
        for f in files:
            if f.endswith((".py", ".md", ".txt", ".json", ".yml")):
                t = io.open(os.path.join(d, f), encoding="utf-8").read()
                if re.search(r"/hosts/\w|/u/[a-z]+/", t) and f != "test_core.py":
                    leaks.append(f)
    ok(not leaks, "no studio paths in the public files %s" % (leaks or ""))


def updates():
    from ref_tool import update
    import build_release
    out = tempfile.mkdtemp()
    z = build_release.build(out)
    v = build_release.version()
    names = zipfile.ZipFile(z).namelist()
    ok("ref_tool-%s/DRAG_ME_INTO_MAYA.py" % v in names and "ref_tool-%s/releases/ref_tool_%s.zip" % (v, v) in names,
       "the download holds the installer and the build")
    inner = zipfile.ZipFile(io.BytesIO(zipfile.ZipFile(z).read("ref_tool-%s/releases/ref_tool_%s.zip" % (v, v)))).namelist()
    ok("ref_tool/ui_window.py" in inner and not any("profile.json" in n for n in names + inner), "no studio settings in it")

    class Answer(io.BytesIO):
        pass
    rel = [{"tag_name": "bgcache-v9.9.9", "assets": []},
           {"tag_name": "ref_tool-v" + v, "body": "notes", "html_url": "p",
            "assets": [{"name": "ref_tool-%s.zip" % v, "browser_download_url": "U"}]}]
    old, update._get = update._get, lambda url, timeout, accept="": Answer(
        open(z, "rb").read() if url == "U" else json.dumps(rel).encode())
    try:
        r = update.check_github("a/b", "0.1.0b1")
        ok(r["state"] == "newer" and r["version"] == v, "GitHub: a newer build is offered (other tools ignored)")
        ok(update.check_github("a/b", v)["state"] == "latest", "GitHub: the newest says so")
        got = update.download(r["zip_url"], tempfile.mkdtemp(), r["zip_name"])
        ok(os.path.basename(got) == "ref_tool_%s.zip" % v and zipfile.is_zipfile(got), "the download is unpacked to the build")
    finally:
        update._get = old
    old, update._get = update._get, lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
    try:
        ok("no connection" in update.check_github("a/b", v)["message"], "offline: a plain message")
    finally:
        update._get = old


def installer():
    """The download's drag-in, in its own process: installs, adds the button to the open shelf, rolls back."""
    import build_release
    out, home = tempfile.mkdtemp(), tempfile.mkdtemp()
    zipfile.ZipFile(build_release.build(out)).extractall(out)
    folder = glob.glob(os.path.join(out, "ref_tool-*", "DRAG_ME_INTO_MAYA.py"))[0]
    code = """
import sys, os
sys.path[:0] = [%r, %r]
import maya.cmds as cmds, maya.mel as mel
H = %r
made = []
cmds.internalVar = lambda **k: H + ("/maya/2024/prefs/" if "userPrefDir" in k else "/maya/")
mel.eval = lambda s: "Top"
cmds.tabLayout = lambda *a, **k: ["Custom", "Animation"] if k.get("childArray") else "Animation"
cmds.shelfLayout = lambda *a, **k: []
cmds.shelfButton = lambda *a, **k: made.append(k.get("parent"))
import DRAG_ME_INTO_MAYA as d
print(d.run(quiet=True, choice="newest"))
import ref_tool
print("FROM", ref_tool.__file__)
print("SHELF", made)
print(d.run(quiet=True, choice="uninstall"))
print("GONE", not os.path.isdir(H + "/maya/2024/scripts/ref_tool"), "ref_tool" not in sys.modules)
""" % (os.path.join(HERE, "fake_maya"), os.path.dirname(folder), home.replace("\\", "/"))
    env = dict(os.environ, HOME=home, USERPROFILE=home)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    text = r.stdout + r.stderr
    ok("is installed for Maya 2024" in text and "FROM" in text and os.path.basename(home) in text.split("FROM")[1],
       "drag-in install" + ("" if "is installed" in text else ": " + text[-600:]))
    ok("SHELF ['Animation']" in text, "the button goes on the open shelf")
    ok("GONE True True" in text, "uninstall takes it out")


def main():
    for f in (takes, media, keys, code_rules, updates, installer):
        f()
    return BAD


if __name__ == "__main__":
    b = main()
    print("\n%d problem(s)" % len(b))
    sys.exit(1 if b else 0)
