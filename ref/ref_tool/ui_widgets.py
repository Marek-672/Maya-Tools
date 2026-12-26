"""Widgets for the MKReference window. All of them shrink instead of forcing the window wider."""
from .qt import QtCore, QtGui, QtWidgets, Qt, has_mod, pos_x, pos_y, repolish

# palette (matches the approved mockup)
BG = "#262626"
PANEL = "#303030"
RAISED = "#353535"
FIELD = "#1d1d1d"
BTN = "#3c3c3c"
TEXT = "#e2e2e2"
TEXT2 = "#a6a6a6"
ORANGE = "#f39a3c"
ORANGE_TXT = "#f3b27a"
BLUE = "#4f86b0"
BLUE_TXT = "#8fc0e6"
GREEN = "#86cf94"
REF_ON = "#e6d6c0"
REF_OFF = "#8a7f72"
SHOT_ON = "#8fc0e6"
SHOT_OFF = "#4f7391"
PLUM = "#b07cc0"        # takes found by listening
TEAL = "#4fb3a9"        # takes made by hand
TEAL_TXT = "#7fcfc6"
CAM_COL = "#e8c547"     # camera planes (gold)
FREE_COL = "#8a93e8"    # free planes (periwinkle)
SIZE_COL = "#a9b4bd"    # image size box (always lit, one colour)
HEAD = "#f4efe6"        # warm playhead

KEY_COLORS = {"none": (FIELD, TEXT), "keyed": ("#6e3e43", "#f2d4d6"), "onkey": ("#c75a62", "#ffffff"),
              "changed": (ORANGE, "#1d1d1d")}


def qc(h):
    return QtGui.QColor(h)


class ElideLabel(QtWidgets.QLabel):
    """A label that never sets the window's minimum width; long text ends in '…'."""

    def __init__(self, text="", parent=None, mode=None):
        super(ElideLabel, self).__init__(text, parent)
        self._full = text
        self._mode = mode if mode is not None else Qt.ElideRight
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.setMinimumWidth(10)

    def setText(self, t):
        self._full = t or ""
        self.setToolTip(self._full if len(self._full) > 30 else "")
        super(ElideLabel, self).setText(self._full)
        self.update()

    def text(self):
        return self._full

    def minimumSizeHint(self):
        s = super(ElideLabel, self).minimumSizeHint()
        return QtCore.QSize(10, s.height())

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setPen(self.palette().color(QtGui.QPalette.WindowText))
        r = self.contentsRect()
        t = self.fontMetrics().elidedText(self._full, self._mode, r.width())
        p.drawText(r, int(self.alignment()) if not hasattr(self.alignment(), "value") else self.alignment(), t)


class Segmented(QtWidgets.QFrame):
    changed = QtCore.Signal(str)

    def __init__(self, items, parent=None):
        super(Segmented, self).__init__(parent)
        self.setObjectName("seg")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self._btns = {}
        self._grp = QtWidgets.QButtonGroup(self)
        self._grp.setExclusive(True)
        for key, label in items:
            b = QtWidgets.QToolButton()
            b.setText(label)
            b.setCheckable(True)
            b.setObjectName("segbtn")
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            b.setMinimumWidth(30)
            b.setProperty("segkey", key)
            b.clicked.connect(self._on_btn)
            self._grp.addButton(b)
            lay.addWidget(b)
            self._btns[key] = b
        self._val = items[0][0] if items else None
        if items:
            self._btns[self._val].setChecked(True)

    def _on_btn(self, *a):
        b = self.sender()
        if b is not None:
            self._pick(b.property("segkey"))

    def _pick(self, k):
        if k != self._val:
            self._val = k
            self.changed.emit(k)

    def value(self):
        return self._val

    def set_value(self, k, emit=False):
        if k in self._btns:
            self._val = k
            self._btns[k].setChecked(True)
            if emit:
                self.changed.emit(k)

    def set_label(self, k, text):
        if k in self._btns:
            self._btns[k].setText(text)

    def set_shown(self, k, on):
        if k in self._btns:
            self._btns[k].setVisible(on)

    def set_enabled(self, k, on, tip=""):
        b = self._btns.get(k)
        if b:
            b.setEnabled(on)
            b.setToolTip(tip)


