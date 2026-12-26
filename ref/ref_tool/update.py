"""Updates, only when you ask: the ? menu > Check for updates in the MKReference window (or the
shelf button's right-click menu). Nothing checks by itself and nothing installs by itself.

Where it looks: the studio profile's "releases_folder" (a folder or a list, first one seen
wins), holding ref_tool_<version>.zip builds (ref_tool/ at the top). Without one, the
published releases on GitHub (tags ref_tool-v<version>, download ref_tool-<version>.zip).

"Update" in your Maya:
  1. stops the MKReference window (it is parked, never destroyed: PySide2 safety),
  2. copies the installed ref_tool folder to .ref_tool_backups beside it,
  3. puts the new ref_tool in its place (a zip without a profile.json keeps yours),
  4. forgets the old code in this Maya and opens the new MKReference.
Other Mayas that are open keep the old MKReference until they're closed.
"""
import glob
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile

ZIP_RE = re.compile(r"^ref_tool_(\d[\w.]*)\.zip$")


def version_key(v):
    """Sort key: 0.7.5 < 0.8.0b1 < 0.8.0b2 < 0.8.0 (test builds before the release)."""
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?(?:(a|b|rc)(\d+))?", v or "")
    if not m:
        return (-1, -1, -1, -1, -1, v or "")
    major, minor, patch, tag, n = m.groups()
    stage = {"a": 0, "b": 1, "rc": 2}.get(tag, 3)
    return (int(major), int(minor), int(patch or 0), stage, int(n or 0), v)


def folders(folder):
    """The releases folder setting as a list: one folder, or (0.9.0b3) a list
    tried in order, e.g. a folder every site sees first, then the old one."""
    if not folder:
        return []
    if isinstance(folder, (list, tuple)):
        return [os.path.expanduser(f) for f in folder if f]
    return [os.path.expanduser(folder)]


def releases(folder):
    """{version: zip path} in the releases folder(s), or their releases/
    subfolder (the install folder's layout). The first folder listed wins
    when two hold the same version. Unreadable folder: skipped."""
    out = {}
    for base in folders(folder):
        for where in (os.path.join(base, "releases"), base):
            try:
                names = sorted(os.listdir(where))
            except (OSError, TypeError):
                continue
            for name in names:
                m = ZIP_RE.match(name)
                if m:
                    out.setdefault(m.group(1), os.path.join(where, name))
    return out


def newer_release(folder, current):
    """(version, zip path) of the newest release newer than `current`, else None."""
    found = releases(folder)
    if not found:
        return None
    best = max(found, key=version_key)
    if version_key(best) <= version_key(current):
        return None
    return best, found[best]


def _version_of(package_dir):
    try:
        with open(os.path.join(package_dir, "__init__.py")) as handle:
            m = re.search(r"(?:__version__|VERSION)\s*=\s*['\"]([^'\"]+)", handle.read())
        return m.group(1) if m else "unknown"
    except (IOError, OSError):
        return "unknown"


