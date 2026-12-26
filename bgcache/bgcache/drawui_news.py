"""Drawing in the player: the red count beside Draw, an inbox for the sequence (b35).

Marek, 2026-12-16 (replacing b33's count of frames on your own camera):

    The red number = how many people have new drawings on shots of your
    sequence (other people only; only this sequence is watched).
    Click it: a small list, per person, of the shots with new drawings, one
    tick box each (your own shot ticked already; "+" = not in your continuity
    yet). Show: the ticked shots go into your continuity if they aren't
    there, those people's newest drawings are shown there (layers on, red
    dots on their timeline ticks until you land on them), and the player
    jumps to the first new drawing in play order. Whatever you didn't tick
    is dismissed: seen, gone until that person saves on that shot again.
    Dismiss all: everything seen. Nothing on screen changes by itself: until
    you take an update, a person you already show stays on the save you had.

"Seen" is kept per person viewing (each person's own player prefs,
~/.bgcache_player.json "drawing_inbox": {"<shot>|<user>": {frame: digest}}),
so dismissing or showing never clears anything for anyone else. The first
time a shot is looked at, everything already on it counts as seen (no flood
of old notes). People you removed from a shot's list (x) and your own
drawings never count.

Also kept here: who has drawings on each shot (drawn_by), for the grey pencil
on the continuity cards.

Part of drawui.py (the Drawer and the drawing strip); see DEVELOPER.md."""
from bgcache.drawui_common import *  # noqa: F401,F403 (Qt, drawing, profile, colours)

# b35: each person's colour, the same in the strip (their dot) and on the
# timeline (their ticks). Yours is blue.
MY_COLOR = "#4aa3df"
PEOPLE_COLORS = ["#e5a13a", "#7fcf7a", "#e86fb0", "#a98bf0", "#e8d34a", "#4fd1c5", "#f08a5d", "#c7c7c7"]


def person_color(user, me=None):
    """A person's colour: yours blue, everyone else's from a fixed list, the
    same every time (by their name)."""
    if me is not None and user == me:
        return MY_COLOR
    n = sum(ord(c) * (i + 1) for i, c in enumerate(user or ""))
    return PEOPLE_COLORS[n % len(PEOPLE_COLORS)]