class Thumb(QtWidgets.QAbstractButton):
    def __init__(self, parent=None):
        super(Thumb, self).__init__(parent)
        self.setFixedSize(76, 43)
        self.pix = None
        self.badge = ""
        self.selected = False
        self.cover = 1.0
        self.cover_color = PLUM
        self.badge_color = PLUM
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = self.rect()
        path = QtGui.QPainterPath()
        path.addRoundedRect(QtCore.QRectF(r), 3, 3)
        p.setClipPath(path)
        p.fillRect(r, qc(FIELD))
        if self.pix and not self.pix.isNull():
            s = self.pix.scaled(r.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap((r.width() - s.width()) // 2, (r.height() - s.height()) // 2, s)
        if self.badge:
            f = p.font()
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            w = max(16, p.fontMetrics().horizontalAdvance(self.badge) + 8)
            br = QtCore.QRectF(3, 3, w, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(qc(ORANGE) if self.selected else qc(self.badge_color))
            p.drawRoundedRect(br, 2, 2)
            p.setPen(qc("#1d1d1d"))
            p.drawText(br, Qt.AlignCenter, self.badge)
        p.setPen(Qt.NoPen)
        p.setBrush(qc(ORANGE) if self.selected else qc(self.cover_color))
        p.drawRect(QtCore.QRectF(0, r.height() - 3, r.width() * self.cover, 3))


class TakeCard(QtWidgets.QFrame):
    """One take: eye on the left (hide / show, like the plane rows), trash on the right
    under Add (delete, like the plane rows)."""
    picked = QtCore.Signal(str)
    add = QtCore.Signal(str)
    hide_take = QtCore.Signal(str)      # never "hide": that would cover QWidget.hide() in PySide2
    delete = QtCore.Signal(str)

    def __init__(self, take, parent=None):
        super(TakeCard, self).__init__(parent)
        self.tid = take.id
        self.setObjectName("card")
        self.stripe = QtWidgets.QFrame(self)
        self.stripe.setObjectName("stripe")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(9, 6, 6, 6)
        lay.setSpacing(6)
        self.hideb = QtWidgets.QToolButton()
        self.hideb.setObjectName("eye")
        self.hideb.setFixedSize(24, 26)
        self.hideb.clicked.connect(self._on_hide)
        lay.addWidget(self.hideb)
        self.thumb = Thumb()
        self.thumb.badge = take.id
        self.thumb.clicked.connect(self._on_pick)
        lay.addWidget(self.thumb)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(3)
        self.time = ElideLabel("")
        self.time.setObjectName("mono")
        self.status = ElideLabel("")          # kept for compatibility, not shown
        self.status.setVisible(False)
        col.addWidget(self.time)
        chips = QtWidgets.QHBoxLayout()
        chips.setSpacing(4)
        self.kind_chip = QtWidgets.QLabel("")
        self.kind_chip.setObjectName("chip")
        self.size_chip = QtWidgets.QLabel("")
        self.size_chip.setObjectName("chip")
        self.size_chip.setStyleSheet("background: %s; color: #1d1d1d;" % SIZE_COL)
        chips.addWidget(self.kind_chip)
        chips.addWidget(self.size_chip)
        chips.addStretch(1)
        col.addLayout(chips)
        self.set_chips(None)
        lay.addSpacing(4)
        lay.addLayout(col, 1)
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(2)
        self.addb = QtWidgets.QPushButton("Add")
        self.addb.setObjectName("primary")
        self.addb.setFixedHeight(26)
        self.addb.setMinimumWidth(48)
        self.addb.clicked.connect(self._on_add)
        right.addWidget(self.addb)
        self.delb = QtWidgets.QToolButton()
        self.delb.setObjectName("eye")
        self.delb.setFixedSize(24, 20)
        self.delb.setIcon(trash_icon())
        self.delb.clicked.connect(self._on_del)
        right.addWidget(self.delb, 0, Qt.AlignRight)
        lay.addLayout(right)
        self.hidden = False
        self._dimmed = False
        self.set_hidden_mode(False)
        self.set_take(take)

    # Bound methods, not lambdas: PySide2 (Maya 2024) can crash when it garbage-collects a
    # widget whose signals hold a lambda that refers back to the widget.
    def _on_hide(self, *a):
        self.hide_take.emit(self.tid)

    def _on_pick(self, *a):
        self.picked.emit(self.tid)

    def _on_add(self, *a):
        self.add.emit(self.tid)

    def _on_del(self, *a):
        self.delete.emit(self.tid)

    def set_hidden_mode(self, hidden, can_hide=True):
        """hidden=True: the card stays in place, dimmed, eye closed; the eye shows it again."""
        self.hidden = hidden
        self.hideb.setIcon(eye_icon(not hidden))
        self.hideb.setEnabled(hidden or can_hide)
        self.hideb.setToolTip("Show this take again" if hidden else (
            "Hide this take (it stays here, dimmed)" if can_hide else "This take is in the scene, so it can't be hidden"))
        self.delb.setEnabled(can_hide)
        self.delb.setIcon(trash_icon() if can_hide else trash_icon("#4f4f4f"))
        self.delb.setToolTip("Delete this take (Deleted takes below brings it back, or Ctrl+Z)" if can_hide else
                             "This take is in the scene: remove its plane first")
        self.addb.setVisible(not hidden and self.addb.isEnabled())
        if hidden != self._dimmed:
            self._dimmed = hidden
            for w in (self.thumb, self.time, self.kind_chip, self.size_chip):
                if hidden:
                    eff = QtWidgets.QGraphicsOpacityEffect(w)
                    eff.setOpacity(0.4)
                    w.setGraphicsEffect(eff)
                else:
                    w.setGraphicsEffect(None)

    def set_take(self, t, selected=False, added=None):
        secs = (t.t if t.t is not None else (t.movie_first / 24.0))
        mm = int(secs // 60)
        self.time.setText("%d:%05.2f  %dfr" % (mm, secs - mm * 60, t.length))
        self.stripe.setStyleSheet("background: %s; border: none;" % (TEAL if t.manual else PLUM))
        self.thumb.cover = t.cover if not t.manual else 1.0
        self.thumb.cover_color = TEAL if t.manual else PLUM
        self.thumb.badge_color = TEAL if t.manual else PLUM
        self.thumb.selected = selected
        self.thumb.update()
        self.setProperty("sel", bool(selected))
        repolish(self)
        self.addb.setText("Add")
        self.addb.setEnabled(not added)
        self.addb.setObjectName("primary")
        self.addb.setVisible(not added and not self.hidden)    # added: the boxes on line 2 say so
        self.addb.setToolTip("Add this take as a plane (set it up in its row on the right)")
        repolish(self.addb)

    def set_chips(self, setup):
        """setup = (kind, size label) of this take's plane, or None when it isn't added."""
        on = setup is not None
        self.kind_chip.setVisible(on)
        self.size_chip.setVisible(on)
        if on:
            kind, size = setup
            self.kind_chip.setText("Constrained" if kind == "cam" else "Free")
            self.kind_chip.setStyleSheet("background: %s; color: #1d1d1d;" % (CAM_COL if kind == "cam" else FREE_COL))
            self.size_chip.setText(size)

    def resizeEvent(self, e):
        super(TakeCard, self).resizeEvent(e)
        self.stripe.setGeometry(1, 1, 4, self.height() - 2)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.picked.emit(self.tid)
        super(TakeCard, self).mousePressEvent(e)


class DeletedRow(QtWidgets.QFrame):
    """A deleted take in the Deleted takes area: badge, time, what it was, Restore."""
    restore = QtCore.Signal(str)

    def __init__(self, t, parent=None):
        super(DeletedRow, self).__init__(parent)
        self.tid = t.id
        self.setObjectName("delrow")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 4, 3)
        lay.setSpacing(8)
        b = QtWidgets.QLabel(t.id)
        b.setObjectName("delbadge")
        b.setStyleSheet("background: %s;" % (TEAL if t.manual else PLUM))
        lay.addWidget(b)
        secs = (t.t if t.t is not None else (t.movie_first / 24.0))
        mm = int(secs // 60)
        tm = QtWidgets.QLabel("%d:%05.2f" % (mm, secs - mm * 60))
        tm.setObjectName("monosmall")
        lay.addWidget(tm)
        st = ElideLabel("made by hand" if t.manual else t.status().lower())
        st.setObjectName("small")
        lay.addWidget(st, 1)
        r = QtWidgets.QPushButton("Restore")
        r.setObjectName("primary")
        r.setFixedHeight(22)
        r.setToolTip("Put %s back in the list" % t.label())
        r.clicked.connect(self._on_restore)
        lay.addWidget(r)

    def _on_restore(self, *a):
        self.restore.emit(self.tid)


class DeletedArea(QtWidgets.QFrame):
    """Red, rolled up by default: '▸ Deleted takes (N)'. Click drops it down: rows with
    Restore, and Empty… which asks inside the box before deleting for good."""
    restore = QtCore.Signal(str)
    empty = QtCore.Signal()

    def __init__(self, parent=None):
        super(DeletedArea, self).__init__(parent)
        self.setObjectName("deleted")
        self.open = False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 6)
        lay.setSpacing(4)
        hdr = QtWidgets.QHBoxLayout()
        hdr.setSpacing(6)
        self.fold = QtWidgets.QPushButton()
        self.fold.setObjectName("delfold")
        self.fold.setIcon(trash_icon("#f08a86"))
        self.fold.setCursor(Qt.PointingHandCursor)
        self.fold.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.fold.clicked.connect(self.toggle)
        hdr.addWidget(self.fold, 1)
        self.emptyb = QtWidgets.QPushButton("Empty\u2026")
        self.emptyb.setObjectName("delempty")
        self.emptyb.setToolTip("Delete these takes for good (asks first)")
        self.emptyb.clicked.connect(self._ask)
        hdr.addWidget(self.emptyb)
        lay.addLayout(hdr)
        self.ask = QtWidgets.QFrame()
        self.ask.setObjectName("delask")
        al = QtWidgets.QVBoxLayout(self.ask)
        al.setContentsMargins(8, 6, 8, 6)
        al.setSpacing(5)
        self.ask_lbl = QtWidgets.QLabel("")
        self.ask_lbl.setWordWrap(True)
        self.ask_lbl.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        al.addWidget(self.ask_lbl)
        ab = QtWidgets.QHBoxLayout()
        ab.addStretch(1)
        keep = QtWidgets.QPushButton("Keep them")
        keep.clicked.connect(self.ask.hide)
        ab.addWidget(keep)
        go = QtWidgets.QPushButton("Delete for good")
        go.setObjectName("red")
        go.clicked.connect(self._really_empty)
        ab.addWidget(go)
        al.addLayout(ab)
        self.ask.setVisible(False)
        lay.addWidget(self.ask)
        self.rows_w = QtWidgets.QWidget()
        self.rows = QtWidgets.QVBoxLayout(self.rows_w)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(3)
        lay.addWidget(self.rows_w)
        self._takes = []
        self.set_takes([])

    def set_takes(self, takes):
        self._takes = list(takes)
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()        # never setParent(None) first: Qt deletes it once, safely
        for t in self._takes:
            r = DeletedRow(t)
            r.restore.connect(self.restore.emit)
            self.rows.addWidget(r)
        self.setVisible(bool(self._takes))
        if not self._takes:
            self.ask.setVisible(False)
        self._show()

    def toggle(self):
        self.open = not self.open
        if not self.open:
            self.ask.setVisible(False)
        self._show()

    def _show(self):
        n = len(self._takes)
        self.fold.setText(("\u25be " if self.open else "\u25b8 ") + "Deleted takes (%d)" % n +
                          ("" if self.open else "   click to see and restore"))
        self.rows_w.setVisible(self.open)
        self.emptyb.setVisible(self.open)

    def _ask(self):
        n = len(self._takes)
        found = [t.id for t in self._takes if not t.manual]
        hand = [t.id for t in self._takes if t.manual]
        txt = "<b>Delete these %d take%s for good?</b><br>Restore won't bring them back (Ctrl+Z right away still does)." % (
            n, "" if n == 1 else "s")
        names = lambda ids: ", ".join("Take " + i for i in ids)
        if found and hand:
            txt += " Listen again still finds %s, but not the hand-made %s." % (names(found), names(hand))
        elif found:
            txt += " Listen again still finds %s." % ("it" if n == 1 else "them")
        else:
            txt += " Hand-made takes don't come back with Listen again."
        self.ask_lbl.setText(txt)
        self.ask.setVisible(True)

    def _really_empty(self):
        self.ask.setVisible(False)
        self.empty.emit()


class ClipButton(QtWidgets.QPushButton):
    """The clip dropdown's face: clip name, its takes and planes, ▾."""

    def __init__(self, parent=None):
        super(ClipButton, self).__init__(parent)
        self.setObjectName("clipbtn")
        self.setMinimumHeight(30)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(8)
        self.name = ElideLabel("No clip yet: Open\u2026")
        self.name.setObjectName("mono")
        self.name.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.name, 1)
        self.info = QtWidgets.QLabel("")
        self.info.setObjectName("small")
        self.info.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.info)
        arrow = QtWidgets.QLabel("\u25be")
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(arrow)

    def set_clip(self, name, info):
        self.name.setText(name)
        self.info.setText(info)

    def sizeHint(self):
        return QtCore.QSize(120, 30)

    def minimumSizeHint(self):
        return QtCore.QSize(80, 30)


class ClipRow(QtWidgets.QWidget):
    """One clip in the dropdown: ✓ when current, name, takes and planes, × takes it off the list."""
    picked = QtCore.Signal(str)
    forget = QtCore.Signal(str)

    def __init__(self, path, name, info, current, can_forget, parent=None):
        super(ClipRow, self).__init__(parent)
        self.path = path
        self.setObjectName("cliprow")
        self.setProperty("cur", bool(current))
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumWidth(320)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 6, 5)
        lay.setSpacing(8)
        tick = QtWidgets.QLabel("\u2713" if current else "")
        tick.setFixedWidth(14)
        tick.setStyleSheet("color: %s; font-weight: 700;" % ORANGE)
        lay.addWidget(tick)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(1)
        n = QtWidgets.QLabel(name)
        n.setObjectName("mono")
        col.addWidget(n)
        i = QtWidgets.QLabel(info)
        i.setObjectName("small")
        col.addWidget(i)
        lay.addLayout(col, 1)
        x = QtWidgets.QToolButton()
        x.setObjectName("eye")
        x.setFixedSize(26, 26)
        x.setIcon(trash_icon("#c9c9c9"))
        x.setIconSize(QtCore.QSize(16, 16))
        x.setToolTip("Take this clip off the list. MKReference remembers its takes: open it again to get them back. "
                     "Planes in Maya stay.")
        x.clicked.connect(self._on_forget)
        lay.addWidget(x)
        self.setCursor(Qt.PointingHandCursor)

    def _on_forget(self, *a):
        self.forget.emit(self.path)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.picked.emit(self.path)


