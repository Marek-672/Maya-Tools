"""Drag this file into a Maya viewport to install MKReference, or to change your MKReference version.

It does exactly what for_pipeline/install does, from inside Maya, using the same folder:
the builds in releases/ next to this file, installed into your own
~/maya/<this Maya's version>/scripts/ref_tool, with the copy you had moved to
scripts/.ref_tool_backups first. Nothing you had is ever deleted.

When you drop it you get:
    Install <newest>     the newest build in releases/ (the usual choice)
    Other version...     pick any build in releases/
    Roll back            put back what you had before your last install
    Uninstall            takes MKReference out of this Maya (a copy and your takes are kept)
    Cancel
Going back to an older version, or reinstalling the same one, asks first.
Close the MKReference window first.

After this first install, updates come from MKReference itself: the ? menu > Check for updates
(or the shelf button's right-click menu). Never automatic.

From the Script Editor (Python tab) instead of dragging:
    exec(open("<this folder>/DRAG_ME_INTO_MAYA.py").read())
"""
import importlib.util
import os
import re
import shutil
import sys

NAME = "ref_tool"
# The studio build fills this in from the tool's private studio settings (never in public code),
# so the exec(open(...).read()) route, which has no __file__, still finds the folder.
INSTALL_FOLDERS = []


def _here():
    f = globals().get("__file__")
    if f and os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(f)), "releases")):
        return os.path.dirname(os.path.abspath(f))
    if os.environ.get("REF_TOOL_INSTALL_FOLDER"):
        return os.environ["REF_TOOL_INSTALL_FOLDER"]
    for folder in INSTALL_FOLDERS:
        if os.path.isdir(os.path.join(folder, "releases")):
            return folder
    return os.path.dirname(os.path.abspath(f)) if f else os.getcwd()


def _forget_self():
    """Since Maya 2022 a second drop of the same file name runs the cached copy."""
    f = globals().get("__file__")
    if f:
        sys.modules.pop(os.path.splitext(os.path.basename(f))[0], None)


def _cli(here):
    """for_pipeline/install_ref_tool.py from this folder: the same code ./install runs."""
    engine = os.path.join(here, "for_pipeline", "install_ref_tool.py")
    spec = importlib.util.spec_from_file_location("ref_tool_cli_installer", engine)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.RELEASES = os.path.join(here, "releases")
    return module


def _maya_root():
    """~/maya/<version> for this Maya (MAYA_APP_DIR respected, as ./install does)."""
    import maya.cmds as cmds
    user = os.path.normpath(cmds.internalVar(userAppDir=True))
    try:
        version = str(cmds.about(majorVersion=True))
    except Exception:
        version = re.match(r"\d+", str(cmds.about(version=True))).group(0)
    return os.path.join(user, version), user, version


def _running():
    mod = sys.modules.get(NAME + ".ui_window")
    try:
        return bool(mod and mod._WIN is not None and mod._WIN.isVisible())
    except Exception:
        return False


def _park_and_forget():
    """Forget the loaded MKReference so the new copy is imported. A window from the old copy is
    stopped, hidden and kept referenced (never garbage-collected: on PySide2 that crashes)."""
    old = sys.modules.get(NAME + ".ui_window")
    win = getattr(old, "_WIN", None) if old else None
    if win is not None:
        try:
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
    for name in [m for m in sys.modules if m == NAME or m.startswith(NAME + ".")]:
        del sys.modules[name]


def _scripts_on_path(scripts):
    def add():
        if os.path.normcase(scripts) not in [os.path.normcase(p) for p in sys.path]:
            sys.path.insert(0, scripts)
    add()
    # Maya takes the first sys.path entry off after running a dropped file (meaning its
    # own folder); if that was this one, put it back afterwards.
    try:
        import maya.cmds as cmds
        cmds.evalDeferred(add, lowestPriority=True)
    except Exception:
        pass


def _old_installs_aside(cli, user, root, report):
    """Older MKReference installs that would compete with this one: a module install (b1-b5) in
    modules/ref_tool, and the separate icon folder of b6-b11. Moved, never deleted."""
    modules = os.path.join(user, "modules")
    target, mod = os.path.join(modules, NAME), os.path.join(modules, NAME + ".mod")
    if os.path.isdir(target) or os.path.isfile(mod):
        backups = os.path.join(modules, ".ref_tool_backups")
        os.makedirs(backups, exist_ok=True)
        if os.path.isdir(target):
            shutil.move(target, cli.backup_path(backups, "%s_module" % NAME))
        if os.path.isfile(mod):
            shutil.move(mod, cli.backup_path(backups, "%s_mod" % NAME))
        report.append("An old MKReference module install was moved to %s." % backups)


# ------------------------------------------------------------------ dialogs
def _ask(message, buttons, quiet, default):
    if quiet:
        return default
    import maya.cmds as cmds
    return cmds.confirmDialog(title="MKReference", message=message, button=buttons,
                              defaultButton=buttons[0], cancelButton=buttons[-1], dismissString=buttons[-1])


def _tell(message, quiet):
    print("MKReference: " + message.replace("\n", "\n    "))
    if not quiet:
        import maya.cmds as cmds
        cmds.confirmDialog(title="MKReference", message=message, button=["OK"])


def _pick_version(versions, installed, quiet):
    """Buttons for the builds in releases/, newest first (the 6 newest plus the oldest)."""
    if quiet:
        return None
    rows = list(reversed(versions))
    shown = rows[:6] + ([rows[-1]] if len(rows) > 6 else [])
    labels = [v + (" (installed)" if v == installed else "") for v in shown]
    answer = _ask("Which version? You have %s now." % (installed or "none"), labels + ["Cancel"], False, "Cancel")
    return shown[labels.index(answer)] if answer in labels else None


