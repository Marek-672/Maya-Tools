"""Takes: where each one sits in the movie and where it lands on the shot.

Two kinds of position, kept apart on purpose:
  * In/Out: shot frames the plane covers (the take's own range).
  * slip:   frames the reference is moved later (+) or earlier (-) against the shot
            after the sound match. A slip never moves a take inside the movie.

Movie frame shown at shot frame f:  m(f) = f + base - slip
base = round(line_time * 24) - sound_start   (sound_start = shot frame where the line's sound starts)
"""
import json
import string

FPS = 24


class Take(object):
    def __init__(self, tid, t=None, quality="strong", cover=1.0, match_frac=1.0, drift_ms=0.0,
                 manual=False, base=0, first=1001, last=1096, slip=0):
        self.id = tid
        self.t = t                    # movie seconds where the line starts (None: manual, not lined up)
        self.quality = quality        # strong | weak | partial | manual
        self.cover = cover
        self.match_frac = match_frac
        self.drift_ms = drift_ms
        self.manual = manual
        self.base = int(base)
        self.first = int(first)       # In (shot frame)
        self.last = int(last)         # Out (shot frame)
        self.slip = int(slip)

    # ---- mapping ----
    def movie_frame(self, f):
        return int(f) + self.base - self.slip

    def shot_frame(self, m):
        return int(m) - self.base + self.slip

    @property
    def length(self):
        return self.last - self.first + 1

    @property
    def movie_first(self):
        return self.movie_frame(self.first)

    @property
    def movie_last(self):
        return self.movie_frame(self.last)

    def label(self):
        return "Take " + self.id

    def status(self):
        if self.manual:
            return "Manual, lined up by sound" if self.t is not None else "Manual, starts at the shot start"
        return {"strong": "Strong match", "weak": "Weak match, check it",
                "partial": "Covers %d%% of the line" % int(round(self.cover * 100))}.get(self.quality, self.quality)

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d):
        t = cls(d.get("id", "?"))
        t.__dict__.update(d)
        return t


def auto_takes(results, sound_start, line_frames, movie_frames):
    """Takes from Matcher.find_takes results, numbered 1, 2, 3 in time order."""
    out = []
    for i, r in enumerate(sorted(results, key=lambda x: x["t"])):
        base = int(round(r["t"] * FPS)) - int(sound_start)
        first, last = clamp_range(sound_start, sound_start + line_frames - 1, base, 0, movie_frames)
        out.append(Take(str(i + 1), t=r["t"], quality=r["quality"], cover=r["cover"], match_frac=r["match_frac"],
                        drift_ms=r["drift_ms"], base=base, first=first, last=last))
    return out


def clamp_range(first, last, base, slip, movie_frames):
    """Keep In/Out inside the movie."""
    lo = 0 - base + slip
    hi = movie_frames - 1 - base + slip
    return max(int(first), lo), min(int(last), hi)


def manual_name(takes, movie_first):
    """4a, 4b ... between auto takes 4 and 5; 0a before take 1. No renumbering."""
    autos = sorted([t for t in takes if not t.manual and t.t is not None], key=lambda t: t.t)
    n = "0"
    for t in autos:
        if int(round(t.t * FPS)) <= movie_first + 12:
            n = t.id
    used = set(t.id for t in takes)
    for ch in string.ascii_lowercase:
        if n + ch not in used:
            return n + ch
    return n + "z"


def manual_take(takes, movie_in, movie_out, sound_start, match=None):
    """A take made from a movie In/Out. If `match` (Matcher.check result) is given, it lines up by sound."""
    name = manual_name(takes, movie_in)
    count = movie_out - movie_in + 1
    if match:
        base = int(round(match["t"] * FPS)) - int(sound_start)
        first = movie_in - base
        return Take(name, t=match["t"], quality="manual", manual=True, base=base, first=first, last=first + count - 1)
    first = int(sound_start)
    base = movie_in - first
    return Take(name, t=None, quality="manual", manual=True, base=base, first=first, last=first + count - 1)


def sort_key(t):
    num = "".join(ch for ch in t.id if ch.isdigit()) or "0"
    letters = "".join(ch for ch in t.id if ch.isalpha())
    return (int(num), letters)


def dumps(takes):
    return json.dumps([t.to_dict() for t in takes])


def loads(s):
    return [Take.from_dict(d) for d in json.loads(s)]