class PlayerView(QtWidgets.QWidget):
    """The picture, kept to its own shape, with the frame number on top."""

    def __init__(self, parent=None):
        super(PlayerView, self).__init__(parent)
        self.setMinimumHeight(110)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.pix = None
        self.big = ""
        self.small = ""
        self.title = ""
        self.note = ""
        self._path = None
        self._cache = {}

    context = QtCore.Signal(QtCore.QPoint)

    def contextMenuEvent(self, e):
        self.context.emit(e.globalPos())

    def set_image(self, path):
        if path == self._path:
            return
        self._path = path
        pm = self._cache.get(path) if path else None
        if path and pm is None:
            pm = QtGui.QPixmap(path)
            if len(self._cache) > 400:
                self._cache.clear()
            self._cache[path] = pm
        self.pix = pm
        self.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = self.rect()
        path = QtGui.QPainterPath()
        path.addRoundedRect(QtCore.QRectF(r), 4, 4)
        p.setClipPath(path)
        p.fillRect(r, qc("#181818"))
        if self.pix is not None and not self.pix.isNull():
            s = self.pix.size().scaled(r.size(), Qt.KeepAspectRatio)
            tr = QtCore.QRect((r.width() - s.width()) // 2, (r.height() - s.height()) // 2, s.width(), s.height())
            p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
            p.drawPixmap(tr, self.pix)
        elif self.note:
            p.setPen(qc(TEXT2))
            p.drawText(r, Qt.AlignCenter | Qt.TextWordWrap, self.note)
        f = p.font()
        if self.title:
            f.setPixelSize(12)
            p.setFont(f)
            w = p.fontMetrics().horizontalAdvance(self.title) + 16
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(20, 20, 20, 190))
            p.drawRoundedRect(QtCore.QRectF(10, 10, w, 22), 3, 3)
            p.setPen(qc(TEXT))
            p.drawText(QtCore.QRectF(10, 10, w, 22), Qt.AlignCenter, self.title)
        if self.big:
            mono = QtGui.QFont("Consolas" if QtCore.QSysInfo.productType() == "windows" else "Monospace")
            mono.setStyleHint(QtGui.QFont.Monospace)
            mono.setPixelSize(20)
            p.setFont(mono)
            w1 = p.fontMetrics().horizontalAdvance(self.big)
            mono2 = QtGui.QFont(mono)
            mono2.setPixelSize(11)
            w2 = QtGui.QFontMetrics(mono2).horizontalAdvance(self.small)
            w = max(w1, w2) + 16
            box = QtCore.QRectF(r.width() - w - 10, 10, w, 44)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(20, 20, 20, 190))
            p.drawRoundedRect(box, 3, 3)
            p.setPen(qc(TEXT))
            p.drawText(QtCore.QRectF(box.x(), box.y() + 2, box.width() - 8, 24), Qt.AlignRight | Qt.AlignVCenter, self.big)
            p.setFont(mono2)
            p.setPen(qc("#b4b4b4"))
            p.drawText(QtCore.QRectF(box.x(), box.y() + 26, box.width() - 8, 14), Qt.AlignRight | Qt.AlignVCenter, self.small)


class Navigator(QtWidgets.QWidget):
    """The whole movie, as a map: take boxes with their numbers, the part the editor shows
    (a light box), the playhead. Click a take = line it up in the editor. Drag = browse:
    the movie frame under the mouse slides under the playhead (the shot stays put)."""
    scrub = QtCore.Signal(int)                 # movie frame to bring under the playhead
    take_clicked = QtCore.Signal(str)
    hidden_clicked = QtCore.Signal(str, QtCore.QPoint)
    context = QtCore.Signal(int, QtCore.QPoint)

    def contextMenuEvent(self, e):
        self.context.emit(self._m(e.pos().x()), e.globalPos())

    def __init__(self, parent=None):
        super(Navigator, self).__init__(parent)
        self.setFixedHeight(24)
        self.setMinimumWidth(50)
        self.total = 1
        self.regions = []      # (m0, m1, color, tid, hidden, selected)
        self.pending = None
        self.view = None       # (m0, m1)
        self.head = 0
        self._press = None
        self._moved = False
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click a take to line it up below. Drag to browse the movie.")

    def _m(self, x):
        return int(max(0, min(self.total - 1, round(x / float(max(1, self.width())) * (self.total - 1)))))

    def _x(self, m):
        return m / float(max(1, self.total - 1)) * self.width()

    def _take_at(self, x):
        regs = sorted(self.regions, key=lambda r: r[0])
        for i, reg in enumerate(regs):
            m0, m1, tid = reg[0], reg[1], reg[3]
            x0, x1 = self._x(m0), self._x(m1)
            if i + 1 < len(regs):
                x1 = min(x1, self._x(regs[i + 1][0]) - 2)
            if x0 - 1 <= x <= max(x1, x0 + 4) + 1:
                return tid
        return None

    def _is_hidden(self, tid):
        return any(r[3] == tid and r[4] for r in self.regions)

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(qc(FIELD))
        p.drawRoundedRect(r.adjusted(0, 1, 0, -1), 3, 3)
        regs = sorted(self.regions, key=lambda x: x[0])
        f = QtGui.QFont(self.font())
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        for i, (m0, m1, col, tid, hidden, sel) in enumerate(regs):
            x0, x1 = self._x(m0), self._x(m1)
            if i + 1 < len(regs):
                x1 = min(x1, self._x(regs[i + 1][0]) - 2)
            rr = QtCore.QRectF(x0, 4, max(4.0, x1 - x0), r.height() - 8)
            if hidden:
                c = qc(col)
                c.setAlpha(38)
                p.setBrush(c)
                pen = QtGui.QPen(qc(col), 1.2)
                pen.setStyle(Qt.DashLine)
                p.setPen(pen)
                p.drawRoundedRect(rr.adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)
                p.setPen(Qt.NoPen)
            else:
                p.setBrush(qc(col))
                p.drawRoundedRect(rr, 2, 2)
                if sel:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QtGui.QPen(qc(ORANGE), 2))
                    p.drawRoundedRect(rr.adjusted(-1, -2, 1, 2), 3, 3)
                    p.setPen(Qt.NoPen)
            tw = fm.horizontalAdvance(tid) if hasattr(fm, "horizontalAdvance") else fm.width(tid)
            if rr.width() >= tw + 4:
                p.setPen(qc(col) if hidden else qc("#1d1d1d"))
                p.drawText(rr, Qt.AlignCenter, tid)
                p.setPen(Qt.NoPen)
        if self.view:
            x0, x1 = self._x(self.view[0]), self._x(self.view[1])
            p.setPen(QtGui.QPen(QtGui.QColor(244, 239, 230, 210), 1.5))
            p.setBrush(QtGui.QColor(244, 239, 230, 22))
            p.drawRoundedRect(QtCore.QRectF(x0, 1.5, max(6.0, x1 - x0), r.height() - 3), 3, 3)
        x = self._x(self.head)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(10, 10, 10, 220))
        p.drawRect(QtCore.QRectF(x - 2, 0, 4, r.height()))
        p.setBrush(qc(HEAD))
        p.drawRect(QtCore.QRectF(x - 1, 0, 2, r.height()))

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        x = pos_x(e)
        self._press = (x, self._m(x), self._take_at(x))
        self._moved = False

    def mouseMoveEvent(self, e):
        if self._press is None:
            return
        x0 = self._press[0]
        x = pos_x(e)
        if not self._moved and abs(x - x0) < 3:
            return
        self._moved = True
        self.scrub.emit(self._m(x))

    def mouseReleaseEvent(self, e):
        if self._press is not None and not self._moved:
            x0, m0, tid = self._press
            if tid is not None and self._is_hidden(tid):
                try:
                    gp = e.globalPosition().toPoint()
                except AttributeError:
                    gp = e.globalPos()
                self.hidden_clicked.emit(tid, gp)
            elif tid is not None:
                self.take_clicked.emit(tid)
            else:
                self.scrub.emit(m0)
        self._press = None
        self._moved = False