def install_over(zip_path, package_dir, log=print):
    """Replace the MKReference folder `package_dir` with the one in `zip_path`.
    Returns (old version, new version, backup folder). Raises RuntimeError
    with a plain message when it can't (and then nothing has changed)."""
    package_dir = os.path.abspath(package_dir)
    parent = os.path.dirname(package_dir)
    if not os.access(parent, os.W_OK) or not os.access(package_dir, os.W_OK):
        raise RuntimeError("MKReference is installed in %s and you can't write there. "
                           "Ask the pipeline team to install %s." % (parent, os.path.basename(zip_path)))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    tmp = tempfile.mkdtemp(prefix="ref_tool_update_")
    try:
        try:
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(tmp)
        except (IOError, OSError, zipfile.BadZipfile) as error:
            raise RuntimeError("Couldn't read %s: %s" % (zip_path, error))
        source = _package_in(tmp)
        if not source:
            raise RuntimeError("%s doesn't look like a MKReference release (no ref_tool/ui_window.py inside)."
                               % zip_path)
        old, new = _version_of(package_dir), _version_of(source)
        old_profile = os.path.join(package_dir, "profile.json")
        if os.path.isfile(old_profile) and not os.path.isfile(os.path.join(source, "profile.json")):
            shutil.copy2(old_profile, source)              # a zip without a profile keeps yours
        backups = os.path.join(parent, ".ref_tool_backups")
        os.makedirs(backups, exist_ok=True)
        backup = os.path.join(backups, "ref_tool_%s_%s" % (old, stamp))
        shutil.copytree(package_dir, backup, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        log("MKReference update: %s backed up to %s" % (old, backup))
        # Swap by renaming, so a failure halfway leaves the old copy in place.
        aside = package_dir + ".old_" + stamp
        os.rename(package_dir, aside)
        try:
            shutil.copytree(source, package_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        except Exception:
            shutil.rmtree(package_dir, ignore_errors=True)
            os.rename(aside, package_dir)
            raise
        shutil.rmtree(aside, ignore_errors=True)
        return old, new, backup
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _package_in(folder):
    """The MKReference package inside an unpacked release: ref_tool/ at the top
    (releases folder zips) or <name>/module/scripts/ref_tool (the downloads
    on GitHub, as build_release.py makes them). None if neither."""
    for path in [os.path.join(folder, "ref_tool")] + sorted(
            glob.glob(os.path.join(folder, "*", "module", "scripts", "ref_tool"))):
        if os.path.isfile(os.path.join(path, "ui_window.py")):
            return path
    return None


# ------------------------------------------------- going back (0.9.0b6)
def _backup_folders(install_dir):
    """The .ref_tool_backups folders an install keeps old copies in: next to
    the MKReference folder (updates from the player, the studio installer) and,
    for a module install, in Maya's modules folder (the drag-and-drop)."""
    out, folder = [], os.path.abspath(install_dir or "")
    for _ in range(3):
        backups = os.path.join(folder, ".ref_tool_backups")
        if os.path.isdir(backups):
            out.append(backups)
        folder = os.path.dirname(folder)
    return out


def _package_of_backup(path):
    for candidate in (path, os.path.join(path, "ref_tool"), os.path.join(path, "scripts", "ref_tool")):
        if os.path.isfile(os.path.join(candidate, "ui_window.py")):
            return candidate
    return None


def earlier_versions(install_dir, current, releases_folder=None):
    """Versions older than `current` that can be put back without going
    online, newest first: [{version, where, path (a backup folder) or zip,
    saved (time)}]. A version both kept on this computer and in the
    releases folder is listed once (the copy on this computer)."""
    found = {}
    for backups in _backup_folders(install_dir):
        for name in os.listdir(backups):
            package = _package_of_backup(os.path.join(backups, name))
            version = _version_of(package) if package else "unknown"
            if version == "unknown" or version_key(version) >= version_key(current):
                continue
            saved = os.path.getmtime(os.path.join(backups, name))
            if version not in found or saved > found[version].get("saved", 0):
                found[version] = {"version": version, "where": "on this computer", "path": package,
                                  "saved": saved}
    for version, path in releases(releases_folder).items():
        if version not in found and version_key(version) < version_key(current):
            found[version] = {"version": version, "where": "releases folder", "zip": path}
    return sorted(found.values(), key=lambda v: version_key(v["version"]), reverse=True)


def zip_backup(package, dest_folder):
    """A kept copy as a release zip (ref_tool/ at the top), so going back
    installs the same way as updating (and keeps the copy you leave)."""
    os.makedirs(dest_folder, exist_ok=True)
    path = os.path.join(dest_folder, "ref_tool_%s_kept.zip" % _version_of(package))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder, dirs, files in os.walk(package):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if not name.endswith(".pyc"):
                    full = os.path.join(folder, name)
                    archive.write(full, os.path.join("ref_tool", os.path.relpath(full, package)))
    return path


# ---------------------------------------------------------------- GitHub
TAG_PREFIX = "ref_tool-v"


def _plain_network_error(error):
    """A network failure in words an artist can act on."""
    code = getattr(error, "code", None)
    text = str(getattr(error, "reason", "") or error)
    if code == 404:
        return "the releases page can't be found (it may not be public yet)"
    if code in (403, 429):
        return "GitHub is busy right now (too many checks); try again later"
    if "CERTIFICATE" in text.upper():
        return "this Maya's Python can't verify GitHub's certificate"
    if code:
        return "GitHub answered with an error (%s)" % code
    return "no connection to GitHub (%s)" % text[:80]


def _get(url, timeout, accept="application/vnd.github+json"):
    import urllib.request
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "ref_tool"})
    return urllib.request.urlopen(request, timeout=timeout)