class NewsMixin(object):
    INBOX_SHOTS_EVERY = 3          # inbox checks: the whole sequence every ~30 s, your shot every ~10 s

    # ------------------------------------------------------------ which shots
    def inbox_shots(self):
        """The shots watched: your sequence (the continuity strip's shots) or,
        without continuity, your own shot. In sequence order."""
        shots = list(getattr(self.player, "shots", None) or [])
        live = self.player.live_shot
        if live and live not in shots:
            shots.append(live)
        return shots or [None]

    def _shot_root(self, shot):
        return self.root if not shot or shot == self.player.live_shot else self.root_for(shot)

    def _inbox_seen(self):
        return self.player.prefs.setdefault("drawing_inbox", {})

    def _inbox_looked(self):
        return self.player.prefs.setdefault("drawing_inbox_shots", [])

    @staticmethod
    def _seen_key(shot, user):
        return "%s|%s" % (shot or "-", user)

    def _shot_now(self, shot):
        """{user: {frame: digest}} of everyone else's drawings on a shot
        (files read again only when they change)."""
        root = self._shot_root(shot)
        if not root:
            return {}
        cache = self.__dict__.setdefault("_inbox_files", {})
        rows = self.player.prefs.get("drawing_rows", {}).get(
            "%s|%s" % (self.player.live_shot or self.root, self.key_for(shot)), {})
        removed = set(rows.get("removed", []))          # (read only: no entry made for every shot)
        out = {}
        for found in drawing.find_people(root, self.user):
            if found["user"] in removed:
                continue
            stamp = (found["path"], found["mtime"])
            key = self._seen_key(shot, found["user"])
            if cache.get(key, (None, None))[0] != stamp:
                cache[key] = (stamp, drawing.frame_digests(found["path"]))
            out[found["user"]] = cache[key][1]
        return out

    # ------------------------------------------------------------ the check
    def inbox_check(self, every_shot=None):
        """Look for new drawings by other people: your shot every time, the
        rest of the sequence every INBOX_SHOTS_EVERY checks."""
        self._inbox_runs = getattr(self, "_inbox_runs", 0) + 1
        if every_shot is None:
            every_shot = self._inbox_runs % self.INBOX_SHOTS_EVERY == 1
        shots = self.inbox_shots()
        if not every_shot:
            shots = [s for s in shots if not s or s == self.player.live_shot]
        seen_all, looked = self._inbox_seen(), self._inbox_looked()
        inbox = dict((u, dict(v)) for u, v in getattr(self, "news", {}).items())
        drawn_by = self.__dict__.setdefault("drawn_by", {})
        changed_prefs = False
        for shot in shots:
            try:
                now = self._shot_now(shot)
            except (IOError, OSError) as error:
                print("bgcache player: couldn't look for new drawings on %s: %s" % (shot, error))
                continue
            drawn_by[shot] = sorted(now)
            for user in list(inbox):
                inbox[user].pop(shot, None)
            first_look = (shot or "-") not in looked
            if first_look:
                looked.append(shot or "-")
                changed_prefs = True
            for user, digests in now.items():
                key = self._seen_key(shot, user)
                if first_look:
                    seen_all[key] = digests
                    changed_prefs = True
                    continue
                frames = drawing.new_drawings(seen_all.get(key) or {}, digests)
                if frames:
                    inbox.setdefault(user, {})[shot] = frames
        inbox = dict((u, v) for u, v in inbox.items() if v)
        if changed_prefs:
            self.player._save_prefs()
        if inbox != getattr(self, "news", {}):
            self.news = inbox
            self._tell_news()
        self._tell_pencils()

    def _tell_news(self):
        tell = getattr(self.player, "update_news", None)
        if tell:
            tell()

    def _tell_pencils(self):
        tell = getattr(self.player, "update_pencils", None)
        if tell:
            tell()

    # ------------------------------------------------------------ what it says
    def news_count(self):
        """b35: how many people have new drawings (not frames or shots)."""
        return len([u for u, shots in getattr(self, "news", {}).items() if shots])

    def news_text(self):
        """The red count's tooltip."""
        news = getattr(self, "news", {})
        if not news:
            return ""
        lines = []
        for user in sorted(news):
            lines.append("%s: %s" % (user, ", ".join(self._shot_label(s) for s in self._in_order(news[user]))))
        return "New drawings in your sequence\n%s\nClick to choose what to see" % "\n".join(lines)

    def _shot_label(self, shot):
        return shot or "your shot"

    def _in_order(self, shots):
        order = dict((s, i) for i, s in enumerate(self.inbox_shots()))
        return sorted(shots, key=lambda s: (order.get(s, 1e9), s or ""))

    def inbox_list(self):
        """What the red count's list shows: [{"user", "color", "shots":
        [{"shot", "live", "staged", "frames"}]}], people by name, shots in
        sequence order."""
        news = getattr(self, "news", {})
        live = self.player.live_shot
        staged = set()
        for side in ("before", "after"):
            staged.update((getattr(self.player, "staged", None) or {}).get(side) or [])
        out = []
        for user in sorted(news):
            shots = [{"shot": s, "live": (not s or s == live), "staged": (not s or s == live or s in staged),
                      "frames": news[user][s]} for s in self._in_order(news[user])]
            out.append({"user": user, "color": person_color(user, self.user), "shots": shots})
        return out

    def who_drew(self, shot):
        """Other people with drawings on a shot (the grey pencil's tooltip)."""
        return list(getattr(self, "drawn_by", {}).get(shot) or [])

    # ------------------------------------------------------------ taking it
    def mark_seen(self, shot, user):
        """Everything of `user` on `shot` counts as seen (for you only)."""
        try:
            now = self._shot_now(shot)
        except (IOError, OSError):
            now = {}
        self._inbox_seen()[self._seen_key(shot, user)] = now.get(user) or {}
        news = getattr(self, "news", {})
        if shot in news.get(user, {}):
            news[user].pop(shot, None)
            if not news[user]:
                news.pop(user, None)
            self._tell_news()
        self.player._save_prefs()

    def dismiss_all(self):
        """Dismiss all: every new drawing counts as seen; nothing shown."""
        for user, shots in list(getattr(self, "news", {}).items()):
            for shot in list(shots):
                self.mark_seen(shot, user)
        self.news = {}
        self._tell_news()

    def take_news(self, picks):
        """Show: picks = [(user, shot)] ticked in the list. Those shots go
        into your continuity if they aren't there, those people's newest
        drawings are shown there (layers on, red dots on their ticks), and the
        player goes to the first new drawing in play order. Everything else
        in the list is dismissed."""
        news = dict((u, dict(v)) for u, v in getattr(self, "news", {}).items())
        picks = [(u, s) for u, s in picks if s in news.get(u, {})]
        live = self.player.live_shot
        staged = set()
        for side in ("before", "after"):
            staged.update((getattr(self.player, "staged", None) or {}).get(side) or [])
        first = None
        order = dict((s, i) for i, s in enumerate(self.inbox_shots()))
        for user, shot in picks:
            if shot and shot != live and shot not in staged and hasattr(self.player, "stage"):
                self.player.stage(shot, True)          # into your continuity (gaps are fine)
                staged.add(shot)
            key = self.key_for(shot)
            if self._root_of(key) is None:
                continue
            self._ensure_linked(key)
            if self.person(user, key) is None:
                self.set_linked(user, True, key)
            row = self.person(user, key)
            if row is None:
                continue
            row.pop("old", None)
            if self._status(row) == "update":
                self.update_person(user, key, quiet=True)
                row = self.person(user, key)
            self.set_person_visible(user, True, key)
            frames = news[user][shot]
            row["new"] = sorted(set(row.get("new") or []) | set(frames))
            spot = (order.get(shot, 1e9), min(frames), shot)
            if first is None or spot < first:
                first = spot
        for user, shots in news.items():
            for shot in shots:
                self.mark_seen(shot, user)
        self.news = {}
        self._tell_news()
        if first is not None:
            self.pending_jump = (first[2], first[1])
            self.jump_when_ready()
        if picks and not self.on:
            self.set_on(True)                       # the Draw strip opens on what you took (b36 home check)
        if picks:
            names = sorted(set(u for u, _s in picks))
            self.player._flash_message("Showing new drawings by %s" % ", ".join(names), 4.0)
        self.changed()

    def jump_when_ready(self):
        """Go to the first new drawing once its shot is in the reel (a shot
        just added to continuity takes a moment to load)."""
        want = getattr(self, "pending_jump", None)
        if not want:
            return False
        shot, frame = want
        pl = self.player
        live = pl.live_shot
        for o, seg in (pl._offsets() if getattr(pl, "segments", None) else []):
            if seg["kind"] == "live" and (not shot or shot == live):
                pos = o + int(frame) - int(pl.start)
            elif seg["kind"] != "live" and seg.get("shot") == shot:
                pos = o + int(frame) - int(seg.get("first") or 0)
            else:
                continue
            pos = min(max(pos, o), o + int(seg["n"]) - 1)
            self.pending_jump = None
            pl._jump(pos)
            return True
        if not getattr(pl, "segments", None) and (not shot or shot == live):
            self.pending_jump = None
            if hasattr(pl, "_move_to_live"):
                pl._move_to_live(int(frame))
                pl.canvas.update()
            return True
        return False

    # ------------------------------------------------------------ red dots on ticks
    def new_frames(self, cam):
        """Frames on a shot with drawings you haven't landed on yet since you
        took them (red dots on their ticks): {frame: True}."""
        out = set()
        for row in self.people.get(cam, []):
            out.update(row.get("new") or [])
        return out

    def clear_seen_marks(self):
        """You've landed on a frame: its red dots go."""
        place = self.place()
        if not place or place.get("frame") is None:
            return
        frame = int(place["frame"])
        for row in self.people.get(place["key"], []):
            if frame in (row.get("new") or []):
                row["new"] = [f for f in row["new"] if f != frame]