class SoundBar(QtWidgets.QWidget):
    """The editor. Ruler in shot frames; the ref lane (pictures over the ref sound) slides
    over the shot audio, which never moves.

        middle-drag            scroll the ref clip (nothing changes)
        click a take box       line it up
        Ctrl+drag a take box   slip it (the box stays, its pictures and sound slide)
        drag a box edge        trim / extend its In or Out (selected take)
        plain drag, ruler      move the playhead
        wheel, Alt+right-drag  zoom          Alt+middle-drag  pan the view
        right-click            Set In / Set Out for a new take, Hide / Delete a take
    """
    scrub = QtCore.Signal(int)              # playhead (shot frame)
    scrolled = QtCore.Signal(int)             # new offset (movie frame under shot frame 0)
    slip_start = QtCore.Signal(str)         # Ctrl+press on a take box
    slip_drag = QtCore.Signal(int)          # frames moved since the press
    edge_drag = QtCore.Signal(str, str, int)  # take id, "in"/"out", frames moved since the press
    drag_done = QtCore.Signal()
    take_clicked = QtCore.Signal(str)
    zoom = QtCore.Signal(float, int)        # factor, shot frame to keep still
    pan = QtCore.Signal(int)                # new first shot frame of the view
    context = QtCore.Signal(int, str, QtCore.QPoint)

    RULER = 24
    GRAB = 8

    def __init__(self, parent=None):
        super(SoundBar, self).__init__(parent)
        self.setMinimumHeight(170)
        self.setMinimumWidth(100)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.a = 0
        self.n = 100
        self.off = 0
        self.head = 0
        self.ref_val = lambda m: 0.0        # by movie frame
        self.shot_val = lambda f: 0.0       # by shot frame
        self.thumb = lambda m: None         # movie frame -> image path or None
        self.aspect = 16 / 9.0
        self.boxes = []                     # dicts: tid, f0, f1, color, lined, sel, slip, hidden
        self.mark_in = None                 # new take marks (shot frames)
        self.mark_out = None
        self.silent = False
        self.readout = ""
        self._pix = {}
        self._mouse = QtCore.QPointF(0, 0)
        self._drag = None
        self._hover = None

    # ---------------------------------------------------------------- geometry
    def set_view(self, a, n):
        self.a, self.n = int(a), max(12, int(n))
        self.update()

    def fx(self, f):
        return (f - self.a) / float(self.n) * self.width()

    def xf(self, x):
        return self.a + int(x / float(max(1, self.width())) * self.n)

    def _lanes(self):
        R = self.RULER
        ref_h = (self.height() - R) * 0.62
        return R, R + ref_h, self.height()          # ref top, shot top, bottom

    def _box_at(self, x, y):
        r0, s0, _ = self._lanes()
        if not (r0 <= y < s0):
            return None
        hit = None
        for b in self.boxes:
            if self.fx(b["f0"]) <= x <= self.fx(b["f1"] + 1):
                if hit is None or b["sel"]:
                    hit = b
        return hit

    def _edge_at(self, x, y):
        r0, s0, _ = self._lanes()
        if not (r0 <= y < s0):
            return None
        for b in self.boxes:
            if not b["sel"]:
                continue
            if abs(x - self.fx(b["f0"])) <= self.GRAB:
                return b, "in"
            if abs(x - self.fx(b["f1"] + 1)) <= self.GRAB:
                return b, "out"
        return None

    def _mono(self, px):
        f = QtGui.QFont("Consolas" if QtCore.QSysInfo.productType() == "windows" else "Monospace")
        f.setStyleHint(QtGui.QFont.Monospace)
        f.setPixelSize(px)
        return f

    def _scaled(self, path, h):
        key = (path, h)
        pm = self._pix.get(key)
        if pm is None:
            src = QtGui.QPixmap(path)
            if src.isNull():
                return None
            pm = src.scaledToHeight(h, Qt.SmoothTransformation)
            if len(self._pix) > 900:
                self._pix.clear()
            self._pix[key] = pm
        return pm

    # ---------------------------------------------------------------- drawing
    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        W, H = self.width(), self.height()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        clip = QtGui.QPainterPath()
        clip.addRoundedRect(QtCore.QRectF(0, 0, W, H), 4, 4)
        p.setClipPath(clip)
        p.fillRect(self.rect(), qc(FIELD))
        p.setRenderHint(QtGui.QPainter.Antialiasing, False)
        R = self.RULER
        r0, s0, _ = self._lanes()
        fw = W / float(self.n)
        # ruler (shot frames)
        p.fillRect(0, 0, W, R, qc("#232323"))
        p.setFont(self._mono(10))
        every = next((k for k in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if fw * k >= 36), 2000)
        tick = 1 if fw >= 4 else (5 if fw * 5 >= 4 else every // 2 or 1)
        f = (self.a // tick) * tick
        while f <= self.a + self.n:
            x = int(self.fx(f))
            p.setPen(qc("#4a4a4a"))
            p.drawLine(x, R - (8 if f % every == 0 else 4), x, R - 1)
            if f % every == 0:
                p.setPen(qc(TEXT2))
                p.drawText(x + 3, 13, str(f))
            f += tick
        p.setPen(qc("#2c2c2c"))
        p.drawLine(0, int(s0), W, int(s0))
        # ref lane: pictures (top), ref sound (bottom)
        pic_h = int((s0 - r0) * (1.0 if self.silent else 0.6))
        if pic_h > 8:
            tw = max(8.0, pic_h * max(0.4, min(2.5, self.aspect)))
            step = max(1, int(round(tw / fw)))
            m_first = self.a + self.off
            m = (m_first // step) * step
            while m <= self.a + self.n + self.off:
                path = self.thumb(m)
                x = self.fx(m - self.off)
                cell = step * fw
                if path:
                    pm = self._scaled(path, pic_h)
                    if pm is not None:
                        src_w = min(pm.width(), cell)
                        sx = (pm.width() - src_w) / 2.0
                        p.drawPixmap(QtCore.QRectF(x, r0, src_w, pic_h), pm, QtCore.QRectF(sx, 0, src_w, pic_h))
                p.setPen(qc("#151515"))
                p.drawLine(int(x), int(r0), int(x), int(r0 + pic_h))
                m += step
        wave_top = r0 + pic_h
        wave_h = s0 - wave_top
        cols = int(max(1, min(self.n, W // 2)))
        stp = self.n / float(cols)
        for i in range(cols):
            f0 = self.a + int(i * stp)
            f1 = max(f0 + 1, self.a + int((i + 1) * stp))
            x = i * W / float(cols)
            w = max(1.0, W / float(cols) - (1 if W / float(cols) > 3 else 0))
            played = f0 <= self.head
            if wave_h > 6:
                vr = max([self.ref_val(ff + self.off) for ff in range(f0, f1)])
                hr = max(2.0, vr * (wave_h - 6))
                p.fillRect(QtCore.QRectF(x, wave_top + wave_h / 2 - hr / 2, w, hr), qc(REF_ON if played else REF_OFF))
            vs = max([self.shot_val(ff) for ff in range(f0, f1)])
            hs = max(2.0, vs * (H - s0 - 10))
            p.fillRect(QtCore.QRectF(x, s0 + (H - s0) / 2 - hs / 2, w, hs), qc(SHOT_ON if played else SHOT_OFF))
        # take boxes
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        lab = QtGui.QFont(self.font())
        lab.setPixelSize(11)
        lab.setBold(True)
        p.setFont(lab)
        for b in sorted(self.boxes, key=lambda b: b["sel"]):
            x0, x1 = self.fx(b["f0"]), self.fx(b["f1"] + 1)
            if x1 < -4 or x0 > W + 4:
                continue
            rr = QtCore.QRectF(x0 + 1, r0 + 1, max(4.0, x1 - x0 - 2), s0 - r0 - 2)
            c = qc(b["color"])
            fill = QtGui.QColor(c)
            fill.setAlpha(34 if b["lined"] else 14)
            pen = QtGui.QPen(c, 2)
            if not b["lined"]:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.setBrush(fill)
            p.drawRoundedRect(rr, 3, 3)
            if b["sel"]:
                p.setPen(QtGui.QPen(qc(ORANGE), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rr.adjusted(-2, -1, 2, 1), 4, 4)
            txt = "Take %s" % b["tid"] + (("  %+d" % b["slip"]) if b["slip"] else "")
            fm = p.fontMetrics()
            tw = (fm.horizontalAdvance(txt) if hasattr(fm, "horizontalAdvance") else fm.width(txt)) + 12
            tx = min(max(rr.left() + 3, 3.0), max(rr.left() + 3, rr.right() - tw - 3))
            tag = QtCore.QRectF(tx, r0 + 4, tw, 17)
            if tag.right() <= rr.right() + 1 or rr.width() > 30:
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawRoundedRect(tag, 3, 3)
                p.setPen(qc("#1d1d1d"))
                p.drawText(tag, Qt.AlignCenter, txt)
            if b["sel"]:
                for ex in (x0, x1):
                    hot = self._hover in (("edge", b["tid"], "in"), ("edge", b["tid"], "out")) and \
                        abs(ex - (x0 if self._hover[2] == "in" else x1)) < 1
                    hr = QtCore.QRectF(ex - 4, r0 + (s0 - r0) * 0.35, 8, (s0 - r0) * 0.3)
                    p.setPen(QtGui.QPen(qc("#1d1d1d"), 1))
                    p.setBrush(qc("#ffc078") if hot else qc(ORANGE))
                    p.drawRoundedRect(hr, 3, 3)
        # new-take marks
        tint = qc(TEAL)
        if self.mark_in is not None:
            end = self.mark_out + 1 if self.mark_out is not None else self.head + 1
            xa, xb = self.fx(self.mark_in), self.fx(end)
            fill = QtGui.QColor(tint)
            fill.setAlpha(30)
            pen = QtGui.QPen(tint, 1.5)
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.setBrush(fill)
            p.drawRect(QtCore.QRectF(min(xa, xb), R, abs(xb - xa), H - R))
        fl = QtGui.QFont(lab)
        p.setFont(fl)
        for key, fr in (("In", self.mark_in), ("Out", self.mark_out)):
            if fr is None:
                continue
            x = self.fx(fr) if key == "In" else self.fx(fr + 1)
            p.setPen(Qt.NoPen)
            p.setBrush(tint)
            p.drawRect(QtCore.QRectF(x - 1, R, 2, H - R))
            txt = "%s %d" % (key, fr)
            fm = p.fontMetrics()
            tw = (fm.horizontalAdvance(txt) if hasattr(fm, "horizontalAdvance") else fm.width(txt)) + 10
            tx = x if key == "In" else x - tw
            p.drawRoundedRect(QtCore.QRectF(tx, 2, tw, R - 5), 2, 2)
            p.setPen(qc("#1d1d1d"))
            p.drawText(QtCore.QRectF(tx, 2, tw, R - 5), Qt.AlignCenter, txt)
        # playhead
        x = self.fx(self.head + 0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(10, 10, 10, 200))
        p.drawRect(QtCore.QRectF(x - 2.5, R, 5, H - R))
        p.setBrush(qc("#ffffff"))
        p.drawRect(QtCore.QRectF(x - 1.5, 0, 3, H))
        fh = self._mono(11)
        fh.setBold(True)
        p.setFont(fh)
        txt = str(self.head)
        fm = p.fontMetrics()
        tw = max(30, (fm.horizontalAdvance(txt) if hasattr(fm, "horizontalAdvance") else fm.width(txt)) + 12)
        hr = QtCore.QRectF(x - tw / 2.0, 1, tw, R - 3)
        p.setPen(QtGui.QPen(QtGui.QColor(10, 10, 10, 220), 1))
        p.setBrush(qc(HEAD))
        p.drawRoundedRect(hr, 3, 3)
        p.setPen(qc("#1d1d1d"))
        p.drawText(hr, Qt.AlignCenter, txt)
        if self.silent:
            p.setFont(lab)
            p.setPen(qc("#d9c9b4"))
            p.drawText(QtCore.QRectF(8, s0 - 20, W - 16, 18), Qt.AlignLeft | Qt.AlignVCenter, "No sound in this clip")
        if self.readout:
            f3 = self._mono(13)
            f3.setBold(True)
            p.setFont(f3)
            fm = p.fontMetrics()
            tw = (fm.horizontalAdvance(self.readout) if hasattr(fm, "horizontalAdvance") else fm.width(self.readout)) + 14
            mx, my = self._mouse.x(), self._mouse.y()
            bx = mx + 14 if mx + 14 + tw < W else mx - 14 - tw
            by = max(R + 2, min(H - 26, my - 30))
            box = QtCore.QRectF(bx, by, tw, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(20, 20, 20, 225))
            p.drawRoundedRect(box, 3, 3)
            p.setPen(qc(ORANGE))
            p.drawText(box, Qt.AlignCenter, self.readout)

    # ---------------------------------------------------------------- mouse
    def _btn(self, e, b):
        try:
            return e.button() == b
        except Exception:
            return False

    def mousePressEvent(self, e):
        x, y = pos_x(e), pos_y(e)
        self._mouse = QtCore.QPointF(x, y)
        alt = has_mod(e, Qt.AltModifier)
        if self._btn(e, Qt.MiddleButton):
            self._drag = ("pan", x, self.a) if alt else ("scroll", x, self.off)
            self.setCursor(Qt.ClosedHandCursor)
            return
        if self._btn(e, Qt.RightButton):
            if alt:
                self._drag = ("zoom", x, self.n, self.xf(x))
            return
        if not self._btn(e, Qt.LeftButton):
            return
        if y < self.RULER:
            self._drag = ("scrub",)
            self.scrub.emit(self.xf(x))
            return
        edge = self._edge_at(x, y)
        if edge is not None:
            b, which = edge
            self._drag = ("edge", x, b["tid"], which)
            self.setCursor(Qt.SizeHorCursor)
            return
        b = self._box_at(x, y)
        if b is not None and has_mod(e, Qt.ControlModifier):
            self.slip_start.emit(b["tid"])
            self._drag = ("slip", x)
            self.setCursor(Qt.ClosedHandCursor)
            return
        if b is not None:
            self._drag = ("box", x, b["tid"], False)
            return
        if has_mod(e, Qt.ControlModifier) and y < self._lanes()[1]:
            self._drag = ("scroll", x, self.off)
            self.setCursor(Qt.ClosedHandCursor)
            return
        self._drag = ("scrub",)
        self.scrub.emit(self.xf(x))

    def mouseMoveEvent(self, e):
        x, y = pos_x(e), pos_y(e)
        self._mouse = QtCore.QPointF(x, y)
        fw = self.width() / float(self.n)
        if self._drag is None:
            edge = self._edge_at(x, y)
            if edge is not None:
                self._set_hover(("edge", edge[0]["tid"], edge[1]))
                self.setCursor(Qt.SizeHorCursor)
                self.setToolTip("Drag to trim or extend the %s" % ("In" if edge[1] == "in" else "Out"))
                return
            self._set_hover(None)
            b = self._box_at(x, y)
            r0, s0, _ = self._lanes()
            if b is not None:
                self.setCursor(Qt.PointingHandCursor)
                self.setToolTip("Take %s: click to line it up · Ctrl+drag to slip it" % b["tid"])
            elif r0 <= y < s0:
                self.setCursor(Qt.OpenHandCursor)
                self.setToolTip("Ref clip: middle-drag to scroll · wheel to zoom · right-click for In / Out")
            else:
                self.setCursor(Qt.IBeamCursor)
                self.setToolTip("Shot audio · drag to move the playhead" if y >= s0 else "Drag to move the playhead")
            return
        kind = self._drag[0]
        if kind == "scrub":
            self.scrub.emit(self.xf(x))
        elif kind == "box":
            _, x0, tid, moved = self._drag
            if moved or abs(x - x0) > 3:
                self._drag = ("box", x0, tid, True)
                self.scrub.emit(self.xf(x))
        elif kind == "slip":
            self.slip_drag.emit(int(round((x - self._drag[1]) / fw)))
        elif kind == "edge":
            _, x0, tid, which = self._drag
            self.edge_drag.emit(tid, which, int(round((x - x0) / fw)))
        elif kind == "scroll":
            _, x0, off0 = self._drag
            self.scrolled.emit(off0 - int(round((x - x0) / fw)))
        elif kind == "pan":
            _, x0, a0 = self._drag
            self.pan.emit(a0 - int(round((x - x0) / fw)))
        elif kind == "zoom":
            _, x0, n0, anchor = self._drag
            want = n0 * (0.995 ** (x - x0))
            self.zoom.emit(want / float(self.n), anchor)
        self.update()

    def mouseReleaseEvent(self, e):
        d = self._drag
        self._drag = None
        self.readout = ""
        if d is not None:
            if d[0] == "box" and not d[3]:
                self.take_clicked.emit(d[2])
            elif d[0] in ("slip", "edge"):
                self.drag_done.emit()
            elif d[0] == "zoom":
                self._zoomed = True
        self.setCursor(Qt.IBeamCursor)
        self.update()

    def _set_hover(self, h):
        if h != self._hover:
            self._hover = h
            self.update()

    def leaveEvent(self, e):
        self._set_hover(None)

    def wheelEvent(self, e):
        d = e.angleDelta()
        v = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
        if not v:
            return
        try:
            x = e.position().x()
        except AttributeError:
            x = e.pos().x()
        self.zoom.emit(1.0 / 1.18 if v > 0 else 1.18, self.xf(x))

    def contextMenuEvent(self, e):
        if getattr(self, "_zoomed", False) or has_mod(e, Qt.AltModifier):
            self._zoomed = False
            return
        b = self._box_at(e.pos().x(), e.pos().y())
        self.context.emit(self.xf(e.pos().x()), b["tid"] if b else "", e.globalPos())


class CamButton(QtWidgets.QToolButton):
    """[camera icon  shotCam1 ▾]: shrinks with the row, long names end in '…'."""

    def __init__(self, parent=None):
        super(CamButton, self).__init__(parent)
        self.setObjectName("cambtn")
        self.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.setMinimumWidth(112)
        self._cam = ""
        self._icon = kind_pixmap("cam")

    def set_camera(self, name):
        self._cam = name or "pick a camera"
        self.setToolTip("Camera: %s. Click to pick another." % self._cam)
        self.update()

    def sizeHint(self):
        return QtCore.QSize(110, 22)

    def minimumSizeHint(self):
        return QtCore.QSize(112, 22)

    def paintEvent(self, e):
        super(CamButton, self).paintEvent(e)          # the box itself, from the style sheet
        p = QtGui.QPainter(self)
        p.drawPixmap(6, (self.height() - 16) // 2, self._icon)
        r = self.rect().adjusted(26, 0, -16, 0)
        p.setPen(qc(TEXT))
        p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter,
                   self.fontMetrics().elidedText(self._cam.split(":")[-1], Qt.ElideMiddle, r.width()))
        p.drawText(self.rect().adjusted(0, 0, -5, 0), Qt.AlignRight | Qt.AlignVCenter, "\u25be")


class PlaneRow(QtWidgets.QFrame):
    """One plane: eye, name, tag, depth; then [camera ▾] [Constrained | Free] [size ▾].
    The camera is picked once and stays picked; the switch only changes how the plane
    rides: constrained to that camera, or free in the set and lined up to it."""
    selected = QtCore.Signal(int)
    eye = QtCore.Signal(int)
    setup = QtCore.Signal(int, str, str)       # uid, kind, camera
    size_picked = QtCore.Signal(int, str)             # uid, "actual" | "1080" | "540"
    trash = QtCore.Signal(int)
    switch = QtCore.Signal(int)                # plane from another clip: switch the dropdown to its clip

    def __init__(self, uid, cameras_fn, parent=None):
        super(PlaneRow, self).__init__(parent)
        self.uid = uid
        self._cameras = cameras_fn
        self.kind = "cam"
        self.camera = ""
        self.setObjectName("prow")
        self.stripe = QtWidgets.QFrame(self)
        self.stripe.setObjectName("stripe")
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(12, 5, 8, 7)
        col.setSpacing(4)
        self.eyeb = QtWidgets.QToolButton()
        self.eyeb.setObjectName("eye")
        self.eyeb.setFixedSize(26, 26)
        self.eyeb.clicked.connect(self._on_eye)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.eyeb)
        self.dot = QtWidgets.QLabel()
        self.dot.setFixedSize(9, 9)
        top.addWidget(self.dot)
        self.name = ElideLabel("")
        self.name.setObjectName("monob")
        top.addWidget(self.name, 3)
        self.clip = ElideLabel("")
        self.clip.setObjectName("monoclip")
        top.addWidget(self.clip, 2)
        self.tag = QtWidgets.QLabel()
        self.tag.setObjectName("tag")
        top.addWidget(self.tag)
        self.depth = QtWidgets.QLabel()
        self.depth.setObjectName("monosmall")
        self.depth.setMinimumWidth(34)
        self.depth.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self.depth)
        self.trashb = QtWidgets.QToolButton()
        self.trashb.setObjectName("eye")
        self.trashb.setFixedSize(24, 22)
        self.trashb.setIcon(trash_icon())
        self.trashb.setToolTip("Remove from the scene (on Update scene). Delete key does the same.")
        self.trashb.clicked.connect(self._on_trash)
        top.addWidget(self.trashb)
        col.addLayout(top)
        bot = QtWidgets.QHBoxLayout()
        bot.setSpacing(5)
        self.camb = CamButton()
        self.cam_menu = QtWidgets.QMenu(self.camb)
        self.cam_menu.aboutToShow.connect(self._fill_cam_menu)
        self.cam_menu.triggered.connect(self._on_cam_action)
        self.camb.setMenu(self.cam_menu)
        bot.addWidget(self.camb, 1)
        sw = QtWidgets.QHBoxLayout()
        sw.setSpacing(0)
        self.conb = self._kind_button("cam", "Constrained", self.CON_TIP, "left")
        self.freeb = self._kind_button("free", "Free", self.FREE_TIP, "right")
        sw.addWidget(self.conb)
        sw.addWidget(self.freeb)
        bot.addLayout(sw)
        self.sizeb = QtWidgets.QToolButton()
        self.sizeb.setObjectName("sizebtn")
        self.sizeb.setText("1080 \u25be")
        self.sizeb.setToolTip("Image size: pick one")
        self.sizeb.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.size_menu = QtWidgets.QMenu(self.sizeb)
        self.size_menu.aboutToShow.connect(self._fill_size_menu)
        self.size_menu.triggered.connect(self._on_size_action)
        self.sizeb.setMenu(self.size_menu)
        bot.addWidget(self.sizeb)
        oth = QtWidgets.QHBoxLayout()           # own line: never squeezes Camera / Free
        oth.setSpacing(4)
        self.other_lbl = QtWidgets.QLabel("other clip \u00b7")
        self.other_lbl.setObjectName("othertxt")
        oth.addWidget(self.other_lbl)
        self.switchb = QtWidgets.QPushButton("Switch to it")
        self.switchb.setObjectName("olink")
        self.switchb.setCursor(Qt.PointingHandCursor)
        self.switchb.clicked.connect(self._on_switch)
        oth.addWidget(self.switchb)
        oth.addStretch(1)
        col.addLayout(bot)
        col.addLayout(oth)
        self.set_other(None)
        self.setCursor(Qt.PointingHandCursor)

    CON_TIP = "Constrained to the camera: moves with it, seen only through it"
    FREE_TIP = "Free in the set: placed facing this camera, seen from every view"

    def _kind_button(self, kind, text, tip, side):
        b = QtWidgets.QToolButton()
        b.setObjectName("kindbtn")
        b.setProperty("kind", kind)
        b.setProperty("side", side)
        b.setText(text)
        b.setToolTip(tip)
        b.clicked.connect(self._on_kind)
        return b

    def _on_eye(self, *a):
        self.eye.emit(self.uid)

    def _on_trash(self, *a):
        self.trash.emit(self.uid)

    def _on_switch(self, *a):
        self.switch.emit(self.uid)

    def _on_kind(self, *a):
        b = self.sender()
        k = b.property("kind") if b is not None else None
        if k and k != self.kind:
            self.setup.emit(self.uid, k, self.camera)

    def _on_cam_action(self, a):
        c = a.data()
        if c and c != self.camera:
            self.setup.emit(self.uid, self.kind, c)

    def _on_size_action(self, a):
        k = a.data()
        if k:
            self.size_picked.emit(self.uid, k)

    def _fill_cam_menu(self):
        """Shot cameras first; Maya's start-up cameras under their own heading."""
        m = self.cam_menu
        m.clear()
        shot, startup = self._cameras()
        for i, group in enumerate((shot, startup)):
            if i and group:
                m.addSeparator()
                m.addAction("Start-up cameras").setEnabled(False)
            for c in group:
                a = m.addAction(c)
                a.setCheckable(True)
                a.setChecked(c == self.camera)
                a.setData(c)
        if not shot and not startup:
            m.addAction("No cameras in the scene").setEnabled(False)

    def set_size(self, choice, options):
        """options: [(key, label)] that make sense for this clip; choice: current key."""
        self._size_opts = list(options)
        self._size = choice
        lab = dict(options).get(choice, choice)
        if lab[:1].isdigit():
            lab = lab.split(" ")[0]              # "1080 (actual)" in the menu, "1080" on the button
        self.sizeb.setText(lab + " \u25be")

    def _fill_size_menu(self):
        self.size_menu.clear()
        for k, lab in getattr(self, "_size_opts", []):
            a = self.size_menu.addAction(lab)
            a.setCheckable(True)
            a.setChecked(k == getattr(self, "_size", None))
            a.setData(k)

    def set_other(self, clip_name):
        """clip_name: this plane comes from another clip than the one in the dropdown."""
        on = bool(clip_name)
        self.other_lbl.setVisible(on)
        self.switchb.setVisible(on)
        if on:
            self.switchb.setToolTip("Switch the clip dropdown to %s to check, slip or trim this take" % clip_name)
        self.clip.setProperty("other", on)
        repolish(self.clip)

    def set_setup(self, kind, camera):
        self.kind, self.camera = kind, camera
        self.camb.set_camera(camera)
        for b, k in ((self.conb, "cam"), (self.freeb, "free")):
            b.setProperty("on", k == kind)
            repolish(b)
        col = CAM_COL if kind == "cam" else FREE_COL
        self.dot.setStyleSheet("background: %s; border-radius: 4px;" % col)
        self.stripe.setStyleSheet("background: %s; border: none;" % col)
        self.setProperty("kind", kind)
        repolish(self)

    def resizeEvent(self, e):
        super(PlaneRow, self).resizeEvent(e)
        self.stripe.setGeometry(1, 1, 6, self.height() - 2)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press_y = pos_y(e)
            self.selected.emit(self.uid)

    def mouseMoveEvent(self, e):
        y0 = getattr(self, "_press_y", None)
        if y0 is None or abs(pos_y(e) - y0) < 6:
            return
        self._press_y = None
        drag = QtGui.QDrag(self)
        md = QtCore.QMimeData()
        md.setData("application/x-ref-plane", QtCore.QByteArray(str(self.uid).encode()))
        drag.setMimeData(md)
        drag.setPixmap(self.grab())
        drag.setHotSpot(QtCore.QPoint(20, 12))
        drag.exec(Qt.MoveAction) if hasattr(drag, "exec") else drag.exec_(Qt.MoveAction)

    def mouseReleaseEvent(self, e):
        self._press_y = None


class RowList(QtWidgets.QWidget):
    """Holds the plane rows; drop a row above or below another to change its depth."""
    dropped = QtCore.Signal(int, int, bool)       # dragged uid, target uid, above

    def __init__(self, parent=None):
        super(RowList, self).__init__(parent)
        self.setAcceptDrops(True)
        self._line = None
        self.allowed = lambda uid, target: True

    def _target(self, y):
        rows = [w for w in self.findChildren(PlaneRow) if w.isVisible() and w.parent() is self]
        rows.sort(key=lambda w: w.y())
        for w in rows:
            if y < w.y() + w.height() / 2.0:
                return w, True
        return (rows[-1], False) if rows else (None, True)

    def _uid(self, e):
        try:
            return int(bytes(e.mimeData().data("application/x-ref-plane")).decode())
        except Exception:
            return None

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat("application/x-ref-plane"):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        uid = self._uid(e)
        w, above = self._target(pos_y(e))
        ok = w is not None and w.uid != uid and self.allowed(uid, w.uid)
        if ok:
            e.acceptProposedAction()
            self._line = w.y() - 2 if above else w.y() + w.height() + 1
        else:
            e.ignore()
            self._line = None
        self.update()

    def dragLeaveEvent(self, e):
        self._line = None
        self.update()

    def dropEvent(self, e):
        uid = self._uid(e)
        w, above = self._target(pos_y(e))
        self._line = None
        self.update()
        if w is not None and uid is not None and w.uid != uid and self.allowed(uid, w.uid):
            e.acceptProposedAction()
            self.dropped.emit(uid, w.uid, above)

    def paintEvent(self, e):
        if self._line is not None:
            p = QtGui.QPainter(self)
            p.fillRect(QtCore.QRectF(4, self._line - 1, self.width() - 8, 3), qc(ORANGE))


def eye_icon(on):
    pm = QtGui.QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    c = qc(TEXT if on else "#6f6f6f")
    p.setPen(QtGui.QPen(c, 1.4))
    path = QtGui.QPainterPath()
    path.moveTo(1.5, 8)
    path.quadTo(8, 1, 14.5, 8)
    path.quadTo(8, 15, 1.5, 8)
    p.drawPath(path)
    if on:
        p.setBrush(c)
    p.drawEllipse(QtCore.QPointF(8, 8), 2, 2)
    if not on:
        p.drawLine(3, 13, 13, 3)
    p.end()
    return QtGui.QIcon(pm)


def kind_pixmap(kind):
    pm = QtGui.QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(QtGui.QPen(qc(TEXT2), 1.3))
    if kind == "cam":
        p.drawRect(QtCore.QRectF(1.5, 4.5, 9, 7))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(10.5, 7), QtCore.QPointF(14.5, 5), QtCore.QPointF(14.5, 11), QtCore.QPointF(10.5, 9)]))
    else:
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(4, 3.5), QtCore.QPointF(14, 3.5), QtCore.QPointF(12, 12.5), QtCore.QPointF(2, 12.5)]))
    p.end()
    return pm


