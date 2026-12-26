"""The picture size pull-down on the playback bar (b30): 1080p / 720p / 540p.

It shows only the size you're on ("1080p" with an HD badge); click it for the
list. The choice is remembered per person (~/.bgcache_player.json, read by
your Maya at Start). Changing it mid-session asks your Maya to render at the
new size; the old frames keep playing until the new ones arrive, and the
button shows the progress ("720p -> 1080p 34%").
"""
from bgcache.player_common import *  # noqa: F401,F403 (Qt, helpers)

TEXT = "#dddddd"
BUSY = "#f0a35c"
BADGE = "#9ec3e6"
BADGE_TEXT = "#1e1e1e"
ARROW = "#aaaaaa"


class PictureMixin(object):
    def _build_picture_size(self, row):
        self._size_switch = None              # {"from", "to", "seen"} while switching
        self._picture_rendered = None         # the size the background Maya says it renders at
        b = _tool("", tip="Picture size of the cache. 1080p is the sharpest when you zoom in, 540p the fastest. "
                          "Changing it re-renders the shot; the old frames keep playing meanwhile.")
        b.setObjectName("pictureSize")
        b.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        b.setToolButtonStyle(Qt.ToolButtonIconOnly)
        menu = QtWidgets.QMenu(self)
        menu.aboutToShow.connect(self._fill_picture_menu)
        b.setMenu(menu)
        self.b_picture, self.picture_menu = b, menu
        row.addWidget(b)
        self._show_picture_size()

    def picture_now(self):
        """The size frames are being made at now ("1080p")."""
        if self._picture_rendered:
            return common.picture_name(*self._picture_rendered)
        return common.picture_name(self.cfg.get("width") or 960, self.cfg.get("height") or 540)

    def _fill_picture_menu(self):
        menu = self.picture_menu
        menu.clear()
        _menu_section(menu, "Picture size")
        current = self._size_switch["to"] if self._size_switch else self.picture_now()
        for name, w, h, hint in common.PICTURE_SIZES:
            text = "%s    %d × %d%s" % (name, w, h, ("    " + hint) if hint else "")
            act = menu.addAction(text)
            act.setCheckable(True)
            act.setChecked(name == current)
            act.triggered.connect(lambda _=False, n=name: self.set_picture_size(n))
        menu.addSeparator()
        note = menu.addAction("Changing it re-renders the shot; the old frames play meanwhile")
        note.setEnabled(False)

    def set_picture_size(self, name):
        """Pick a size: remembered for next time, and sent to your Maya."""
        self.prefs["picture_size"] = name
        self._save_prefs()
        target = self._size_switch["to"] if self._size_switch else self.picture_now()
        if name == target:
            return
        self._size_switch = {"from": self.picture_now(), "to": name, "seen": False}
        self.send_cmd("picture_size", size=name)
        self._flash_message("Picture size %s: re-rendering the shot (the old frames play meanwhile)" % name)
        self._show_picture_size()

    def _track_picture(self, st):
        """From each status: the size frames are made at, and the switch's progress."""
        size = st.get("picture")
        if size and size[0] and size[1]:
            self._picture_rendered = (int(size[0]), int(size[1]))
        switch = self._size_switch
        if switch:
            if self.picture_now() == switch["to"]:
                switch["seen"] = True
            if switch["seen"] and not self._switch_left():
                self._size_switch = None
                self._flash_message("Picture size: %s" % self.picture_now())
        self._show_picture_size()

    def _switch_left(self):
        """Frames of the camera you're viewing still to make at the new size."""
        if not self.view:
            return 0
        return len(self.dirty.get(self.view) or ())

    def _switch_percent(self):
        switch = self._size_switch
        if not switch or not switch["seen"]:
            return 0
        total = max(1, self.end - self.start + 1)
        return int(round(100.0 * (total - min(total, self._switch_left())) / total))

    def _show_picture_size(self):
        b = getattr(self, "b_picture", None)
        if b is None:
            return
        if self._size_switch:
            text = "%s → %s  %d%%" % (self._size_switch["from"], self._size_switch["to"], self._switch_percent())
            key = ("busy", text)
        else:
            text = self.picture_now()
            key = ("now", text)
        if getattr(self, "_picture_key", None) == key:
            return
        self._picture_key = key
        try:
            icon, size = self._picture_icon(text, hd=(key[0] == "now" and text == "1080p"),
                                            colour=BUSY if key[0] == "busy" else TEXT)
        except TypeError:          # no real fonts (the stand-in Qt of the tests): plain words instead
            b.setText(text + " \u25be")
            return
        b.setIcon(icon)
        b.setIconSize(size)

    def _picture_icon(self, text, hd, colour):
        """The button's face as one picture: the size, an HD badge, the arrow.
        Drawn at the screen's pixel ratio so it stays sharp."""
        font = self.b_picture.font()
        small = QtGui.QFont(font)
        small.setPointSizeF(max(6.0, font.pointSizeF() * 0.72))
        small.setBold(True)
        fm, sm = QtGui.QFontMetrics(font), QtGui.QFontMetrics(small)
        adv = lambda m, t: m.horizontalAdvance(t) if hasattr(m, "horizontalAdvance") else m.width(t)
        gap = max(4, fm.height() // 4)
        badge_w = adv(sm, "HD") + 6 if hd else 0
        arrow = "▾"
        w = adv(fm, text) + (gap + badge_w if hd else 0) + gap + adv(fm, arrow)
        h = fm.height()
        ratio = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
        pm = QtGui.QPixmap(int(round(w * ratio)), int(round(h * ratio)))
        pm.setDevicePixelRatio(ratio)
        pm.fill(Qt.transparent)
        p = QtGui.QPainter(pm)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setFont(font)
        p.setPen(QtGui.QColor(colour))
        x = 0
        p.drawText(QtCore.QRectF(x, 0, adv(fm, text), h), Qt.AlignVCenter | Qt.AlignLeft, text)
        x += adv(fm, text) + gap
        if hd:
            bh = sm.height()
            rect = QtCore.QRectF(x, (h - bh) / 2.0, badge_w, bh)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(BADGE))
            p.drawRoundedRect(rect, 2, 2)
            p.setFont(small)
            p.setPen(QtGui.QColor(BADGE_TEXT))
            p.drawText(rect, Qt.AlignCenter, "HD")
            p.setFont(font)
            x += badge_w + gap
        p.setPen(QtGui.QColor(ARROW))
        p.drawText(QtCore.QRectF(x, 0, adv(fm, arrow), h), Qt.AlignVCenter | Qt.AlignLeft, arrow)
        p.end()
        return QtGui.QIcon(pm), QtCore.QSize(int(w), int(h))