def github_releases(repo, timeout=8.0):
    """MKReference's published releases on GitHub, newest first: dicts with
    version, notes, page and assets {file name: download url}. Raises
    RuntimeError with a plain message when GitHub can't be reached."""
    import json
    try:
        with _get("https://api.github.com/repos/%s/releases?per_page=50" % repo, timeout) as answer:
            data = json.loads(answer.read().decode("utf-8"))
    except Exception as error:     # urllib's many error types: all become one plain message
        raise RuntimeError(_plain_network_error(error))
    out = []
    for release in data if isinstance(data, list) else []:
        tag = release.get("tag_name") or ""
        if release.get("draft") or not tag.startswith(TAG_PREFIX):
            continue                # drafts, and other tools' releases in the same repository
        out.append({"version": tag[len(TAG_PREFIX):], "notes": release.get("body") or "",
                    "page": release.get("html_url") or "",
                    "assets": {a.get("name"): a.get("browser_download_url")
                               for a in release.get("assets") or []}})
    out.sort(key=lambda r: version_key(r["version"]), reverse=True)
    return out


def check_github(repo, current, timeout=8.0):
    """What Help > Check for updates shows, from GitHub: a dict with state
    "newer" (and version, notes, page, zip_url, zip_name), "latest" or
    "error" (and message, page)."""
    page = "https://github.com/%s/releases" % repo
    try:
        found = github_releases(repo, timeout)
    except RuntimeError as error:
        return {"state": "error", "message": str(error), "page": page}
    if not found:
        return {"state": "error", "message": "no MKReference releases there yet", "page": page}
    newest = found[0]
    if version_key(newest["version"]) <= version_key(current):
        return {"state": "latest", "version": current, "page": page}
    name = "ref_tool-%s.zip" % newest["version"]
    url = newest["assets"].get(name)
    if not url:
        return {"state": "error", "page": newest["page"] or page,
                "message": "%s is out, but without a %s download" % (newest["version"], name)}
    return {"state": "newer", "version": newest["version"], "notes": newest["notes"],
            "page": newest["page"] or page, "zip_url": url, "zip_name": name}


def check_folder(folder, current):
    """The same answer as check_github, from a studio releases folder (or a
    list of them)."""
    listed = folders(folder)
    if not any(os.path.isdir(f) for f in listed):
        return {"state": "error", "message": "can't see the releases folder %s" % " or ".join(listed or ["(none set)"])}
    found = newer_release(folder, current)
    if not found:
        return {"state": "latest", "version": current}
    return {"state": "newer", "version": found[0], "zip": found[1], "notes": ""}


def download(url, dest_folder, name, timeout=60.0):
    """Save a release zip; returns its path. Raises RuntimeError (plain)."""
    os.makedirs(dest_folder, exist_ok=True)
    path = os.path.join(dest_folder, name)
    part = path + ".part"
    try:
        answer = _get(url, timeout, accept="application/octet-stream")
    except Exception as error:     # urllib's many error types: one plain message
        raise RuntimeError(_plain_network_error(error))
    try:
        with answer, open(part, "wb") as out:
            shutil.copyfileobj(answer, out)
        os.replace(part, path)
    except Exception as error:     # cut off or disk full: no half file left behind
        if os.path.exists(part):
            os.remove(part)
        raise RuntimeError("the download didn't finish (%s)" % error)
    with zipfile.ZipFile(path) as archive:
        inner = [n for n in archive.namelist() if ZIP_RE.match(os.path.basename(n))]
        if not inner:
            raise RuntimeError("the download isn't a MKReference release")
        build = os.path.join(dest_folder, os.path.basename(inner[-1]))      # releases/ref_tool_<version>.zip
        with archive.open(inner[-1]) as src, open(build, "wb") as out:
            shutil.copyfileobj(src, out)
    return build



# ------------------------------------------------------------------ in Maya
def _copy_icons(package_dir):
    try:
        import maya.cmds as cmds
        icons = os.path.join(cmds.internalVar(userPrefDir=True), "icons")
        os.makedirs(icons, exist_ok=True)
        for png in glob.glob(os.path.join(package_dir, "icons", "*.png")):
            shutil.copy2(png, icons)
    except Exception as error:                 # icons are cosmetic
        print("MKReference update: icons not copied: %s" % error)


def park_and_forget():
    """Stop the loaded MKReference window and forget the loaded code, so the next import is the
    new copy. The old window is hidden and kept referenced, never garbage-collected
    (on PySide2 that can crash Maya later)."""
    old = sys.modules.get("ref_tool.ui_window")
    win = getattr(old, "_WIN", None) if old else None
    was_open = False
    if win is not None:
        try:
            was_open = bool(win.isVisible())
            win.park() if hasattr(win, "park") else win.hide()
        except Exception:
            pass
        try:
            import builtins
            keep = getattr(builtins, "_ref_tool_parked", None)
            if keep is None:
                keep = []
                builtins._ref_tool_parked = keep
            keep.append((old, win))
        except Exception:
            pass
    for name in [n for n in sys.modules if n == "ref_tool" or n.startswith("ref_tool.")]:
        sys.modules.pop(name, None)
    return was_open


