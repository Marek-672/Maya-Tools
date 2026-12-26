"""The bar that says another bgcache was installed while this one runs (b30).

Each Maya keeps the bgcache it loaded until it's closed, so after an update
with several Mayas open, the others still run the old code (found at a
studio: a Maya on b18 with a b25 player, and Hide selected did nothing).

- Your Maya (b30 and later) looks at the installed version about once a
  minute and writes it to the session's installed.json when it's newer. The
  bar then offers Restart bgcache: your Maya loads the new code and starts
  again on the same shot (drawings are asked about first, as with Stop).
- The backstop, for a Maya older than b30 (it can't tell): config.json says
  which bgcache your Maya runs; when it isn't this player's, the bar says so
  and that closing and reopening that Maya brings it up to date.
"""
from bgcache.player_common import *  # noqa: F401,F403 (Qt, helpers)


class UpdateNoteMixin(object):
    def _build_update_note(self):
        bar = QtWidgets.QFrame()
        bar.setObjectName("reloadQuestion")          # the same look as the reload question
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        words = QtWidgets.QVBoxLayout()
        words.setSpacing(2)
        self.note_title, self.note_text = QtWidgets.QLabel(""), QtWidgets.QLabel("")
        self.note_title.setObjectName("reloadTitle")
        self.note_text.setObjectName("reloadText")
        self.note_text.setWordWrap(True)
        words.addWidget(self.note_title)
        words.addWidget(self.note_text)
        row.addLayout(words, 1)
        self.note_restart = _tool("Restart bgcache", tip="Load the new bgcache in your Maya and start again on this "
                                                         "shot (asks about unsaved drawings first)")
        self.note_restart.setObjectName("reloadYes")
        later = _tool("Not now", tip="Keep using this one. The bgcache menu's About line says which you have.")
        self.note_restart.clicked.connect(self.restart_for_update)
        later.clicked.connect(self._dismiss_update_note)
        row.addWidget(self.note_restart)
        row.addWidget(later)
        bar.setVisible(False)
        self.update_note = bar
        self._note_dismissed = None
        self._note_mtime = None
        self._check_maya_version()
        return bar

    def _check_maya_version(self):
        """Backstop: is your Maya running the same bgcache as this player?"""
        mine = (self.cfg or {}).get("maya_version")
        if mine == __version__:
            return
        self._show_update_note(
            "Your Maya is running an older bgcache (%s)" % (mine or "before 0.9.0b30"),
            "This player is %s. Some buttons may do nothing until that Maya has the new one: close and reopen "
            "it (the shelf button then starts %s)." % (__version__, __version__), restart=False, key=("old", mine))

    def _check_installed(self):
        """From _poll: your Maya noticed a newer bgcache on disk."""
        path = self.p.get("installed")
        try:
            mtime = os.path.getmtime(path) if path else None
        except OSError:
            return
        if mtime is None or mtime == self._note_mtime:
            return
        self._note_mtime = mtime
        note = common.read_json(path) or {}
        version = note.get("version")
        if not version or version == note.get("running"):
            return
        self._show_update_note(
            "bgcache %s was installed" % version,
            "Your Maya is still running %s. Restart bgcache to use %s: drawings are kept, and the cache "
            "starts again on this shot." % (note.get("running") or __version__, version),
            restart=True, key=("installed", version))

    def _show_update_note(self, title, text, restart, key):
        if self._note_dismissed == key:
            return
        self._note_key = key
        self.note_title.setText(title)
        self.note_text.setText(text)
        self.note_restart.setVisible(restart)
        self.update_note.setVisible(True)

    def _dismiss_update_note(self):
        self._note_dismissed = getattr(self, "_note_key", None)
        self.update_note.setVisible(False)
        self._flash_message("Not now: the bgcache menu's About line says which version you have", 4.0)

    def restart_for_update(self):
        self.update_note.setVisible(False)
        self._maya_cmd("reload_code", "Restarting with the new bgcache: the player reopens in a moment")
