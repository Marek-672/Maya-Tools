"""0.9.0b36: the shot's length from the studio's published cut (the OTIO
file beside each P movie), before the scene's outer range and the launcher's
STUDIO_CUT_START/END (found at a studio 2026-12-16: the launcher said 1001-1091 for
a 1001-1054 shot; the OTIO's editorial sound clips were 54 frames)."""
import os, sys, json, time, tempfile
TESTS = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(TESTS, "test_sync.py")).read().split("\nctl._on_time_changed()\n")[0])
from bgcache import scene, profile
rng = {"min": 1001, "max": 1055, "ast": 1001, "aet": 1055}
def playbackOptions(query=False, minTime=None, maxTime=None, animationStartTime=None, animationEndTime=None, **k):
    return float(rng["min" if minTime else "max" if maxTime else "ast" if animationStartTime else "aet"])
cmds.playbackOptions = playbackOptions
scene.cmds = cmds

jobs = tempfile.mkdtemp()
shot_dir = os.path.join(jobs, "BIRDS", "sq210_0080")
def otio(version, clips, broken=False):
    folder = os.path.join(shot_dir, "publish", "mov", "P_sq210_0080_anim_v%03d" % version)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "P_sq210_0080_anim_v%03d_otio.otio" % version)
    def clip(name, n):
        return {"OTIO_SCHEMA": "Clip.2", "name": name, "metadata": {},
                "source_range": {"OTIO_SCHEMA": "TimeRange.1",
                                 "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 0.0},
                                 "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": float(n)}},
                "media_reference": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": "/x/%s.wav" % name}}
    data = {"OTIO_SCHEMA": "Timeline.1", "name": "P", "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [
        {"OTIO_SCHEMA": "Track.1", "kind": "Audio", "children": [clip(n, l) for n, l in clips]}]}}
    with open(path, "w") as handle:
        handle.write("{ not json" if broken else json.dumps(data))
    return path

sounds = [("AUD_sq210_0080_%s_v002" % k, 54) for k in ("ax", "dx", "mx", "sfx", "sfxdx")]
v10 = otio(10, [(n, 90) for n, _l in sounds])
time.sleep(0.01)
v11 = otio(11, sounds + [("AUD_sq210_0070_ax_v001", 40)])
assert scene.otio_length(v11, "sq210_0080") == 54 and scene.otio_length(v11, "sq210_0099") is None
assert scene.otio_length(os.path.join(jobs, "none.otio"), "sq210_0080") is None
print("ok: an OTIO file's length for the shot: the clips naming it (another shot's clip ignored); "
      "none when nothing names it or it can't be read")

profile.use({"shot_folder": jobs + "/{show}/{shot}", "sequence_from_shot": "{sequence}_*",
             "cut_files": ["{shot_folder}/publish/mov/P_{shot}_anim_v*/P_{shot}_anim_v*_otio.otio"]})
scene_file = os.path.join(shot_dir, "scenes", "sq210_0080_anim_polish_v005.mb")
studio = {"start": "STUDIO_CUT_START", "end": "STUDIO_CUT_END", "shot": "SHOT"}
env = {"STUDIO_CUT_START": "1001", "STUDIO_CUT_END": "1091", "SHOT": "sq210_0080"}
assert scene.published_cut(scene_file) == (54, v11)
r = scene.shot_range(scene_file, studio, env)
assert r["from"] == "published" and r["cut"] == [1001, 1054] and r["file"] == v11, r
assert r["studio"] == [1001, 1091] and (r["start"], r["end"]) == (1001, 1055)   # your range past the cut is kept
print("ok: the newest published cut (v011: 54 frames) is the shot, 1001-1054, starting at the launcher's start; "
      "the launcher's 1001-1091 is kept to show; your range past it is laid out")

v12 = otio(12, sounds, broken=True)
assert scene.published_cut(scene_file) == (54, v11)      # an unreadable newest file: the one before it
rng.update(ast=1005, aet=1060, max=1055)
assert scene.shot_range(scene_file, studio, {})["cut"] == [1005, 1058]   # no launcher: starts at the outer range's start
print("ok: an unreadable newest file falls back to the version before; with no launcher numbers the cut starts "
      "where the outer range starts")

profile.use({"shot_folder": jobs + "/{show}/{shot}"})
rng.update(ast=1001, aet=1054, max=1054)
r = scene.shot_range(scene_file, studio, env)
assert r["from"] == "outer range" and r["cut"] == [1001, 1054] and r["studio"] == [1001, 1091], r
assert scene.range_text(r) == "shot 1001-1054 (outer range), your playback range 1001-1054; the launcher says 1001-1091"
print("ok: no published cut in the profile: the scene's outer range (1001-1054) wins over the launcher's 1001-1091")
profile.use(None)

c = open(os.path.join(os.path.dirname(TESTS), "bgcache", "controller.py")).read()
assert '"cut_file": shot.get("file") or "", "studio_cut": shot.get("studio"),' in c and "scene.range_text(shot)" in c
pr = open(os.path.join(os.path.dirname(TESTS), "bgcache", "player_reel.py")).read()
assert "the studio's launcher says %d-%d" in pr and '"published": "the published cut (%s)"' in pr
private = os.path.join(os.path.dirname(TESTS), "studio_private", "profile.json")
if os.path.isfile(private):                      # the studio's own copy only
    assert json.load(open(private))["cut_files"][0].endswith("_anim_v*_otio.otio")
print("ok: the Script Editor and the range's tooltip say where the length came from and what the launcher says; "
      "the studio profile points at the OTIO beside each P movie")