OTHER_MAYAS = "Any other Maya that is open keeps the old MKReference until it is closed."


def install_and_reload(zip_path):
    """Install zip_path over the loaded MKReference, reload, reopen. Returns (ok, message)."""
    import importlib
    import ref_tool
    package_dir = os.path.dirname(os.path.abspath(ref_tool.__file__))
    current = getattr(ref_tool, "VERSION", "unknown")
    try:
        before, after, backup = install_over(zip_path, package_dir)
    except Exception as error:
        return False, "The update didn't install:\n\n%s\n\nRef %s is still installed." % (error, current)
    _copy_icons(package_dir)
    was_open = park_and_forget()
    importlib.invalidate_caches()
    parent = os.path.dirname(package_dir)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    try:
        new = importlib.import_module("ref_tool")
    except Exception as error:
        return False, ("MKReference %s is installed, but this Maya couldn't load it (%s). Restart Maya to finish."
                       % (after, error))
    try:
        import ref_tool.install
        ref_tool.install.shelf()
    except Exception as error:
        print("MKReference update: shelf button not updated (%s)" % error)
    if was_open:
        try:
            import maya.cmds as cmds
            cmds.evalDeferred(new.show, lowestPriority=True)
        except Exception:
            pass
    print("MKReference: updated %s -> %s (the old copy is in %s)." % (before, after, backup))
    return True, "MKReference %s is installed (was %s). The old copy is kept.\n\n%s" % (after, before, OTHER_MAYAS)


def _ask(message, buttons):
    import maya.cmds as cmds
    return cmds.confirmDialog(title="MKReference", message=message, button=buttons, defaultButton=buttons[0],
                              cancelButton=buttons[-1], dismissString=buttons[-1])


def _go_back(current):
    """Offer earlier versions (kept copies first, then the releases folder)."""
    import ref_tool
    from . import profile
    install_dir = os.path.dirname(os.path.abspath(ref_tool.__file__))
    found = earlier_versions(install_dir, current, profile.releases_folder())
    if not found:
        _ask("No earlier MKReference version to go back to.", ["OK"])
        return False
    shown = found[:6]
    labels = ["%s (%s)" % (v["version"], v["where"]) for v in shown]
    answer = _ask("Go back to which version? You have %s.\nThe version you leave is kept." % current,
                  labels + ["Cancel"])
    if answer not in labels:
        return False
    pick = shown[labels.index(answer)]
    zip_path = pick.get("zip") or zip_backup(pick["path"], tempfile.mkdtemp(prefix="ref_tool_back_"))
    ok, message = install_and_reload(zip_path)
    _ask(message, ["OK"])
    return ok


def check_dialog():
    """Help > Check for updates. Returns True when MKReference was changed."""
    import ref_tool
    from . import profile
    current = getattr(ref_tool, "VERSION", "unknown")
    folder, repo = profile.releases_folder(), profile.github_repo()
    if folder:
        result = check_folder(folder, current)
    elif repo:
        result = check_github(repo, current)
    else:
        result = {"state": "error", "message": "no releases folder is set for MKReference on this machine"}
    if result["state"] == "error":
        answer = _ask("MKReference %s\n\nCouldn't check for updates: %s." % (current, result["message"]),
                      ["OK", "Earlier versions..."])
        return _go_back(current) if answer == "Earlier versions..." else False
    if result["state"] == "latest":
        answer = _ask("You have the newest MKReference (%s)." % current, ["OK", "Earlier versions..."])
        return _go_back(current) if answer == "Earlier versions..." else False
    answer = _ask("MKReference %s is ready (you have %s).\n\nUpdate now? The version you have is kept, and MKReference "
                  "reopens with the new one. %s" % (result["version"], current, OTHER_MAYAS),
                  ["Update", "Earlier versions...", "Not now"])
    if answer == "Earlier versions...":
        return _go_back(current)
    if answer != "Update":
        return False
    zip_path = result.get("zip")
    if not zip_path:
        try:
            zip_path = download(result["zip_url"], tempfile.mkdtemp(prefix="ref_tool_download_"), result["zip_name"])
        except (RuntimeError, OSError, zipfile.BadZipfile) as error:
            _ask("The update didn't download: %s.\n\nRef %s is still installed." % (error, current), ["OK"])
            return False
    ok, message = install_and_reload(zip_path)
    _ask(message, ["OK"])
    return ok
