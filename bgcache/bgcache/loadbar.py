"""How far along a Start or Reload scene is (b33, mock-up "BGCache Loading
Bar", approved by Marek 2026-12-09). No Qt and no Maya here.

The bar fills at the speed of the last start (or reload) of the same scene,
and real steps from the background Maya (references loaded, N of M) move it
on when they're ahead. Near 90% it creeps instead of stopping, and once the
usual time has passed it says "taking longer than usual". It reaches 100%
only when the shot is open. The player remembers the times by itself
(~/.bgcache_player.json, "load_times"); nothing to set.
"""
import math

CREEP_AT = 0.9          # past this the bar creeps
CREEP_MAX = 0.08        # ... at most this much more
CREEP_S = 40.0          # ... with this time constant
CAP = 0.98              # never full before it's done
UNKNOWN_S = 120.0       # no time remembered yet: fills like this, never past 90%


def fraction(elapsed, usual=None, steps=None, done=False):
    """0..1 for the bar. usual: seconds the last one took (None: not known
    yet). steps: (done, total) references loaded so far."""
    if done:
        return 1.0
    elapsed = max(0.0, float(elapsed))
    if usual and usual > 0:
        f = elapsed / float(usual)
        if f > CREEP_AT:
            f = CREEP_AT + CREEP_MAX * (1.0 - math.exp(-(elapsed - CREEP_AT * usual) / CREEP_S))
    else:
        f = CREEP_AT * (1.0 - math.exp(-elapsed / UNKNOWN_S))
    if steps and steps[1]:
        f = max(f, 0.1 + 0.8 * min(steps[0], steps[1]) / float(steps[1]))
    return min(f, CAP)


def late(elapsed, usual=None):
    """Past the usual time (only when there is one)."""
    return bool(usual) and elapsed > usual


def clock(seconds):
    seconds = int(max(0, seconds))
    return "%d:%02d" % (seconds // 60, seconds % 60)


def clock_text(elapsed, usual=None):
    """0:40 of about 2:55 (or 0:40 the first time)."""
    if usual:
        return "%s of about %s" % (clock(elapsed), clock(usual))
    return clock(elapsed)


def step_text(steps, state=""):
    """The line under the bar: what the background Maya is doing."""
    if steps and steps[1]:
        if steps[0] < steps[1]:
            return "references %d of %d" % (min(steps[0], steps[1]), steps[1])
        return "setting up the camera…"
    return {"copying scene": "copying your Maya scene", "snapshotting": "reading your animation",
            "starting": "waiting for Maya to open", "starting background Maya...":
            "waiting for Maya to open"}.get(state, "opening the scene")


def remember(times, key, kind, seconds):
    """Note how long a start / reload took (smoothed with the last one), in
    times = {scene: {"start": s, "reload": s}}. Returns times."""
    if not key or seconds <= 0:
        return times
    entry = times.setdefault(key, {})
    old = entry.get(kind)
    entry[kind] = round(seconds if not old else (old + seconds) / 2.0, 1)
    return times
