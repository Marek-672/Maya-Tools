bgcache: install folder

  >>>  To install or update: paste these lines into the Script Editor, Python tab, and run them:

import os, runpy
p = "{INSTALL_FOLDER}/DRAG_ME_INTO_MAYA.py"
runpy.run_path(p)["run"](choice="newest") if os.path.isfile(p) else print("bgcache: can't see " + p)

  (or drag DRAG_ME_INTO_MAYA.py into a Maya viewport)  <<<

DRAG_ME_INTO_MAYA.py is the only file artists need (the lines above run it). Dragged in, it shows what you have and the newest
build, and offers:
    Install <newest>     the usual choice
    Other version...     any build in releases/
    Roll back            what you had before your last install
Going back to an older build asks first. Nothing is ever deleted: the copy you
had is kept in ~/maya/<version>/scripts/.bgcache_backups/. Stop bgcache before
dropping it. It installs for the Maya you drop it into.

After the first install, updates come from the player: the bgcache menu > Check
for updates (Help menu before 0.9.0b30) (it looks in this folder's releases/).

What's here:
    DRAG_ME_INTO_MAYA.py   drag into Maya (keep it in this folder, next to releases/)
    releases/              every build, bgcache_<version>.zip; add a build by dropping its zip in
    for_pipeline/          for whoever looks after this folder (artists can ignore it):
                             publish_bgcache.py       puts a new build in place (see below)
                             check_bgcache_share.sh   checks the /projects link and the permissions
                             install                  the same install from a terminal

PUBLISHING A NEW BUILD: paste PASTE_bgcache_<version>.py into the Script
Editor (Python tab) and run it. It checks the text, puts the build in
releases/ (and the new scripts where they belong), makes everything readable by
everyone and ends with "done" (or says what's wrong). By hand: with
install_folder_update_<version>.zip in ~/Downloads, run
    python3 for_pipeline/publish_bgcache.py

FROM A TERMINAL (close Maya first), in for_pipeline/:
    ./install                    installs the newest build in releases/
    ./install --list             every build, and which one you have
    ./install --version 0.9.0b5  installs that exact build
    ./install --rollback         puts back what you had before your last install
    ./install --maya 2025        for another Maya version (default 2024)
Both ways install to the same place and share the same backups.
