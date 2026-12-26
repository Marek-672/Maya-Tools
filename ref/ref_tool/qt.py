"""PySide6 first (Maya 2025+), PySide2 fallback (Maya 2024)."""
try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from shiboken6 import wrapInstance
    QT6 = True
except ImportError:  # pragma: no cover
    from PySide2 import QtCore, QtGui, QtWidgets
    from shiboken2 import wrapInstance
    QT6 = False

Qt = QtCore.Qt


def maya_main_window():
    try:
        import maya.OpenMayaUI as omui
        ptr = omui.MQtUtil.mainWindow()
        if ptr:
            return wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        pass
    return None


def has_mod(event, mod):
    """Modifier test that works with PySide6 6.8 enum flags and PySide2 ints."""
    try:
        return bool(event.modifiers() & mod)
    except TypeError:
        return bool(int(event.modifiers()) & int(mod))


def pos_x(event):
    try:
        return event.position().x()
    except AttributeError:
        return event.pos().x()


def pos_y(event):
    try:
        return event.position().y()
    except AttributeError:
        return event.pos().y()


def repolish(w):
    """Re-apply the style sheet after a dynamic property changed (sel, kind, state...).
    Never through w.style(): in Maya 2024 (PySide2) the style object's Python wrapper can be
    invalid ('Internal C++ object (QProxyStyle) already deleted'). Re-setting the widget's own
    style sheet makes Qt re-polish it without touching the style from Python."""
    try:
        ss = w.styleSheet()
        w.setStyleSheet(ss[:-1] if ss.endswith(" ") else ss + " ")
    except RuntimeError:
        pass
