#!/usr/bin/env python3
"""Every automatic check. No Maya needed: a small stand-in is in fake_maya/.
Needs numpy, PySide6 (or PySide2) and ffmpeg on the PATH."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
bad = 0
for name, extra in (("test_core.py", {}), ("test_window.py", {}), ("test_window.py", {"REF_TEST_WIDE": "135"})):
    print("=== " + name + (" (wide font)" if extra else ""), flush=True)
    bad += subprocess.call([sys.executable, os.path.join(HERE, name)], env=dict(os.environ, **extra)) != 0
print("ALL PASSED" if not bad else "%d run(s) with problems" % bad)
sys.exit(1 if bad else 0)