def transport_icon(kind, color="#e2e2e2"):
    pm = QtGui.QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(qc(color))
    P = lambda pts: QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in pts])
    if kind == "play":
        p.drawPolygon(P([(4, 2.5), (13.5, 8), (4, 13.5)]))
    elif kind == "pause":
        p.drawRect(QtCore.QRectF(4, 3, 3, 10))
        p.drawRect(QtCore.QRectF(9, 3, 3, 10))
    elif kind == "back":
        p.drawRect(QtCore.QRectF(3, 3, 2, 10))
        p.drawPolygon(P([(13, 3), (6, 8), (13, 13)]))
    elif kind == "fwd":
        p.drawRect(QtCore.QRectF(11, 3, 2, 10))
        p.drawPolygon(P([(3, 3), (10, 8), (3, 13)]))
    p.end()
    return QtGui.QIcon(pm)


RED = "#d9534f"


def trash_icon(color=None):
    pm = QtGui.QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(QtGui.QPen(qc(color or TEXT2), 1.4 if color else 1.3))
    p.drawLine(QtCore.QPointF(3, 4.5), QtCore.QPointF(13, 4.5))
    p.drawLine(QtCore.QPointF(6.5, 4.5), QtCore.QPointF(7, 2.5))
    p.drawLine(QtCore.QPointF(7, 2.5), QtCore.QPointF(9, 2.5))
    p.drawLine(QtCore.QPointF(9, 2.5), QtCore.QPointF(9.5, 4.5))
    p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(4.5, 4.5), QtCore.QPointF(5.3, 13.5), QtCore.QPointF(10.7, 13.5), QtCore.QPointF(11.5, 4.5)]))
    p.drawLine(QtCore.QPointF(8, 6.5), QtCore.QPointF(8, 11.5))
    p.end()
    return QtGui.QIcon(pm)


