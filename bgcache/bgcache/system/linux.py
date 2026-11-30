"""Linux: bgcache's original behaviour (the studio's), unchanged."""
import os
import subprocess
import sys

from bgcache.system._shared import first, maya_location, on_path

NAME = "linux"


def _running_binary():
    """The binary this Maya is actually running, e.g. .../maya.bin."""
    try:
        exe = os.path.realpath("/proc/self/exe")
        return exe if os.path.basename(exe).startswith("maya") else None
    except Exception:  # no /proc (not Linux): unknown
        return None


def find_maya(extra_names=()):
    """Same Maya binary as this session if possible, so it shares the exact
    setup. extra_names: studio wrapper commands to try on the PATH last (the
    profile's maya_wrappers)."""
    loc = maya_location()
    return first([os.path.join(loc, "bin", "maya") if loc else None, _running_binary()]
                 + on_path(("maya",) + tuple(extra_names)))


def find_mayapy():
    loc = maya_location()
    exe = _running_binary()
    return first([os.path.join(loc, "bin", "mayapy") if loc else None,
                  os.path.join(os.path.dirname(exe), "mayapy") if exe else None]
                 + on_path(("mayapy",)))


def pid_alive(pid):
    """True if the process exists."""
    if not pid:
        return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def hidden_console():
    """No terminal for the programs bgcache starts (0.9.0b7). Started from a
    terminal as a background job (studiomaya &), a child that touched the
    terminal got the whole job paused ("Suspended (tty output)"), the
    artist's Maya too. Their own session and no stdin: never paused."""
    return {"stdin": subprocess.DEVNULL, "start_new_session": True}


def kill_tree(proc):
    """End a program bgcache started, and everything it started (0.9.0b28).
    A studio launcher (studiomaya) is a script that starts maya.bin: killing only
    the script left the hidden Maya running. Each program bgcache starts has
    its own session (hidden_console), so its whole group goes."""
    import signal
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, AttributeError):    # already gone, or not a group leader: the program itself
        try:
            proc.kill()
        except OSError:                  # already gone
            pass


def retrying(fn):
    return fn()
