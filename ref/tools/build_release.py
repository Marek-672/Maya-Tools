#!/usr/bin/env python3
"""Build the public download from this source folder.

    python3 tools/build_release.py [out_folder]

Makes ref_tool-<version>.zip, one download for Windows, macOS and Linux:
    ref_tool-<version>/DRAG_ME_INTO_MAYA.py    drag into a Maya viewport
    ref_tool-<version>/README.txt, LICENSE
    ref_tool-<version>/releases/ref_tool_<version>.zip
    ref_tool-<version>/for_pipeline/           the same install from a terminal
Never includes studio_private/ or a profile.json.
"""
import os
import re
import shutil
import sys
import tempfile
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def version():
    return re.search(r'VERSION = "([^"]+)"', open(os.path.join(REPO, "ref_tool", "__init__.py")).read()).group(1)


def _zip(path, folder, top):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for here, dirs, files in os.walk(folder):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for n in sorted(files):
                if not n.endswith(".pyc") and n != "profile.json":
                    full = os.path.join(here, n)
                    z.write(full, os.path.join(top, os.path.relpath(full, folder)).replace(os.sep, "/"))
    return path


def build(out):
    os.makedirs(out, exist_ok=True)
    v = version()
    tmp = tempfile.mkdtemp()
    try:
        root = os.path.join(tmp, "ref_tool-" + v)
        os.makedirs(os.path.join(root, "releases"))
        os.makedirs(os.path.join(root, "for_pipeline"))
        _zip(os.path.join(root, "releases", "ref_tool_%s.zip" % v), os.path.join(REPO, "ref_tool"), "ref_tool")
        shutil.copy2(os.path.join(REPO, "tools", "drag_into_maya.py"), os.path.join(root, "DRAG_ME_INTO_MAYA.py"))
        shutil.copy2(os.path.join(REPO, "tools", "download_README.txt"), os.path.join(root, "README.txt"))
        shutil.copy2(os.path.join(REPO, "LICENSE"), root)
        for n in ("install", "install_ref_tool.py"):
            shutil.copy2(os.path.join(REPO, "tools", n), os.path.join(root, "for_pipeline", n))
        return _zip(os.path.join(out, "ref_tool-%s.zip" % v), root, "ref_tool-" + v)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "dist")))
