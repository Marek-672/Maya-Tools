"""0.9.0b29: the player is sized like Maya's interface (Maya's own scaling)."""
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(TESTS, "test_sync.py")).read().split("sys.path.insert")[0])
sys.path.insert(0, os.path.dirname(TESTS))
from bgcache import scene

env = {}
assert scene.player_scale_env(env, 1.0, 1.0) == 1.0 and "QT_SCALE_FACTOR" not in env
env = {}
assert scene.player_scale_env(env, 1.5, 1.5) == 1.0 and "QT_SCALE_FACTOR" not in env
print("ok: Maya's scale already matches the screen's (Windows 150%, Maya following it): nothing set")
env = {}
assert scene.player_scale_env(env, 1.5, 1.0) == 1.5 and env["QT_SCALE_FACTOR"] == "1.500"
print("ok: Maya set to 150% on a 100% screen (Linux, or Maya's own setting): the player is 1.5x")
env = {"QT_SCALE_FACTOR": "2"}
assert scene.player_scale_env(env, 3.0, 2.0) == 1.5 and env["QT_SCALE_FACTOR"] == "3.000"
print("ok: a QT_SCALE_FACTOR the studio already sets is kept and multiplied")
env = {}
assert scene.player_scale_env(env, 1.25, 2.5) == 0.5 and env["QT_SCALE_FACTOR"] == "0.500"
assert scene.player_scale_env({}, 0, 1.0) == 1.0 and scene.player_scale_env({}, 20.0, 1.0) == 20.0
e = {}; scene.player_scale_env(e, 20.0, 1.0); assert e["QT_SCALE_FACTOR"] == "4.000"
print("ok: smaller works too; nonsense values are ignored or capped (0.5x to 4x)")
c = open(os.path.join(os.path.dirname(TESTS), "bgcache", "controller.py")).read()
assert "scene.player_scale_env(env, scale, dpr)" in c and "subprocess.Popen(cmd, env=env" in c
print("ok: the player is started with it")