def _uninstall(cli, root, target, installed, quiet):
    if not installed:
        message = "MKReference isn't installed in this Maya."
        _tell(message, quiet)
        return message
    if _ask("Take MKReference %s out of this Maya?\n\nPlanes already in your scenes stay, and so do your takes and settings "
            "(~/.ref_tool)." % installed, ["Uninstall", "Cancel"], quiet, "Uninstall") != "Uninstall":
        return "cancelled"
    _scripts_on_path(os.path.dirname(target))
    try:
        import ref_tool.install
        buttons = ref_tool.install.remove_shelf_buttons()
    except Exception as error:
        buttons = 0
        print("MKReference: shelf button not removed (%s)" % error)
    _park_and_forget()
    backups = os.path.join(root, "scripts", ".ref_tool_backups")
    os.makedirs(backups, exist_ok=True)
    shutil.move(target, cli.backup_path(backups, "ref_tool_%s" % installed))
    message = "MKReference %s is uninstalled (%d shelf button%s removed). A copy is in %s." % (
        installed, buttons, "" if buttons == 1 else "s", backups)
    _tell(message, quiet)
    return message


# ------------------------------------------------------------------ the work
def run(quiet=False, choice=None, version=None):
    """The drop. `choice` ("newest" | "version" | "rollback") and `version` skip the
    dialogs (for scripts and tests). Returns the report text."""
    if _running():
        message = "MKReference is open in this Maya: close the MKReference window first, then drag this file in again."
        _tell(message, quiet)
        return message
    here = _here()
    if not os.path.isfile(os.path.join(here, "for_pipeline", "install_ref_tool.py")):
        message = ("Can't find MKReference's install folder (looked in %s). Drag DRAG_ME_INTO_MAYA.py in from "
                   "its own folder." % (" and ".join(INSTALL_FOLDERS) or here))
        _tell(message, quiet)
        return message
    cli = _cli(here)
    root, user, maya_version = _maya_root()
    target = os.path.join(root, "scripts", NAME)
    found = cli.releases()
    if not found:
        message = "No builds found in %s. This file must stay in its folder, next to releases/." % cli.RELEASES
        _tell(message, quiet)
        return message
    versions = sorted(found, key=cli.version_key)
    newest = versions[-1]
    installed = cli.version_of(target)
    can_roll_back = bool(cli.backups_of(root))

    if choice is None:
        buttons = ["Install %s" % newest, "Other version..."] + (["Roll back"] if can_roll_back else []) + \
            (["Uninstall"] if installed else []) + ["Cancel"]
        answer = _ask("Maya %s\n\nInstalled now:  %s\nNewest build:  %s\n\nWhat would you like to do?"
                      % (maya_version, installed or "none", newest), buttons, quiet, buttons[0])
        choice = {buttons[0]: "newest", "Other version...": "version", "Roll back": "rollback",
                  "Uninstall": "uninstall"}.get(answer)
    if choice is None:
        return "cancelled"

    if choice == "uninstall":
        return _uninstall(cli, root, target, installed, quiet)

    report = []
    if choice == "rollback":
        previous = cli.version_of(cli.backups_of(root)[-1]) if can_roll_back else None
        if not previous:
            message = "Nothing to roll back to: no earlier install was backed up."
            _tell(message, quiet)
            return message
        if _ask("Go back from %s to %s (what you had before your last install)?" % (installed, previous),
                ["Roll back", "Cancel"], quiet, "Roll back") != "Roll back":
            return "cancelled"
        _old_installs_aside(cli, user, root, report)
        old, new = cli.rollback(root, log=report.append)
    else:
        if choice == "version":
            version = version or _pick_version(versions, installed, quiet)
            if not version:
                return "cancelled"
        else:
            version = newest
        if version not in found:
            message = "Version %s isn't in releases/. There: %s" % (version, ", ".join(versions))
            _tell(message, quiet)
            return message
        if installed == version:
            if _ask("MKReference %s is already installed. Install it again?" % version,
                    ["Install again", "Cancel"], quiet, "Install again") != "Install again":
                return "cancelled"
        elif installed and installed != "unknown" and cli.version_key(version) < cli.version_key(installed):
            if _ask("This goes BACK from %s to the older %s.\n\nYour takes and settings stay where they are, "
                    "and %s is kept so you can return to it (drop this file again, or Roll back)."
                    % (installed, version, installed), ["Go back to " + version, "Cancel"], quiet,
                    "Go back to " + version) != "Go back to " + version:
                return "cancelled"
        _old_installs_aside(cli, user, root, report)
        old, new, _icons = cli.install_zip(found[version], root, log=report.append)

    scripts = os.path.join(root, "scripts")
    _scripts_on_path(scripts)
    _park_and_forget()
    try:
        import ref_tool.install
        shelf_note = "The MKReference button is on the %r shelf tab." % ref_tool.install.shelf()
    except Exception as error:
        shelf_note = ("The shelf button couldn't be made (%s). In the Script Editor (Python tab) run:\n"
                      "    import ref_tool.install; ref_tool.install.shelf()" % error)
    lines = ["MKReference %s is installed for Maya %s%s." % (new, maya_version, (" (was %s)" % old) if old else ""),
             "No restart needed: click the MKReference button.", shelf_note,
             "Later updates: in MKReference, ? > Check for updates.",
             "Any other Maya that is open keeps the old MKReference until it is closed.", ""]
    lines += report
    message = "\n".join(lines).rstrip()
    _tell(message, quiet)
    return message


def onMayaDroppedPythonFile(*args):
    _forget_self()
    run()


if __name__ == "__main__":          # exec(open(".../DRAG_ME_INTO_MAYA.py").read()) in the Script Editor
    run()
