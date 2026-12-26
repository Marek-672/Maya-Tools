"""MKReference: bring acting reference into Maya as image planes, synced to the shot audio.

Open the window with:
    import ref_tool; ref_tool.show()
"""
VERSION = "0.1.0b16"
__version__ = VERSION


def show():
    from . import ui_window
    return ui_window.show()


def selftest():
    """Print and save a short text report: Maya, Qt, numpy, ffmpeg, sound matching."""
    from . import report
    return report.run()


def stress(n=30):
    """Crash test for Maya 2024 (PySide2): run once at work after installing."""
    from . import report
    return report.stress(n)


def check_for_updates():
    """Help > Check for updates (also on the ? menu in the window)."""
    from . import update
    return update.check_dialog()
