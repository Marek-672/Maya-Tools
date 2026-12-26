"""MKReference's shelf button. In Maya's Script Editor (Python tab):

    import ref_tool.install; ref_tool.install.shelf()

Copies the icons into your Maya prefs and puts a MKReference button on the shelf that's open
(the one artists usually want it on). Run it again any time: a MKReference button already on any
shelf is updated where it is instead of adding a second one.
"""
import os
import shutil

import maya.cmds as cmds
import maya.mel as mel

HERE = os.path.dirname(os.path.abspath(__file__))
COMMAND = "import ref_tool; ref_tool.show()"
TIP = "MKReference: reference movies as image planes, takes found by sound"
MENU = [("Check for updates...", "import ref_tool; ref_tool.check_for_updates()"),
        ("Self-test", "import ref_tool; ref_tool.selftest()")]


def _copy_icons():
    src = os.path.join(HERE, "icons")
    dst = os.path.join(cmds.internalVar(userPrefDir=True), "icons")
    existed = os.path.isdir(dst)
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        if name.endswith(".png"):
            shutil.copy2(os.path.join(src, name), os.path.join(dst, name))
    # Maya only finds icons by name in folders that existed when it started.
    return "ref_tool.png" if existed else os.path.join(dst, "ref_tool.png").replace("\\", "/")


def _command_text(button):
    """A shelf button's command as text, or "" (studio buttons can hold a Python function)."""
    try:
        command = cmds.shelfButton(button, query=True, command=True)
    except Exception:
        return ""
    return command if isinstance(command, str) else ""


def _ref_buttons():
    top = mel.eval("$refShelfTop = $gShelfTopLevel")
    out = []
    for tab in cmds.tabLayout(top, query=True, childArray=True) or []:
        for button in cmds.shelfLayout(tab, query=True, childArray=True) or []:
            try:
                if cmds.objectTypeUI(button) != "shelfButton":
                    continue
            except RuntimeError:
                continue
            if "ref_tool.show()" in _command_text(button):
                out.append((tab, button))
    return out


def _button(flags, button=None):
    args = (button,) if button else ()
    try:
        return cmds.shelfButton(*args, **dict(flags, menuItem=[list(m) for m in MENU],
                                              menuItemPython=list(range(len(MENU)))))
    except (TypeError, RuntimeError) as error:
        print("MKReference: shelf button without its right-click menu (%s)" % error)
        return cmds.shelfButton(*args, **flags)


def shelf(tab=None):
    """Make or update the MKReference button. Returns the shelf tab it's on.

    tab=None: the shelf that's open now (a name puts it there, made if needed)."""
    image = _copy_icons()
    top = mel.eval("$refShelfTop = $gShelfTopLevel")
    flags = dict(image=image, label="MKReference", annotation=TIP, imageOverlayLabel="", command=COMMAND,
                 sourceType="python")
    existing = _ref_buttons()
    if existing:
        for where, button in existing:
            _button(dict(flags, edit=True), button)
        tab = existing[0][0]
    else:
        if tab is None:
            tab = cmds.tabLayout(top, query=True, selectTab=True)
        elif not cmds.shelfLayout(tab, exists=True):
            mel.eval('addNewShelfTab "%s"' % tab)
        _button(dict(flags, parent=tab))
    try:
        cmds.tabLayout(top, edit=True, selectTab=tab)
    except RuntimeError:
        pass
    mel.eval("saveAllShelves $gShelfTopLevel")
    return tab


def remove_shelf_buttons():
    found = _ref_buttons()
    for _tab, button in found:
        cmds.deleteUI(button)
    if found:
        mel.eval("saveAllShelves $gShelfTopLevel")
    return len(found)
