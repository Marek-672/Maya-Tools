"""0.9.0b28: ending a background Maya ends what its launcher started too."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from bgcache.system import linux

if os.name != "nt":
    # a launcher script that starts a child and waits, like a studio's studiomaya
    proc = subprocess.Popen(["sh", "-c", "sleep 300 & wait"], **linux.hidden_console())
    time.sleep(0.3)
    kids = subprocess.run(["pgrep", "-g", str(proc.pid)], stdout=subprocess.PIPE, universal_newlines=True).stdout.split()
    assert len(kids) >= 2, kids
    linux.kill_tree(proc)
    proc.wait(5)
    time.sleep(0.3)
    out = subprocess.run(["ps", "-o", "stat=", "-g", str(proc.pid)], stdout=subprocess.PIPE,
                         universal_newlines=True).stdout.split()
    left = [st for st in out if not st.startswith("Z")]    # a zombie is dead, just not yet collected
    assert not left, "still running: %s" % out
    print("ok: killing the launcher ends the program it started (its whole group)")
    linux.kill_tree(proc)            # already gone: no error
    print("ok: ending something already gone is harmless")

src = lambda n: open(os.path.join(os.path.dirname(HERE), "bgcache", n)).read()
assert "common.kill_tree(worker)" in src("controller.py") and "common.kill_tree(old)" in src("controller_gpu.py")
assert "kill_tree = _impl.kill_tree" in src("system/__init__.py") and "kill_tree = linux.kill_tree" in src("system/macos.py")
assert "def kill_tree" in src("system/windows.py") and '"/T"' in src("system/windows.py")
print("ok: Stop while starting and the GPU restart end the hidden Maya through kill_tree, on every system")