def key_icon():
    pm = QtGui.QPixmap(12, 12)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(qc("#e8b0b4"))
    p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(6, 1), QtCore.QPointF(11, 6), QtCore.QPointF(6, 11), QtCore.QPointF(1, 6)]))
    p.end()
    return QtGui.QIcon(pm)


STYLE = """
QWidget#refRoot { background: %(BG)s; color: %(TEXT)s; font-size: 12px; }
QFrame#col { background: %(PANEL)s; border-radius: 6px; }
QFrame#box { background: #2a2a2a; border-radius: 4px; }
QFrame#banner { background: rgba(243,154,60,30); border: 1px solid %(ORANGE)s; border-radius: 4px; }
QLabel { color: %(TEXT)s; background: transparent; }
QLabel#small, ElideLabel#small { color: %(TEXT2)s; font-size: 11px; }
QLabel#cap { color: %(TEXT2)s; }
QLabel#mono, QLabel#monob, QLabel#monosmall { font-family: Consolas, "DejaVu Sans Mono", Menlo, monospace; }
QLabel#monob { font-weight: 600; }
QLabel#monosmall { color: %(TEXT2)s; font-size: 11px; }
QLabel#tag { color: #1d1d1d; background: %(ORANGE)s; border-radius: 3px; padding: 1px 7px; font-size: 11px; font-weight: 600; }
QLabel#tag[state="remove"] { color: #ffffff; background: #d9534f; }
QPushButton, QToolButton { background: %(BTN)s; color: %(TEXT)s; border: none; border-radius: 4px; padding: 5px 10px; }
QPushButton:hover, QToolButton:hover { background: #474747; }
QPushButton:disabled, QToolButton:disabled { color: #6f6f6f; background: #333333; }
QPushButton#primary { background: %(BLUE)s; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #5b93bf; }
QPushButton#quiet { background: transparent; color: %(TEXT2)s; }
QPushButton#danger { background: transparent; color: %(ORANGE_TXT)s; border: 1px solid #5a4632; }
QPushButton#link { background: transparent; color: %(BLUE_TXT)s; text-decoration: underline; padding: 0; }
QPushButton#update { height: 36px; font-weight: 600; font-size: 13px; }
QPushButton#update[pending="true"] { background: %(ORANGE)s; color: #1d1d1d; }
QPushButton#play { background: #4a4a4a; min-width: 44px; min-height: 30px; }
QPushButton#play[on="true"] { background: %(ORANGE)s; color: #1d1d1d; }
QToolButton#eye { background: transparent; padding: 0; }
QPushButton#clipbtn { background: #222; border: 1px solid %(ORANGE)s; border-radius: 4px; text-align: left; }
QPushButton#clipbtn:hover { background: #2a2a2a; }
QWidget#cliprow { border-radius: 3px; }
QWidget#cliprow:hover { background: #3a3a3a; }
QWidget#cliprow[cur="true"] { background: rgba(243,154,60,36); }
ElideLabel#monoclip { font-family: Consolas, "DejaVu Sans Mono", Menlo, monospace; font-size: 11px; color: #c8c8c8; }
ElideLabel#monoclip[other="true"] { color: #8a8a8a; }
QLabel#othertxt { color: #f0b26e; font-size: 11px; }
QPushButton#olink { background: transparent; color: %(ORANGE)s; text-decoration: underline; padding: 0; font-size: 11px; }
QPushButton#teal { background: %(TEAL)s; color: #1d1d1d; font-weight: 600; }
QLabel#chip { border-radius: 3px; padding: 0 6px; font-size: 11px; font-weight: 600; }
QToolButton#sizebtn { background: %(SIZE_COL)s; color: #1d1d1d; font-weight: 600; font-size: 12px; padding: 2px 6px; border-radius: 3px; }
QToolButton#sizebtn::menu-indicator { image: none; width: 0px; }
QFrame#deleted { background: rgba(217,83,79,30); border: 1px solid #b5423f; border-radius: 5px; }
QPushButton#delfold { background: transparent; color: #f2a29e; font-weight: 600; text-align: left; padding: 3px 2px; }
QPushButton#delempty { background: transparent; color: #f2a29e; border: 1px solid #b5423f; padding: 2px 8px; }
QPushButton#delempty:hover { background: rgba(217,83,79,60); }
QFrame#delask { background: rgba(217,83,79,56); border-radius: 3px; }
QFrame#delrow { background: rgba(0,0,0,46); border-radius: 3px; }
QLabel#delbadge { color: #1d1d1d; font-weight: 600; font-size: 10.5px; padding: 0 5px; border-radius: 2px; }
QPushButton#red { background: %(RED)s; color: white; font-weight: 600; }
QToolButton#hidebtn { background: rgba(20,20,20,200); color: #c8c8c8; padding: 0; font-size: 11px; border-radius: 3px; }
QToolButton#hidebtn:hover { background: #474747; color: #e2e2e2; }
QToolButton#hidebtn:disabled { color: #4f4f4f; }
QToolButton#fold { background: transparent; color: %(TEXT2)s; text-align: left; padding: 4px 4px; }
QToolButton#cambtn { font-size: 12px; background: #262626; border: 1px solid #555; border-radius: 3px; }
QToolButton#cambtn:hover { background: #303030; }
QToolButton#cambtn::menu-indicator { image: none; width: 0px; }
QToolButton#kindbtn { background: #3a3a3a; color: #c9c9c9; font-size: 12px; padding: 2px 6px; border: 1px solid #555; border-radius: 0px; }
QToolButton#kindbtn[side="left"] { border-top-left-radius: 3px; border-bottom-left-radius: 3px; border-right: none; }
QToolButton#kindbtn[side="right"] { border-top-right-radius: 3px; border-bottom-right-radius: 3px; }
QToolButton#kindbtn:hover { background: #454545; }
QToolButton#kindbtn[on="true"][kind="cam"] { background: %(CAM_COL)s; color: #1d1d1d; font-weight: 600; }
QToolButton#kindbtn[on="true"][kind="free"] { background: %(FREE_COL)s; color: #1d1d1d; font-weight: 600; }
QWidget#listbg { background: %(PANEL)s; }
QToolButton#small { padding: 2px 6px; background: #353535; }
QFrame#seg { background: %(FIELD)s; border-radius: 4px; }
QToolButton#segbtn { background: transparent; color: #c0c0c0; padding: 4px 8px; border-radius: 3px; }
QToolButton#segbtn:checked { background: %(ORANGE)s; color: #1d1d1d; font-weight: 600; }
QToolButton#segbtn:disabled { color: #5f5f5f; }
QFrame#card { background: %(RAISED)s; border-radius: 4px; border: 1px solid transparent; }
QFrame#card[sel="true"] { background: rgba(243,154,60,26); border: 1px solid %(ORANGE)s; }
QFrame#prow { background: %(RAISED)s; border-radius: 4px; border: 2px solid transparent; }
QFrame#prow[kind="cam"] { border: 1px solid rgba(232,197,71,128); padding: 1px; }
QFrame#prow[kind="free"] { border: 1px solid rgba(138,147,232,128); padding: 1px; }
QFrame#prow[sel="true"] { background: rgba(243,154,60,26); border: 2px solid %(ORANGE)s; padding: 0px; }
QFrame#prow[state="new"] { background: rgba(243,154,60,20); border: 2px dashed %(ORANGE)s; padding: 0px; }
QFrame#prow[state="new"][sel="true"] { background: rgba(243,154,60,38); border: 2px dashed %(ORANGE)s; padding: 0px; }
QFrame#prow[state="remove"] { background: rgba(217,83,79,40); border: 2px solid #d9534f; padding: 0px; }
QFrame#prow[state="remove"][sel="true"] { background: rgba(217,83,79,52); border: 2px solid #d9534f; padding: 0px; }
QComboBox, QSpinBox, QLineEdit { background: %(FIELD)s; color: %(TEXT)s; border: none; border-radius: 3px; padding: 4px 6px; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QSplitter::handle { background: transparent; }
QSplitter::handle:hover { background: #3a3a3a; }
QSlider::groove:horizontal { height: 4px; background: #1d1d1d; border-radius: 2px; }
QSlider::sub-page:horizontal { background: %(ORANGE)s; border-radius: 2px; }
QSlider::handle:horizontal { background: #e2e2e2; width: 12px; margin: -5px 0; border-radius: 6px; }
QProgressBar { background: %(FIELD)s; border: none; border-radius: 3px; height: 6px; text-align: center; color: transparent; }
QProgressBar::chunk { background: %(ORANGE)s; border-radius: 3px; }
QCheckBox { color: %(TEXT)s; }
""" % dict(BG=BG, PANEL=PANEL, TEXT=TEXT, TEXT2=TEXT2, ORANGE=ORANGE, ORANGE_TXT=ORANGE_TXT, BLUE=BLUE,
           BLUE_TXT=BLUE_TXT, BTN=BTN, RAISED=RAISED, FIELD=FIELD, CAM_COL=CAM_COL, FREE_COL=FREE_COL, RED=RED, SIZE_COL=SIZE_COL, TEAL=TEAL)
