"""The MKReference window: takes (left), check (middle), planes in this scene (right)."""
import json
import os

import maya.cmds as cmds

from . import VERSION, apply as ap, media, scene, session as ses, settings
from . import takes as tk
from .qt import QtCore, QtGui, QtWidgets, Qt, maya_main_window, repolish
from .sound import Player
from .ui_widgets import ClipButton, ClipRow, DeletedArea, TEXT2, trash_icon
from .ui_widgets import (PLUM, TEAL, TEAL_TXT, BLUE_TXT, GREEN, KEY_COLORS, ORANGE_TXT, STYLE, ElideLabel, Navigator, PlaneRow,
                         PlayerView, RowList, Segmented, SoundBar, TakeCard, eye_icon, key_icon, kind_pixmap, transport_icon)

FPS = 24
COL_MIN = (280, 480, 270)
_WIN = None


def show():
    global _WIN
    # One window per Maya session, never destroyed: closing only hides it (and stops its
    # timer, Maya callbacks and sound). Tearing Qt windows down is where PySide2 (Maya 2024)
    # can crash later in garbage collection, so MKReference never does it.
    try:
        if _WIN is not None:
            if not _WIN.isVisible():
                _WIN.reopen()
            _WIN.show()
            _WIN.raise_()
            _WIN.activateWindow()
            return _WIN
    except RuntimeError:
        _WIN = None
    _WIN = RefWindow(maya_main_window())
    _WIN.show()
    return _WIN


def _norm(p):
    return os.path.normcase(os.path.normpath(p)) if p else ""


def _same_file(a, b):
    return bool(a and b) and _norm(a) == _norm(b)


def _short(text, n=22):
    return text if len(text) <= n else text[:n - 1] + "\u2026"


def _ov_get(name, default=None):
    if cmds.optionVar(exists=name):
        try:
            return json.loads(cmds.optionVar(q=name))
        except Exception:
            return default
    return default


def _ov_set(name, value):
    cmds.optionVar(stringValue=(name, json.dumps(value)))


def _cap(text):
    l = QtWidgets.QLabel(text)
    l.setObjectName("cap")
    return l


def _small_btn(text, tip=""):
    b = QtWidgets.QToolButton()
    b.setText(text)
    b.setObjectName("small")
    b.setToolTip(tip)
    return b


class ControlRow(QtWidgets.QWidget):
    """Label, value field, prev key, Key, next key; slider; optional snap buttons."""

    def __init__(self, label, lo, hi, snaps=(), parent=None):
        super(ControlRow, self).__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(4)
        self.label = QtWidgets.QLabel(label)
        self.label.setMinimumWidth(56)
        top.addWidget(self.label)
        self.field = QtWidgets.QLabel("")
        self.field.setMinimumWidth(58)
        self.field.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self.field)
        self.prev = _small_btn("\u2039", "Previous key")
        self.key = QtWidgets.QToolButton()
        self.key.setIcon(key_icon())
        self.key.setObjectName("small")
        self.key.setToolTip("Key at this frame")
        self.next = _small_btn("\u203a", "Next key")
        # Key buttons parked (user, 2026-10-20): planes are keyed in Maya. To bring them back:
        # for b in (self.prev, self.key, self.next):
        #     top.addWidget(b)
        for b in (self.prev, self.key, self.next):
            b.setVisible(False)
        lay.addLayout(top)
        self.slider = QtWidgets.QSlider(Qt.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setMinimumWidth(60)
        top.insertWidget(1, self.slider, 1)
        self.snaps = {}
        if snaps:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(4)
            for key, text, tip in snaps:
                b = _small_btn(text, tip)
                b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
                b.setMinimumWidth(30)
                row.addWidget(b)
                self.snaps[key] = b
            lay.addLayout(row)

    def show_state(self, text, state):
        bg, fg = KEY_COLORS.get(state, KEY_COLORS["none"])
        self.field.setText(text)
        self.field.setStyleSheet("background:%s;color:%s;border-radius:3px;padding:2px 8px;"
                                 "font-family:Consolas,'DejaVu Sans Mono',monospace;" % (bg, fg))
        self.field.setToolTip({"none": "No keys", "keyed": "Has keys on other frames", "onkey": "Key on this frame",
                               "changed": "Changed, not keyed: press Key, or it goes back when the frame changes"}.get(state, ""))

    def set_value(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(v)))
        self.slider.blockSignals(False)


class RefWindow(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(RefWindow, self).__init__(parent)
        self.setWindowFlags(Qt.Window)
        self.setObjectName("refRoot")
        self.setWindowTitle("MKReference %s" % VERSION)
        self.setAttribute(Qt.WA_DeleteOnClose, False)     # show() brings this same window back
        self.setStyleSheet(STYLE)
        self.sess = ses.get()
        self.mode = "take"
        self.sel_tid = None
        self.frame = 1001
        self.movie_f = 0
        self.g_in = None
        self.g_out = None
        self.pan = 0
        self.hear = "shot"
        self.playing = False
        self.play_from = None
        self.sel_uid = None
        self.kstate = {}
        self._slip0 = 0
        self._chunk = False
        self._update = None
        self._jobs = []
        self._cards = {}            # take id -> card, for the clip in _cards_clip only
        self._cards_clip = None
        self._rows = {}
        self._last_status = None
        self._loaded_movie = None
        self._other = None          # (uid, movie path) of a selected plane whose movie isn't loaded
        self._after_load_uid = None
        self._undo = {}             # clip key -> [(label, snapshot)] for Ctrl+Z over the MKReference window
        self._redo = {}
        self._pre = None            # snapshot before a slip / trim drag
        self._saved_snap = None
        self._tick_n = 0
        self.off = 0                # movie frame under shot frame 0 in the editor
        self.va, self.vn = 0, 200   # editor view: first shot frame, frames shown
        self.player = Player(self)
        self.last_camera = _ov_get("refTool_camera", None)
        self.last_kind = _ov_get("refTool_kind", "cam")
        self._build()
        self._restore_geometry()
        self._fill_sounds()
        self._refresh_planes()
        self._refresh_takes()
        self._refresh_middle()
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)
        self._install_jobs()

    # ================================================================ build
    def _build(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        self.split = QtWidgets.QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(8)
        root.addWidget(self.split)
        self.split.addWidget(self._build_left())
        self.split.addWidget(self._build_middle())
        self.split.addWidget(self._build_right())
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)
        for i in range(1, self.split.count()):
            self.split.handle(i).installEventFilter(self)
        self._shortcuts()

    def _col(self, w):
        f = QtWidgets.QFrame()
        f.setObjectName("col")
        f.setMinimumWidth(w)
        return f

    def _build_left(self):
        c = self._col(COL_MIN[0])
        self.left_col = c
        lay = QtWidgets.QVBoxLayout(c)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(6)
        caprow = QtWidgets.QHBoxLayout()
        caprow.addWidget(_cap("Reference clip"))
        caprow.addStretch(1)
        helpb = QtWidgets.QToolButton()
        helpb.setObjectName("small")
        helpb.setText("?")
        helpb.setToolTip("Help: mouse and keys, Check for updates")
        helpb.clicked.connect(self._help_menu)
        self._help_btn = helpb
        caprow.addWidget(helpb)
        lay.addLayout(caprow)
        row = QtWidgets.QHBoxLayout()
        self.clip_btn = ClipButton()
        self.clip_btn.setToolTip("Switch between the reference clips of this scene")
        self.clip_btn.clicked.connect(self._clip_menu)
        row.addWidget(self.clip_btn, 1)
        self.clip_trash = QtWidgets.QToolButton()
        self.clip_trash.setObjectName("eye")
        self.clip_trash.setFixedSize(28, 28)
        self.clip_trash.setIcon(trash_icon("#c9c9c9"))
        self.clip_trash.setIconSize(QtCore.QSize(16, 16))
        self.clip_trash.setToolTip("Take this clip off the list and start fresh. MKReference remembers its takes: "
                                   "open it again to get them back. Planes in Maya stay.")
        self.clip_trash.clicked.connect(lambda: self._forget_clip((self.sess.movie or {}).get("path")))
        row.addWidget(self.clip_trash)
        b = QtWidgets.QPushButton("Open\u2026")
        b.setToolTip("Open another reference clip")
        b.clicked.connect(self._open_movie)
        row.addWidget(b)
        lay.addLayout(row)
        self.movie_info = ElideLabel("")          # facts go in the clip button's tooltip
        self.movie_info.setVisible(False)
        self.listen_b = QtWidgets.QPushButton("Analyze")
        self.listen_b.setToolTip("Find this clip's takes again by listening. Found takes come back fresh "
                                 "(also hidden or deleted ones); takes you made stay. Click twice.")
        self.listen_b.clicked.connect(self._listen_again)
        lay.addWidget(self.listen_b)
        lay.addSpacing(6)
        lay.addWidget(_cap("Shot audio"))
        row = QtWidgets.QHBoxLayout()
        self.sound_box = QtWidgets.QComboBox()
        self.sound_box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.sound_box.setMinimumContentsLength(8)
        self.sound_box.setToolTip("The sound the takes are matched to. If music or effects get in the way, pick another one.")
        self.sound_box.activated.connect(self._sound_picked)
        row.addWidget(self.sound_box, 1)
        self.start_lbl = QtWidgets.QLabel("starts at")
        self.start_lbl.setObjectName("cap")
        self.start_spin = QtWidgets.QSpinBox()
        self.start_spin.setRange(-100000, 100000)
        self.start_spin.setToolTip("Shot frame where this sound starts")
        self.start_spin.editingFinished.connect(self._sound_start_changed)
        row.addWidget(self.start_lbl)
        row.addWidget(self.start_spin)
        lay.addLayout(row)
        self.load_bar = QtWidgets.QProgressBar()
        self.load_bar.setRange(0, 100)
        self.load_bar.setFixedHeight(6)
        self.load_bar.setVisible(False)
        lay.addWidget(self.load_bar)
        self.load_msg = QtWidgets.QLabel("")
        self.load_msg.setObjectName("small")
        self.load_msg.setWordWrap(True)
        self.load_msg.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        lay.addWidget(self.load_msg)
        hdr = QtWidgets.QHBoxLayout()
        hdr.addWidget(_cap("Takes"))
        self.takes_count = ElideLabel("")
        self.takes_count.setObjectName("cap")
        self.takes_count.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        hdr.addWidget(self.takes_count, 1)
        self.whole_b = _small_btn("Whole clip as a take", "No take matched the shot audio: use the whole clip as one take")
        self.whole_b.clicked.connect(self._whole_clip)
        hdr.addWidget(self.whole_b)
        for txt, on in (("Show all", True), ("Hide all", False)):
            b = _small_btn(txt, "Show every take" if on else "Hide every take that isn't in the scene")
            b.clicked.connect(lambda _c=False, v=on: self._show_all_takes(v))
            hdr.addWidget(b)
        lay.addLayout(hdr)
        self.takes_area = QtWidgets.QScrollArea()
        self.takes_area.setWidgetResizable(True)
        self.takes_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        inner.setObjectName("listbg")          # its own solid background: nothing old shows through
        self.takes_lay = QtWidgets.QVBoxLayout(inner)
        self.takes_lay.setContentsMargins(0, 0, 0, 0)
        self.takes_lay.setSpacing(4)
        self.del_area = DeletedArea()
        self.del_area.restore.connect(self._restore_take)
        self.del_area.empty.connect(self._empty_deleted)
        self.takes_lay.addWidget(self.del_area)
        self.takes_lay.addStretch(1)
        self.takes_area.setWidget(inner)
        lay.addWidget(self.takes_area, 1)
        return c

    def _build_middle(self):
        c = QtWidgets.QWidget()
        c.setMinimumWidth(COL_MIN[1])
        self.mid = c
        lay = QtWidgets.QVBoxLayout(c)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = self._col(10)
        tl = QtWidgets.QVBoxLayout(top)
        tl.setContentsMargins(10, 10, 10, 10)
        tl.setSpacing(10)
        # Shown when the selected plane comes from a movie that isn't the one loaded here
        self.other_box = QtWidgets.QFrame()
        self.other_box.setObjectName("banner")
        ob = QtWidgets.QHBoxLayout(self.other_box)
        ob.setContentsMargins(10, 6, 6, 6)
        ob.setSpacing(8)
        self.other_lbl = ElideLabel("")
        ob.addWidget(self.other_lbl, 1)
        self.other_btn = QtWidgets.QPushButton("Load it")
        self.other_btn.setObjectName("primary")
        self.other_btn.clicked.connect(self._load_other)
        ob.addWidget(self.other_btn)
        self.other_box.setVisible(False)
        tl.addWidget(self.other_box)
        self.view = PlayerView()
        tl.addWidget(self.view, 1)
        tr = QtWidgets.QHBoxLayout()
        tr.setSpacing(6)
        self.prev_take = QtWidgets.QPushButton("Previous take")
        self.prev_take.setToolTip("Previous take ( , )")
        self.prev_take.clicked.connect(lambda: self._step_take(-1))
        tr.addWidget(self.prev_take)
        tr.addStretch(1)
        self.back_b = QtWidgets.QPushButton()
        self.back_b.setIcon(transport_icon("back"))
        self.back_b.setToolTip("Previous frame (Alt+,)")
        self.back_b.clicked.connect(lambda: self._step(-1))
        self.play_b = QtWidgets.QPushButton()
        self.play_b.setIcon(transport_icon("play"))
        self.play_b.setObjectName("play")
        self.play_b.setToolTip("Play (Alt+V)")
        self.play_b.clicked.connect(self._toggle_play)
        self.fwd_b = QtWidgets.QPushButton()
        self.fwd_b.setIcon(transport_icon("fwd"))
        self.fwd_b.setToolTip("Next frame (Alt+.)")
        self.fwd_b.clicked.connect(lambda: self._step(1))
        for b in (self.back_b, self.play_b, self.fwd_b):
            tr.addWidget(b)
        tr.addStretch(1)
        self.hear_seg = Segmented([("shot", "Shot audio"), ("ref", "Ref sound"), ("both", "Both")])
        self.hear_seg.changed.connect(self._hear_changed)
        tr.addWidget(self.hear_seg)
        self.next_take = QtWidgets.QPushButton("Next take")
        self.next_take.setToolTip("Next take ( . )")
        self.next_take.clicked.connect(lambda: self._step_take(1))
        tr.addWidget(self.next_take)
        tl.addLayout(tr)
        lay.addWidget(top, 3)

        bot = self._col(10)
        bl = QtWidgets.QVBoxLayout(bot)
        bl.setContentsMargins(10, 10, 10, 10)
        bl.setSpacing(6)
        self.movie_readout = QtWidgets.QLabel("")      # not shown (text pass)
        self.nav = Navigator()
        self.nav.scrub.connect(self._nav_scrub)
        self.nav.take_clicked.connect(self._pick_take)
        self.nav.hidden_clicked.connect(self._hidden_menu)
        bl.addWidget(self.nav)
        self.bar = SoundBar()
        self.bar.scrub.connect(self._bar_scrub)
        self.bar.scrolled.connect(self._scroll_to)
        self.bar.slip_start.connect(self._slip_start)
        self.bar.slip_drag.connect(self._slip_drag)
        self.bar.edge_drag.connect(self._edge_drag)
        self.bar.drag_done.connect(self._drag_done)
        self.bar.take_clicked.connect(self._pick_take)
        self.bar.zoom.connect(self._zoom)
        self.bar.pan.connect(self._pan_to)
        self.bar.context.connect(self._bar_context)
        self.nav.context.connect(self._nav_context)
        self.view.context.connect(lambda gp: self._bar_context(self.frame, "", gp))
        bl.addWidget(self.bar, 1)
        sr = QtWidgets.QHBoxLayout()
        sr.setSpacing(6)
        self.stat_head = QtWidgets.QLabel("")
        sr.addWidget(self.stat_head)
        self.stat_detail = ElideLabel("")
        self.stat_detail.setObjectName("small")
        sr.addWidget(self.stat_detail, 1)
        self.lineup_b = _small_btn("Line up (F)", "Line the selected take up again and frame it (F). A shows the whole clip.")
        self.lineup_b.clicked.connect(self._frame_take)
        sr.addWidget(self.lineup_b)
        self.reset_slip_b = _small_btn("Reset slip", "Back to where the sound matched")
        self.reset_slip_b.clicked.connect(self._reset_slip)
        sr.addWidget(self.reset_slip_b)
        self.slip_lbl = QtWidgets.QLabel("")
        self.slip_m = _small_btn("\u22121", "Slip one frame earlier (or Ctrl+drag the take)")
        self.slip_p = _small_btn("+1", "Slip one frame later (or Ctrl+drag the take)")
        self.slip_m.clicked.connect(lambda: self._slip_by(-1))
        self.slip_p.clicked.connect(lambda: self._slip_by(1))
        sr.addWidget(self.slip_m)
        sr.addWidget(self.slip_p)
        self.set_in_b = _small_btn("Set In", "In for a new take, at the playhead (I) \u00b7 or right-click in the editor")
        self.set_out_b = _small_btn("Set Out", "Out for a new take, at the playhead (O)")
        self.set_in_b.clicked.connect(lambda: self._set_mark("in"))
        self.set_out_b.clicked.connect(lambda: self._set_mark("out"))
        self.add_manual_b = QtWidgets.QPushButton("Add as take")
        self.add_manual_b.setObjectName("teal")
        self.add_manual_b.clicked.connect(self._add_manual)
        for b in (self.set_in_b, self.set_out_b, self.add_manual_b):
            sr.addWidget(b)
        bl.addLayout(sr)
        lay.addWidget(bot, 2)
        return c

    def _build_right(self):
        c = self._col(COL_MIN[2])
        self.right_col = c
        lay = QtWidgets.QVBoxLayout(c)
        lay.setContentsMargins(8, 12, 8, 8)
        lay.setSpacing(6)
        h = _cap("  Planes, front to back")
        lay.addWidget(h)
        self.rows_area = QtWidgets.QScrollArea()
        self.rows_area.setWidgetResizable(True)
        self.rows_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.row_list = RowList()
        self.row_list.setObjectName("listbg")
        self.row_list.setAttribute(Qt.WA_StyledBackground, True)
        self.row_list.allowed = self._can_reorder
        self.row_list.dropped.connect(self._reorder)
        self.rows_lay = QtWidgets.QVBoxLayout(self.row_list)
        self.rows_lay.setContentsMargins(0, 0, 0, 0)
        self.rows_lay.setSpacing(4)
        self.rows_lay.addStretch(1)
        self.rows_area.setWidget(self.row_list)
        lay.addWidget(self.rows_area, 0)

        box = QtWidgets.QFrame()
        self.ctl_box = box
        box.setObjectName("box")
        self.stack = QtWidgets.QStackedLayout(box)
        # page 0: nothing selected
        p0 = QtWidgets.QWidget()
        l0 = QtWidgets.QVBoxLayout(p0)
        l0.setContentsMargins(12, 12, 12, 12)
        e = QtWidgets.QLabel("")
        e.setWordWrap(True)
        e.setObjectName("cap")
        l0.addWidget(e)
        l0.addStretch(1)
        self.stack.addWidget(p0)
        self.stack.addWidget(self._build_live_page())
        self.stack.addWidget(self._build_pending_page())
        box.setVisible(False)
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(4)
        sa = QtWidgets.QToolButton()
        sa.setIcon(eye_icon(True))
        sa.setToolTip("Show all planes")
        sa.clicked.connect(lambda: self._show_all(True))
        ha = QtWidgets.QToolButton()
        ha.setIcon(eye_icon(False))
        ha.setToolTip("Hide all planes")
        ha.clicked.connect(lambda: self._show_all(False))
        bar.addWidget(sa)
        bar.addWidget(ha)
        self.update_b = QtWidgets.QPushButton("Scene is up to date")
        self.update_b.setObjectName("update")
        self.update_b.clicked.connect(self._update_scene)
        bar.addWidget(self.update_b, 1)
        lay.addLayout(bar)
        self.update_note = QtWidgets.QLabel("")
        self.update_note.setObjectName("small")
        self.update_note.setWordWrap(True)
        self.update_note.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        lay.addWidget(self.update_note)
        lay.addStretch(1)
        return c

    def _fit_rows(self):
        """The list is as tall as its rows (so Update sits right under them) until it fills
        the panel; then the panel limits it and the rows scroll."""
        try:
            # the side columns are never narrower than their cards and rows, so nothing is cut off at the right
            left = max(COL_MIN[0], self.takes_area.widget().minimumSizeHint().width() + 24 +
                       self.takes_area.verticalScrollBar().sizeHint().width(),
                       self.left_col.minimumSizeHint().width())    # wide system fonts need more
            if self.left_col.minimumWidth() != left:
                self.left_col.setMinimumWidth(left)
            need = max(COL_MIN[2], self.row_list.minimumSizeHint().width() + 16 +
                       self.rows_area.verticalScrollBar().sizeHint().width(),
                       self.right_col.minimumSizeHint().width())
            if self.right_col.minimumWidth() != need:
                self.right_col.setMinimumWidth(need)
            content = self.row_list.sizeHint().height() + 4
            used = self.update_b.height() + self.update_note.sizeHint().height() + 60
            room = max(80, self.right_col.height() - used)
            self.rows_area.setMaximumHeight(16777215)
            self.rows_area.setFixedHeight(max(40, min(content, room)))
        except RuntimeError:
            pass

    def _build_live_page(self):
        p = QtWidgets.QWidget()
        l = QtWidgets.QVBoxLayout(p)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(12)
        tr = QtWidgets.QHBoxLayout()
        self.live_name = ElideLabel("")
        self.live_name.setObjectName("monob")
        self.live_sub = ElideLabel("")
        self.live_sub.setObjectName("small")
        tr.addWidget(self.live_name, 1)
        tr.addWidget(self.live_sub, 1)
        l.addLayout(tr)
        self.c_depth = ControlRow("Depth", 0, 1000, [("front", "Front", "Just past the near clip"),
                                                      ("behind", "Behind selected", "Just behind what is selected in Maya"),
                                                      ("back", "Back", "Just before the far clip")])
        self.c_pos = ControlRow("Position", -100, 100, [("left", "Left", "Against the left of the gate"),
                                                        ("centre", "Centre", "Centred"),
                                                        ("right", "Right", "Against the right of the gate")])
        self.c_size = ControlRow("Size", 10, 200)
        self.c_op = ControlRow("Opacity", 0, 100)
        for name, row in (("depth", self.c_depth), ("pos", self.c_pos), ("size", self.c_size), ("opacity", self.c_op)):
            row.slider.sliderPressed.connect(self._open_chunk)
            row.slider.valueChanged.connect(lambda v, n=name: self._ctl_changed(n, v))
            row.slider.sliderReleased.connect(lambda n=name: self._ctl_released(n))
            row.key.clicked.connect(lambda _c=False, n=name: self._ctl_key(n))
            row.prev.clicked.connect(lambda _c=False, n=name: self._ctl_step(n, False))
            row.next.clicked.connect(lambda _c=False, n=name: self._ctl_step(n, True))
            l.addWidget(row)
        self.c_depth.snaps["front"].clicked.connect(lambda: self._snap_depth("front"))
        self.c_depth.snaps["behind"].clicked.connect(lambda: self._snap_depth("behind"))
        self.c_depth.snaps["back"].clicked.connect(lambda: self._snap_depth("back"))
        self.c_pos.snaps["left"].clicked.connect(lambda: self._snap_pos(-100))
        self.c_pos.snaps["centre"].clicked.connect(lambda: self._snap_pos(0))
        self.c_pos.snaps["right"].clicked.connect(lambda: self._snap_pos(100))
        self.free_box = QtWidgets.QWidget()
        fl = QtWidgets.QVBoxLayout(self.free_box)
        fl.setContentsMargins(0, 0, 0, 0)
        fr = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("Snap to camera")
        b1.setToolTip("Puts it back where it sat in the view, facing the camera, at this frame.\n"
                      "Moving camera: snap, key in Maya, next frame, repeat.")
        b1.clicked.connect(lambda: self._snap_free(False))
        # "Snap and key" parked (user, 2026-10-20): key in Maya after snapping. To bring it back:
        # b2 = QtWidgets.QPushButton("Snap and key")
        # b2.setToolTip("Snap, then key translate and rotate")
        # b2.clicked.connect(lambda: self._snap_free(True))
        fr.addWidget(b1)
        # fr.addWidget(b2)
        fl.addLayout(fr)
        self.free_note = QtWidgets.QLabel("")
        self.free_note.setObjectName("small")
        self.free_note.setWordWrap(True)
        self.free_note.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        fl.addWidget(self.free_note)
        l.addWidget(self.free_box)
        self.open_movie_b = QtWidgets.QPushButton("Open this plane's movie")
        self.open_movie_b.clicked.connect(self._open_plane_movie)
        l.addWidget(self.open_movie_b)
        br = QtWidgets.QHBoxLayout()
        self.swap_b = QtWidgets.QPushButton("Swap take")
        self.swap_menu = QtWidgets.QMenu(self.swap_b)
        self.swap_b.setMenu(self.swap_menu)
        self.swap_menu.aboutToShow.connect(self._fill_swap)
        br.addWidget(self.swap_b)
        br.addStretch(1)
        self.remove_b = QtWidgets.QPushButton("Remove")
        self.remove_b.setObjectName("danger")
        self.remove_b.clicked.connect(self._remove_sel)
        br.addWidget(self.remove_b)
        l.addLayout(br)
        l.addStretch(1)
        return p

    def _build_pending_page(self):
        p = QtWidgets.QWidget()
        l = QtWidgets.QVBoxLayout(p)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(10)
        tr = QtWidgets.QHBoxLayout()
        self.pend_name = ElideLabel("")
        self.pend_name.setObjectName("monob")
        nl = QtWidgets.QLabel("not in the scene yet")
        nl.setToolTip("Update scene puts it in. Camera / Free / size: in its row above.")
        nl.setStyleSheet("color:%s" % ORANGE_TXT)
        tr.addWidget(self.pend_name, 1)
        tr.addWidget(nl)
        l.addLayout(tr)
        self.fs_seg = None
        self.fs_note = None
        self.wav_cb = None
        l.addStretch(1)
        return p

    def _shortcuts(self):
        def sc(keys, fn):
            s = QtGui.QShortcut(QtGui.QKeySequence(keys), self) if hasattr(QtGui, "QShortcut") else QtWidgets.QShortcut(QtGui.QKeySequence(keys), self)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(fn)
        sc("Alt+,", lambda: self._step(-1))
        sc("Alt+.", lambda: self._step(1))
        sc("Alt+V", self._toggle_play)
        sc(",", lambda: self._step_take(-1))
        sc(".", lambda: self._step_take(1))
        sc("Del", lambda: self._trash(self.sel_uid))
        sc("I", lambda: self._set_mark("in"))
        sc("O", lambda: self._set_mark("out"))
        sc("Esc", lambda: getattr(self, "_help_panel", None) is not None and self._help_panel.hide())
        sc("F", self._frame_take)
        sc("A", self._frame_all)
        sc("Ctrl+Z", self._undo_take)
        sc("Shift+Z", self._redo_take)
        sc("Ctrl+Shift+Z", self._redo_take)

    # ================================================================ sizing
    def showEvent(self, e):
        super(RefWindow, self).showEvent(e)
        QtCore.QTimer.singleShot(0, self._fix_min_size)

    def _fix_min_size(self):
        """Window minimum = what the columns need (plus dividers and margins), never a typed number."""
        for i in range(self.split.count()):
            col = self.split.widget(i)
            need = max(col.minimumWidth(), col.minimumSizeHint().width())
            if col.minimumWidth() < need:
                col.setMinimumWidth(need)
        m = self.layout().totalMinimumSize()
        self.setMinimumSize(m)
        if self.width() < m.width() or self.height() < m.height():
            self.resize(max(self.width(), m.width()), max(self.height(), m.height()))

    def check_layout(self):
        """Test helper: at the minimum size, with each divider at both extremes, no column is squeezed."""
        report = []
        self._fix_min_size()
        self.resize(self.minimumSize())
        QtWidgets.QApplication.processEvents()
        for handle in (1, 2):
            for to in (0, 100000):
                self.split.moveSplitter(to, handle)
                QtWidgets.QApplication.processEvents()
                for i in range(3):
                    w = self.split.widget(i)
                    need = max(w.minimumWidth(), w.minimumSizeHint().width())
                    cards = self.takes_area.widget()
                    if i == 0 and cards.minimumSizeHint().width() > self.takes_area.viewport().width():
                        report.append("take cards are cut off: need %d, have %d" % (
                            cards.minimumSizeHint().width(), self.takes_area.viewport().width()))
                    if i == 2 and self.row_list.minimumSizeHint().width() > self.rows_area.viewport().width():
                        report.append("plane rows are cut off: need %d, have %d" % (
                            self.row_list.minimumSizeHint().width(), self.rows_area.viewport().width()))
                    if w.width() < need:
                        report.append("column %d is %d wide but needs %d (divider %d at %d)" % (i, w.width(), need, handle, to))
        return report or ["ok: minimum %dx%d" % (self.minimumWidth(), self.minimumHeight())]

    def resizeEvent(self, e):
        super(RefWindow, self).resizeEvent(e)
        QtCore.QTimer.singleShot(0, self._fit_rows)
        narrow = self.mid.width() < 620
        self.prev_take.setText("\u2039" if narrow else "Previous take")
        self.next_take.setText("\u203a" if narrow else "Next take")

    def eventFilter(self, obj, e):
        if e.type() == QtCore.QEvent.MouseButtonDblClick and isinstance(obj, QtWidgets.QSplitterHandle):
            self._default_split()
            return True
        return super(RefWindow, self).eventFilter(obj, e)

    def _default_split(self):
        total = sum(self.split.sizes())
        self.split.setSizes([300, max(COL_MIN[1], total - 300 - 340), 340])

    def _restore_geometry(self):
        g = _ov_get("refTool_geom")
        if g:
            self.setGeometry(*g)
        else:
            self.resize(1440, 900)
        s = _ov_get("refTool_split")
        if s:
            self.split.setSizes(s)
        else:
            self._default_split()

    def closeEvent(self, e):
        """Closing hides the window and stops its work; show() brings the same window back."""
        try:
            self._timer.stop()
        except Exception:
            pass
        self._stop()
        self.player.stop()
        self._kill_jobs()
        try:
            self.sess.save_state()
        except Exception:
            pass
        try:
            g = self.geometry()
            _ov_set("refTool_geom", [g.x(), g.y(), g.width(), g.height()])
            _ov_set("refTool_split", self.split.sizes())
        except Exception:
            pass
        super(RefWindow, self).closeEvent(e)

    def reopen(self):
        """Back from a close: watch Maya again and redraw from the scene as it is now."""
        self._install_jobs()
        self._timer.start(40)
        self._fill_sounds()
        self._refresh_planes()
        self._refresh_takes()
        self._refresh_middle()

    def park(self):
        """Before a reinstall: stop everything and hide, so the old copy stays quiet."""
        try:
            self.sess.save_state()
        except Exception:
            pass
        try:
            self._timer.stop()
            self._stop()
            self.player.stop()
            self._kill_jobs()
            self.hide()
        except RuntimeError:
            pass

    # ================================================================ maya jobs
    def _install_jobs(self):
        self._jobs = []
        try:
            self._jobs.append(cmds.scriptJob(event=["timeChanged", self._on_time]))
            self._jobs.append(cmds.scriptJob(event=["SelectionChanged", self._on_selection]))
            self._jobs.append(cmds.scriptJob(event=["Undo", self._on_undo]))
            self._jobs.append(cmds.scriptJob(event=["Redo", self._on_undo]))
            self._jobs.append(cmds.scriptJob(event=["NewSceneOpened", self._on_new_scene]))
            self._jobs.append(cmds.scriptJob(event=["SceneOpened", self._on_new_scene]))
        except Exception:
            pass
        self._install_callbacks()

    def _install_callbacks(self):
        self._cbs = []
        try:
            import maya.api.OpenMaya as om
            self._cbs.append(om.MDGMessage.addNodeRemovedCallback(self._node_changed, "imagePlane"))
            self._cbs.append(om.MDGMessage.addNodeAddedCallback(self._node_changed, "imagePlane"))
        except Exception:
            pass

    def _node_changed(self, *args):
        if getattr(self, "_refresh_pending", False) or self._update is not None:
            return
        self._refresh_pending = True

        def go():
            self._refresh_pending = False
            if self._alive() and self._update is None:
                self._refresh_planes()
        QtCore.QTimer.singleShot(60, go)

    def _kill_jobs(self):
        try:
            import maya.api.OpenMaya as om
            for c in getattr(self, "_cbs", []):
                om.MMessage.removeCallback(c)
        except Exception:
            pass
        self._cbs = []
        for j in self._jobs:
            try:
                if cmds.scriptJob(exists=j):
                    cmds.scriptJob(kill=j, force=True)
            except Exception:
                pass
        self._jobs = []

    def _alive(self):
        try:
            return self.isVisible()
        except RuntimeError:
            return False

    def _on_time(self):
        if not self._alive():
            return
        self.kstate = {k: v for k, v in self.kstate.items() if v != "changed"}
        self._refresh_controls()

    def _on_selection(self):
        if not self._alive():
            return
        sel = cmds.ls(selection=True, long=True) or []
        for s in sel:
            shp = scene._shape(s)
            for it in self.sess.planes:
                if it.shape and (it.shape == shp or it.shape.split("|")[-1] == shp.split("|")[-1]):
                    if it.uid != self.sel_uid:
                        self._select_plane(it.uid, from_maya=True)
                    return

    def _on_undo(self):
        if self._alive():
            QtCore.QTimer.singleShot(0, self._refresh_planes)

    def _on_new_scene(self):
        if not self._alive():
            return
        self.sess.untitled_clips = []
        self.sess.untitled_hidden = []
        self.sess.planes = []
        self.sel_uid = None
        self._fill_sounds()
        self._refresh_planes()

    # ================================================================ movie + sound
    def _open_movie(self):
        start = _ov_get("refTool_dir", os.path.expanduser("~"))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open a reference movie", start,
                                                        "Movies (*.mov *.mp4 *.m4v *.avi *.mkv *.webm *.mts);;All files (*)")
        if path:
            _ov_set("refTool_dir", os.path.dirname(path))
            self._load(path)

    def _load(self, path, sound=None):
        self.player.stop()
        self.playing = False
        self._pre = None
        self._remember_clip(path)
        self.sess.load(path, sound if sound is not None else self._current_sound())
        self._loaded_movie = path
        self.sel_tid = None
        self.mode = "gap"
        self.load_bar.setVisible(True)
        self._refresh_takes()

    def _fill_sounds(self):
        self.sound_box.blockSignals(True)
        self.sound_box.clear()
        self._sounds = scene.shot_sounds(self.sess.s.get("audio_name_prefer", []))
        for s in self._sounds:
            self.sound_box.addItem(s["node"], s)
        cur = self.sess.sound
        if cur and cur.get("kind") == "file":
            self.sound_box.addItem(os.path.basename(cur["file"]), dict(cur))
        self.sound_box.addItem("Another sound file\u2026", None)
        idx = 0
        if cur:
            for i in range(self.sound_box.count()):
                d = self.sound_box.itemData(i)
                if d and d.get("file") == cur.get("file"):
                    idx = i
        self.sound_box.setCurrentIndex(idx)
        self.sound_box.blockSignals(False)
        self._show_start()

    def _current_sound(self):
        d = self.sound_box.currentData()
        if not d:
            return None
        if d.get("kind") == "file":
            return dict(d)
        out = {"kind": "node", "node": d["node"], "file": d["file"], "start": d["start"]}
        if d.get("trim"):
            out["trim"] = list(d["trim"])
        return out

    def _show_start(self):
        d = self.sound_box.currentData()
        is_file = bool(d and d.get("kind") == "file")
        self.start_lbl.setVisible(is_file)
        self.start_spin.setVisible(is_file)
        if is_file:
            self.start_spin.setValue(int(round(d.get("start", 1))))

    def _sound_picked(self, i):
        d = self.sound_box.itemData(i)
        if d is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Pick the shot's sound", _ov_get("refTool_dir", ""),
                                                            "Sound or movie (*.wav *.aif *.aiff *.mp3 *.m4a *.mp4 *.mov);;All files (*)")
            if not path:
                self._fill_sounds()
                return
            d = {"kind": "file", "file": path, "start": scene.playback_range()[0]}
            self.sess.sound = d
            self._fill_sounds()
        self._show_start()
        if self._loaded_movie:
            self._load(self._loaded_movie, self._current_sound())

    def _sound_start_changed(self):
        d = self.sound_box.currentData()
        if d and d.get("kind") == "file" and int(d.get("start", 0)) != self.start_spin.value():
            d = dict(d)
            d["start"] = self.start_spin.value()
            self.sound_box.setItemData(self.sound_box.currentIndex(), d)
            self.sess.sound = d
            if self._loaded_movie:
                self._load(self._loaded_movie, d)

    # ================================================================ ticking
    def _tick(self):
        s = self.sess
        if s.status != self._last_status or s.status == "loading":
            self.load_msg.setText(s.message)
            self.load_bar.setVisible(s.status == "loading" or (s.proxy_job is not None and not s.proxy_job.done))
            self._last_status = s.status
        if s.status in ("ready", "error") and getattr(self, "_shown_load", None) != s.load_id:
            self._shown_load = s.load_id
            self.load_msg.setText(s.message)
            self.load_msg.setStyleSheet("color: #f39a3c;" if s.message else "")
            self._refresh_planes()          # rows show which clip each plane is from
            fl = getattr(self, "_after_load_flash", None)
            if fl and s.status == "ready":
                self._after_load_flash = None
                pass
            self._home()
            self._refresh_takes()
            self._refresh_middle()
            if self._after_load_uid and s.status == "ready":
                uid, self._after_load_uid = self._after_load_uid, None
                if self._item(uid) is not None:
                    self._select_plane(uid)
        if s.proxy_job is not None:
            pr = s.proxy_progress
            self.load_bar.setValue(int(pr * 100))
            if not s.proxy_job.done:
                self.load_bar.setVisible(True)
                self.view.note = "Making preview frames\u2026 %d%%" % int(pr * 100)
                if int(pr * 100) % 10 == 0:
                    self._refresh_thumbs()
                self._refresh_picture()
            elif getattr(self, "_proxy_was_running", False):
                self.load_bar.setVisible(False)
                self._refresh_thumbs()
                self._refresh_picture()
            self._proxy_was_running = not s.proxy_job.done
        if self._update is not None:
            self.update_b.setText("Exporting images\u2026 %d%%" % int(self._update.progress() * 100))
            if self._update.done():
                up, self._update = self._update, None
                msg = up.finish()
                errs = getattr(up, "errors", [])
                self.update_note.setText("\n".join(errs) if errs else "")
                if errs:
                    self.update_note.setStyleSheet("color: #f39a3c;")
                else:
                    self.update_note.setStyleSheet("")
                self._refresh_planes()
                self._refresh_takes()
        if self.playing:
            self._play_tick()
        self._tick_n += 1
        if self._tick_n % 25 == 0 and s.status == "ready" and s.movie:
            snap = s.snapshot()
            if snap != self._saved_snap:
                self._saved_snap = snap
                s.save_state()

    # ================================================================ takes
    def _take(self):
        return self.sess.take(self.sel_tid) if self.sel_tid else None

    def _run_menu(self, m, gpos):
        """Show a right-click / dropdown menu, then let Qt delete it (menus made per click
        would otherwise pile up under the window)."""
        try:
            m.exec(gpos) if hasattr(m, "exec") else m.exec_(gpos)
        finally:
            try:
                m.deleteLater()
            except RuntimeError:
                pass

    def _drop_widget(self, w):
        """Remove a card or row: hide it and let Qt delete it once (never setParent(None)
        first: on PySide2 that double ownership can crash Maya later, in garbage collection)."""
        try:
            w.hide()
            w.deleteLater()
        except RuntimeError:
            pass

    def _refresh_takes(self):
        """Cards are kept and updated in place; only takes that came or went add or remove one."""
        s = self.sess
        info = s.movie or {}
        self._refresh_clip_btn()
        n_auto = len([t for t in s.takes if not t.manual])
        n_man = len(s.takes) - n_auto
        self.takes_count.setText(("%d found" % n_auto) + (", %d by hand" % n_man if n_man else ""))
        want = [t.id for t in s.takes]
        clip = _norm(info.get("path") or "")
        if clip != self._cards_clip:        # another clip: its Take 6 is not this clip's Take 6
            want_old, self._cards_clip = [], clip
        else:
            want_old = want
        for tid in [k for k in self._cards if k not in want_old]:
            c = self._cards.pop(tid)
            self.takes_lay.removeWidget(c)
            self._drop_widget(c)
        for i, t in enumerate(s.takes):
            c = self._cards.get(t.id)
            if c is None:
                c = TakeCard(t)
                c.picked.connect(self._pick_take)
                c.add.connect(self._add_plane)
                c.hide_take.connect(self._hide_take)
                c.delete.connect(self._delete_take)
                self._cards[t.id] = c
                self.takes_lay.insertWidget(i, c)
            elif self.takes_lay.indexOf(c) != i:        # only a card whose place changed is moved
                self.takes_lay.removeWidget(c)
                self.takes_lay.insertWidget(i, c)
            c.set_hidden_mode(t.id in s.hidden, can_hide=not self._added_label(t.id))
        self.del_area.set_takes(s.deleted)
        self.listen_b.setEnabled(s.matcher is not None)
        self.whole_b.setVisible(bool(s.movie) and s.status == "ready" and not any(not t.manual for t in s.takes))
        if info:
            self.clip_btn.setToolTip("%s\n%.0f s at %.3g fps, shown at 24 fps (%d frames), %dx%d\nClick to switch clips" % (
                info["path"], info["duration"], info["fps"], info["frames24"], info["width"], info["height"]))
        self._style_cards()
        self._refresh_thumbs()
        self.takes_area.viewport().update()
        QtCore.QTimer.singleShot(0, self._fit_rows)

    def check_cards(self):
        """Test helper: the cards on screen are exactly this clip's takes, in order, not overlapping."""
        QtWidgets.QApplication.processEvents()
        inner = self.takes_area.widget()
        seen = sorted([w for w in inner.findChildren(TakeCard) if not w.isHidden()], key=lambda w: w.y())
        want = [t.id for t in self.sess.takes]
        out = []
        if [w.tid for w in seen] != want:
            out.append("cards on screen %s, takes %s" % ([w.tid for w in seen], want))
        for a, b in zip(seen, seen[1:]):
            if a.geometry().intersects(b.geometry()):
                out.append("cards %s and %s overlap" % (a.tid, b.tid))
        return out

    def _show_all_takes(self, show):
        s = self.sess
        self._remember("Show all" if show else "Hide all")
        for t in s.takes:
            if show:
                s.set_hidden(t.id, False)
            elif not self._added_label(t.id):
                s.set_hidden(t.id, True)
        if s.hidden and self.sel_tid in s.hidden:
            vis = [t.id for t in s.takes if t.id not in s.hidden]
            self.sel_tid = vis[0] if vis else self.sel_tid
        self._refresh_takes()
        self._refresh_middle()

    def _hide_take(self, tid):
        s = self.sess
        hide = tid not in s.hidden
        if hide and self._added_label(tid):
            return
        t = s.take(tid)
        self._remember(("hide " if hide else "show ") + (t.label() if t else tid))
        s.set_hidden(tid, hide)
        if hide and self.sel_tid == tid:
            vis = [t.id for t in s.takes if t.id not in s.hidden]
            self.sel_tid = vis[0] if vis else None
        self._refresh_takes()
        self._refresh_middle()

    def _added_label(self, tid):
        path = (self.sess.movie or {}).get("path")
        for p in self.sess.planes:
            if p.take_id == tid and p.state != "remove" and _same_file(p.movie or p.meta.get("movie") or "", path or ""):
                return "Added" if p.state == "new" else "In scene"
        return None

    def _plane_of(self, tid):
        path = (self.sess.movie or {}).get("path")
        for p in self.sess.planes:
            if p.take_id == tid and p.state != "remove" and _same_file(p.movie or p.meta.get("movie") or "", path or ""):
                return p
        return None

    def _size_options(self, it):
        """[(key, label)] that make sense for this plane's clip: only sizes that differ."""
        info = self.sess.movie or {}
        mv = (it.movie or (it.meta or {}).get("movie")) if it is not None else info.get("path")
        h = info.get("height", 0) if (not mv or _same_file(mv, info.get("path", ""))) else \
            int((it.meta or {}).get("src_h", 0) or 0)
        if not h:
            return [("actual", "Actual"), ("1080", "1080"), ("540", "540")]
        if h > 1080:
            cls = "4K" if h >= 2000 else ("2K" if 1400 <= h < 1600 else str(h))
            return [("actual", "Actual (%s)" % cls), ("1080", "1080"), ("540", "540")]
        if h > 540:
            return [("actual", "%d (actual)" % h), ("540", "540")]
        return [("actual", "%d (actual)" % h)]

    def _size_label(self, it):
        opts = dict(self._size_options(it))
        k = it.size_choice if it.size_choice in opts else "actual"
        lab = opts.get(k, k)
        return lab.split(" ")[0] if lab[0].isdigit() else lab

    def _plane_size(self, uid, k):
        it = self._item(uid)
        if not it or it.size_choice == k:
            return
        self._remember("size of " + it.name)
        it.size_choice = k
        self.sess.s["frame_size"] = k
        try:
            settings.save(dict(self.sess.s))
        except Exception:
            pass
        if it.state == "live":
            it.state = "changed"
        self.sel_uid = uid
        self._refresh_planes()
        self._style_cards()

    def _style_cards(self):
        for tid, c in self._cards.items():
            t = self.sess.take(tid)
            if t:
                c.set_take(t, selected=(tid == self.sel_tid), added=self._added_label(tid))
                p = self._plane_of(tid)
                c.set_chips(((p.new_setup or (p.kind, p.camera))[0], self._size_label(p)) if p is not None else None)

    def _refresh_thumbs(self):
        s = self.sess
        for tid, c in self._cards.items():
            t = s.take(tid)
            if not t:
                continue
            p = s.proxy_frame(t.movie_frame(max(t.first, s.sound_start) + 24))
            if p:
                c.thumb.pix = QtGui.QPixmap(p)
                c.thumb.update()

    def _pick_take(self, tid):
        if tid in self.sess.hidden:
            return                      # hidden takes are switched off; the eye (or the bar) brings them back
        self._stop()
        t = self.sess.take(tid)
        if not t:
            return
        if self._other:
            self._set_other(None)
        self._line_up(t)
        self._style_cards()
        self._refresh_middle()

    def _step_take(self, d):
        ts = [t for t in self.sess.takes if t.id not in self.sess.hidden]
        if not ts:
            return
        ids = [t.id for t in ts]
        i = ids.index(self.sel_tid) if self.sel_tid in ids else -1
        self._pick_take(ids[(i + d) % len(ids)])

    def _add_plane(self, tid):
        t = self.sess.take(tid)
        if not t or self._added_label(tid):
            return
        self._remember("add " + t.label())
        info = self.sess.movie or {}
        size = self.sess.s.get("frame_size", "1080")
        cam = self.last_camera if self.last_camera and cmds.objExists(self.last_camera) else scene.default_camera()
        opts = [k for k, _ in self._size_options(None)]
        if size not in opts:
            size = opts[-1] if size == "1080" else opts[0]
        it = ses.PlaneItem(tid, self.last_kind, state="new", camera=cam, size_choice=size, wav=True)
        it.take = t
        it.movie = info.get("path")
        self.sess.planes.append(it)
        self.sel_uid = it.uid
        self._refresh_planes()
        self._style_cards()

    # ================================================================ middle
    # ================================================================ middle: the editor
    # The ruler is in shot frames. The ref clip sits over it with movie frame f + off under
    # shot frame f; a take is "lined up" when off == its base - slip. Middle-drag changes
    # off (scroll), a slip changes the take (and off follows, so its box stays put).
    def _lined(self, t=None):
        t = t or self._take()
        return bool(t is not None and t.id not in self.sess.hidden and self.off == t.base - t.slip)

    def _line_up(self, t, frame_view=True):
        self.sel_tid = t.id
        self.off = t.base - t.slip
        if frame_view:
            self.va, self.vn = t.first - 24, t.length + 48
            self.frame = min(max(self.sess.sound_start, t.first), t.last)
        self.g_in = self.g_out = None

    def _home(self):
        """After a load: the first visible take lined up, or the clip's start on the shot's sound start."""
        s = self.sess
        vis = [t for t in s.takes if t.id not in s.hidden]
        if vis:
            t = vis[0] if (self.sel_tid is None or s.take(self.sel_tid) is None or self.sel_tid in s.hidden) \
                else s.take(self.sel_tid)
            self._line_up(t)
            return
        self.sel_tid = None
        st = s.sound_start
        self.off = -st
        n = (s.movie or {}).get("frames24", 200)
        self.va, self.vn = st - 24, min(max(120, n + 48), 600)
        self.frame = st
        self.g_in = self.g_out = None

    def _ref_val(self, m):
        pk = self.sess.ref_peaks
        return float(pk[m]) if (pk is not None and 0 <= m < len(pk)) else 0.0

    def _shot_val(self, f):
        pk = self.sess.shot_peaks
        if pk is None:
            return 0.0
        i = f - self.sess.sound_start
        return float(pk[i]) if 0 <= i < len(pk) else 0.0

    def _thumb(self, m):
        return self.sess.proxy_frame(m) if 0 <= m < (self.sess.movie or {}).get("frames24", 0) else None

    def _refresh_middle(self):
        s = self.sess
        t = self._take()
        lined = self._lined(t)
        self.mode = "take" if lined else "gap"
        total = (s.movie or {}).get("frames24", 1)
        self.nav.total = max(1, total)
        self.nav.regions = [(tt.movie_first, tt.movie_last, TEAL if tt.manual else PLUM, tt.id,
                             tt.id in s.hidden, bool(t is not None and tt.id == t.id)) for tt in s.takes]
        self.nav.view = (self.va + self.off, self.va + self.vn + self.off)
        self.nav.head = self.frame + self.off
        self.nav.update()
        b = self.bar
        b.ref_val = self._ref_val
        b.shot_val = self._shot_val
        b.thumb = self._thumb
        info = s.movie or {}
        b.aspect = (info.get("width", 16) / float(info.get("height", 9) or 9)) if info else 16 / 9.0
        b.silent = bool(info) and not info.get("has_audio", True)
        b.off = self.off
        b.head = self.frame
        b.mark_in, b.mark_out = self.g_in, self.g_out
        boxes = []
        for tt in s.takes:
            if tt.id in s.hidden:
                continue
            boxes.append(dict(tid=tt.id, f0=tt.movie_first - self.off, f1=tt.movie_last - self.off,
                              color=TEAL if tt.manual else PLUM, lined=self.off == tt.base - tt.slip,
                              sel=bool(t is not None and tt.id == t.id), slip=tt.slip))
        b.boxes = boxes
        b.set_view(self.va, self.vn)
        # status row: a few words, the rest is on screen
        can = self.g_in is not None and self.g_out is not None and self.g_out > self.g_in
        if self.g_in is not None:
            head, col = "New take", TEAL_TXT
            det = ("In %d, Out %d  (%d fr)" % (self.g_in, self.g_out, self.g_out - self.g_in + 1)) if can else \
                ("In %d · now Set Out" % self.g_in)
        elif lined:
            head, col = t.label(), GREEN
            det = "%d fr" % t.length + ("  ·  slip %+d" % t.slip if t.slip else "")
        elif t is not None and t.id not in s.hidden:
            head, col = t.label(), ORANGE_TXT
            det = "%d fr off" % abs(self.off - (t.base - t.slip))
        else:
            head, col, det = "", TEXT2, ""
        self.stat_head.setText(("● " + head) if head else "")
        self.stat_head.setStyleSheet("color:%s;font-weight:600" % col)
        self.stat_detail.setText(det)
        self.reset_slip_b.setVisible(lined and bool(t.slip))
        self.lineup_b.setVisible(t is not None and t.id not in s.hidden and not lined)
        for w in (self.slip_m, self.slip_p):
            w.setVisible(lined)
        self.add_manual_b.setVisible(can)
        if can:
            self.add_manual_b.setText("Add as take " + tk.manual_name(s.takes + s.deleted, self.g_in + self.off))
        self._refresh_picture()

    def _refresh_picture(self):
        s = self.sess
        t = self._take()
        m = self.frame + self.off
        self.view.big = str(self.frame)
        self.view.small = "movie %d" % m
        self.view.title = t.label() if self._lined(t) else ""
        total = (s.movie or {}).get("frames24", 0)
        self.view.note = "" if s.movie else "Open a reference clip to start."
        if s.movie is not None and not (0 <= m < total):
            self.view.note = "Before the clip starts" if m < 0 else "After the clip ends"
        p = s.proxy_frame(m) if 0 <= m < total else None
        self.view.set_image(p)
        self.view.update()

    def _nav_scrub(self, m):
        """Browse from the whole-movie bar: that movie frame slides under the playhead."""
        self._stop()
        self.off = int(m) - self.frame
        self._keep_head_in_view()
        self._refresh_middle()
        self._scrub_sound()

    def _scroll_to(self, off):
        self._stop()
        self.off = int(off)
        self._refresh_middle()
        self._scrub_sound()

    def _keep_head_in_view(self):
        if not (self.va <= self.frame < self.va + self.vn):
            self.va = self.frame - self.vn // 2

    def _bar_scrub(self, f):
        self._stop()
        self.frame = int(f)
        self._refresh_middle()
        self._scrub_sound()

    def _zoom(self, factor, anchor):
        total = (self.sess.movie or {}).get("frames24", 200)
        n = int(round(self.vn * factor))
        n = max(24, min(max(total + 48, 300) * 2, n))
        if n == self.vn:
            return
        self.va = int(round(anchor - (anchor - self.va) * n / float(self.vn)))
        self.vn = n
        self._refresh_middle()

    def _pan_to(self, a):
        self.va = int(a)
        self._refresh_middle()

    def _frame_take(self):
        t = self._take()
        if t is not None and t.id not in self.sess.hidden:
            self._line_up(t)
            self._style_cards()
            self._refresh_middle()

    def _frame_all(self):
        total = (self.sess.movie or {}).get("frames24", 0)
        if total:
            self.va, self.vn = -self.off - 12, total + 24
            self._refresh_middle()

    def _scrub_sound(self, f=None):
        """One frame of sound at the playhead (or the given shot frame), Maya-style."""
        if self.playing or self.sess.movie is None:
            return
        f = self.frame if f is None else f
        key = (f, self.off, self.hear)
        if key == getattr(self, "_last_scrub", None):
            return
        self._last_scrub = key
        try:
            self.player.scrub(self.sess.mix_off(self.off, f, f, self.hear))
        except Exception:
            pass

    def _step(self, d):
        self._stop()
        self.frame += d
        self._keep_head_in_view()
        self._refresh_middle()
        self._scrub_sound()

    def _slip_start(self, tid):
        t = self.sess.take(tid)
        if t is None or self._blocked():
            return
        if self.sel_tid != tid or not self._lined(t):
            self._line_up(t, frame_view=False)
            self._style_cards()
        self._pre = ("slip " + t.label(), self._full_snapshot())
        self._slip_base = t.slip
        self._refresh_middle()

    def _slip_drag(self, df):
        t = self._take()
        if not t or self._other or not hasattr(self, "_slip_base"):
            return
        new = self._slip_base + df
        if t.slip != new:
            t.slip = new
            self.off = t.base - t.slip              # its box stays, the clip slides inside it
            self._mark_changed(t)
            self._refresh_middle()
        self.bar.readout = "slip %+d" % t.slip
        self.bar.update()
        self._scrub_sound()

    def _edge_drag(self, tid, which, df):
        t = self.sess.take(tid)
        if t is None or self._blocked():
            return
        if self._pre is None or getattr(self, "_edge0", None) is None:
            self._pre = ("trim " + t.label(), self._full_snapshot())
            self._edge0 = (t.first, t.last)
        f0, l0 = self._edge0
        if which == "in":
            t.first = min(f0 + df, t.last - 1)
            fr = t.first
        else:
            t.last = max(l0 + df, t.first + 1)
            fr = t.last
        self._mark_changed(t)
        self.bar.readout = "%s %d" % ("In" if which == "in" else "Out", fr)
        self._refresh_middle()
        self._scrub_sound(fr)

    def _drag_done(self):
        for a in ("_slip_base", "_edge0"):
            if hasattr(self, a):
                delattr(self, a)
        if self._pre is not None:
            label, snap = self._pre
            self._pre = None
            if snap != self._full_snapshot():
                self._push_undo(label, snap)
        self._refresh_takes()
        self._refresh_planes()

    def _slip_by(self, d):
        t = self._take()
        if not t or not self._lined(t) or self._blocked():
            return
        self._remember("slip " + t.label())
        t.slip += d
        self.off = t.base - t.slip
        self._mark_changed(t)
        self._refresh_middle()
        self._refresh_planes()
        self._scrub_sound()

    def _reset_slip(self):
        t = self._take()
        if t and t.slip and not self._blocked():
            self._remember("reset slip")
            t.slip = 0
            self.off = t.base
            self._mark_changed(t)
            self._refresh_middle()
            self._refresh_planes()

    def _set_mark(self, which, f=None):
        """In / Out for a NEW take, anywhere (between takes or across them)."""
        f = self.frame if f is None else int(f)
        if which == "in":
            self.g_in = f
            if self.g_out is not None and self.g_out <= f:
                self.g_out = None
        else:
            if self.g_in is None or f <= self.g_in:
                self._flash("Set In first, then Out after it.")
                return
            self.g_out = f
        self._refresh_middle()

    def _clear_marks(self):
        self.g_in = self.g_out = None
        self._refresh_middle()

    def _add_manual(self):
        if self.g_in is None or self.g_out is None or self.g_out <= self.g_in:
            return
        self._remember("make a take")
        t = self.sess.add_manual_at(self.off, self.g_in, self.g_out)
        self.g_in = self.g_out = None
        self.sel_tid = t.id
        self._refresh_takes()
        self._style_cards()
        self._refresh_middle()

    def _whole_clip(self):
        self._remember("whole clip as a take")
        t = self.sess.whole_clip_take()
        if t is not None:
            self._refresh_takes()
            self._pick_take(t.id)

    def _bar_context(self, f, tid, gpos):
        s = self.sess
        if s.movie is None:
            return
        m = QtWidgets.QMenu(self)
        m.addAction("Set In here (%d)" % f, lambda: self._set_mark("in", f))
        m.addAction("Set Out here (%d)" % f, lambda: self._set_mark("out", f)).setEnabled(
            self.g_in is not None and f > self.g_in)
        can = self.g_in is not None and self.g_out is not None and self.g_out > self.g_in
        if can or self.g_in is not None:
            m.addSeparator()
            if can:
                m.addAction("Add as take " + tk.manual_name(s.takes + s.deleted, self.g_in + self.off), self._add_manual)
            m.addAction("Clear In / Out", self._clear_marks)
        t = s.take(tid) if tid else None
        if t is not None:
            m.addSeparator()
            if self._lined(t) and t.slip:
                m.addAction("Reset slip of %s (%+d)" % (t.label(), t.slip), self._reset_slip)
            self._take_menu_items(m, t)
        self._run_menu(m, gpos)

    def _take_menu_items(self, m, t):
        ins = bool(self._added_label(t.id))
        if t.id in self.sess.hidden:
            m.addAction("Show %s" % t.label(), lambda tid=t.id: self._hide_take(tid))
        else:
            a = m.addAction("Hide %s" % t.label(), lambda tid=t.id: self._hide_take(tid))
            a.setEnabled(not ins)
        a = m.addAction("Delete %s" % t.label(), lambda tid=t.id: self._delete_take(tid))
        a.setEnabled(not ins)
        if ins:
            m.addAction("(in the scene: remove its plane first)").setEnabled(False)

    def _nav_context(self, mframe, gpos):
        s = self.sess
        hit = None
        for tt in s.takes:
            if tt.movie_first <= mframe <= tt.movie_last:
                hit = tt
                if tt.id not in s.hidden:
                    break
        if hit is None:
            return
        m = QtWidgets.QMenu(self)
        self._take_menu_items(m, hit)
        self._run_menu(m, gpos)

    def _mark_changed(self, t):
        path = (self.sess.movie or {}).get("path")
        for p in self.sess.planes:
            if p.state == "live" and p.take_id == t.id and p.meta.get("movie") == path:
                p.state = "changed"
                p.take = t
                self._refresh_planes()

    # ================================================================ playback
    def _hear_changed(self, k):
        self.hear = k
        if self.playing:
            self._stop()
            self._toggle_play()

    def _toggle_play(self):
        if self.playing:
            self._stop()
            return
        s = self.sess
        if s.movie is None:
            return
        t = self._take()
        if self._lined(t):
            if not (t.first <= self.frame < t.last):
                self.frame = t.first
            self.play_from = (self.frame, t.last, True)
        else:
            end = max(self.frame + 1, self.va + self.vn - 1)
            self.play_from = (self.frame, end, False)
        f0, f1, _ = self.play_from
        buf = s.mix_off(self.off, f0, f1, self.hear)
        ok = self.player.play(buf)
        if not ok and self.player.reason:
            self._flash(self.player.reason)
        self.playing = True
        self.play_b.setIcon(transport_icon("pause", "#1d1d1d"))
        self.play_b.setProperty("on", True)
        repolish(self.play_b)

    def _stop(self):
        if not self.playing:
            return
        self.player.stop()
        self.playing = False
        self.play_b.setIcon(transport_icon("play"))
        self.play_b.setProperty("on", False)
        repolish(self.play_b)

    def _play_tick(self):
        f0, f1, loop = self.play_from
        f = f0 + int(self.player.elapsed() * FPS)
        if f > f1:
            t = self._take()
            if loop and t is not None:
                self.frame = t.first
                self._stop()
                self._toggle_play()
                return
            self._stop()
            return
        self.frame = f
        self._refresh_middle()

    # ================================================================ planes
    def _refresh_planes(self):
        ap.refresh(self.sess)
        items = sorted(self.sess.planes, key=ap.depth_of)
        want = [it.uid for it in items]
        self.rows_lay.removeWidget(self.ctl_box)      # _place_controls puts it back under its row
        for uid in [k for k in self._rows if k not in want]:
            r = self._rows.pop(uid)
            self.rows_lay.removeWidget(r)
            self._drop_widget(r)
        for i, it in enumerate(items):
            r = self._rows.get(it.uid)
            if r is None:
                r = PlaneRow(it.uid, scene.camera_groups)
                r.selected.connect(self._select_plane)
                r.switch.connect(self._switch_to_plane)
                r.eye.connect(self._toggle_eye)
                r.setup.connect(self._plane_setup)
                r.size_picked.connect(self._plane_size)
                r.trash.connect(self._trash)
                self._rows[it.uid] = r
                self.rows_lay.insertWidget(i, r)
            elif self.rows_lay.indexOf(r) != i:
                self.rows_lay.removeWidget(r)
                self.rows_lay.insertWidget(i, r)
            self._fill_row(r, it)
        if self.sel_uid not in self._rows:
            self.sel_uid = None
        self._style_rows()
        self._place_controls()
        self._refresh_controls()
        self._refresh_update_button()
        QtCore.QTimer.singleShot(0, self._fit_rows)
        self._style_cards()

    def _fill_row(self, r, it):
        shown = True
        if it.shape and cmds.objExists(it.shape):
            try:
                shown = bool(cmds.getAttr(scene._transform(it.shape) + ".visibility"))
            except Exception:
                pass
        r.eyeb.setIcon(eye_icon(shown))
        r.eyeb.setToolTip(("Hide " if shown else "Show ") + it.name if it.shape else "Shown after Update scene")
        kind, cam = it.new_setup or (it.kind, it.camera)
        mv = it.movie or (it.meta or {}).get("movie") or ""
        stem = os.path.splitext(os.path.basename(mv))[0]
        many = len({_norm(p.movie or (p.meta or {}).get("movie") or "") for p in self.sess.planes} |
                   ({_norm(self.sess.movie["path"])} if self.sess.movie else set())) > 1
        r.name.setText(it.name)
        r.clip.setText(("· " + stem) if many and stem else "")
        cur = (self.sess.movie or {}).get("path")
        r.set_other(os.path.basename(mv) if (mv and cur and not _same_file(mv, cur)) else None)
        r.name.setToolTip("%s, take %s, %s %s\nfrom %s" % (it.name, it.take_id, "constrained to" if kind == "cam" else "free, lined up to", cam,
                                                          mv or "?"))
        r.set_setup(kind, cam)
        r.set_size(it.size_choice, self._size_options(it))
        keys = []
        if it.new_setup and it.shape and cmds.objExists(it.shape) and it.new_setup[0] != it.kind:
            keys = scene.placement_keys(it.shape, it.kind)
        tip = ("Your keys on its placement (%d channel%s) don't carry over to the new type; Ctrl+Z after Update brings them back."
               % (len(keys), "" if len(keys) == 1 else "s")) if keys else ""
        r.conb.setToolTip(tip or r.CON_TIP)
        r.freeb.setToolTip(tip or r.FREE_TIP)
        r.tag.setText({"new": "New", "changed": "Changed", "remove": "Remove"}.get(it.state, ""))
        r.tag.setProperty("state", it.state)
        repolish(r.tag)
        from .ui_widgets import trash_icon, RED
        r.trashb.setIcon(trash_icon(RED) if it.state == "remove" else trash_icon())
        r.trashb.setToolTip("Keep it" if it.state == "remove" else "Remove from the scene (on Update scene). Delete key does the same.")
        r.tag.setVisible(it.state in ("new", "changed", "remove"))
        d = ap.depth_of(it)
        r.depth.setText(("%.2f" % d) if d < 10 else ("%.1f" % d) if d < 1000 else "%d" % d)


    def _style_rows(self):
        for uid, r in self._rows.items():
            it = self._item(uid)
            r.setProperty("sel", uid == self.sel_uid)
            r.setProperty("state", it.state if it else "live")
            repolish(r)

    def _item(self, uid=None):
        uid = self.sel_uid if uid is None else uid
        for it in self.sess.planes:
            if it.uid == uid:
                return it
        return None

    def _select_plane(self, uid, from_maya=False):
        self.sel_uid = uid
        it = self._item()
        if it and it.shape and not from_maya and cmds.objExists(it.shape):
            try:
                cmds.select(scene._transform(it.shape), replace=True)
            except Exception:
                pass
        if it:
            path = (self.sess.movie or {}).get("path")
            movie = it.movie or it.meta.get("movie")
            self._set_other(None if (not movie or _same_file(movie, path)) else (uid, movie))
            if not movie or _same_file(movie, path):
                t = self.sess.take(it.take_id)
                if t is None and it.meta.get("take"):
                    t = tk.Take.from_dict(it.meta["take"])
                    self.sess.takes.append(t)
                    self.sess.takes.sort(key=tk.sort_key)
                    self._refresh_takes()
                elif t is not None and it.state == "live" and it.meta.get("take"):
                    mt = it.meta["take"]
                    t.first, t.last, t.slip, t.base = mt["first"], mt["last"], mt["slip"], mt["base"]
                if t is not None:
                    self._pick_take(t.id)
        self._style_rows()
        self._place_controls()
        self._refresh_controls()

    def _set_other(self, other):
        self._other = other
        if not other:
            self.other_box.setVisible(False)
            return
        movie = other[1]
        name = os.path.basename(movie)
        if os.path.isfile(movie):
            self.other_lbl.setText("This plane is from %s. Switch to it to check, slip or trim the take." % name)
            self.other_btn.setText("Switch to %s" % _short(name))
        else:
            self.other_lbl.setText("This plane is from %s, which isn't at %s any more." % (name, os.path.dirname(movie)))
            self.other_btn.setText("Find the movie\u2026")
        self.other_lbl.setToolTip(movie)
        self.other_box.setVisible(True)

    def _blocked(self):
        """Slips and trims act on the movie loaded here; refuse them while the selected
        plane belongs to another movie, and say what to do."""
        if not self._other:
            return False
        self._flash("This plane is from %s: switch to that clip first (button above the picture)."
                    % os.path.basename(self._other[1]))
        return True

    def _flash(self, text, color="#f39a3c"):
        self.load_msg.setText(text)
        self.load_msg.setStyleSheet("color: %s;" % (color or "#e2e2e2"))
        QtCore.QTimer.singleShot(3500, lambda: self.load_msg.setStyleSheet(""))

    def _load_other(self):
        if not self._other:
            return
        uid, movie = self._other
        if not os.path.isfile(movie):
            start = os.path.dirname(movie) if os.path.isdir(os.path.dirname(movie)) else _ov_get("refTool_dir", os.path.expanduser("~"))
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Where is %s?" % os.path.basename(movie), start,
                                                            "Movies (*.mov *.mp4 *.m4v *.avi *.mkv *.webm *.mts);;All files (*)")
            if not path:
                return
            it = self._item(uid)
            if it is not None:
                it.movie = path
                if it.meta:
                    it.meta["movie"] = path
                    try:
                        with scene.undo_chunk("MKReference: relink movie"):
                            scene.set_meta(it.shape, it.meta)
                    except Exception:
                        pass
            movie = path
        self._after_load_uid = uid
        self._set_other(None)
        self._load(movie)

    def _help_menu(self):
        """The ? button: Mouse and keys / Check for updates... / which version this is."""
        m = QtWidgets.QMenu(self)
        m.addAction("Mouse and keys", self._help)
        m.addAction("Check for updates...", self._check_updates)
        m.addSeparator()
        m.addAction("MKReference %s" % VERSION).setEnabled(False)
        b = self._help_btn
        self._run_menu(m, b.mapToGlobal(QtCore.QPoint(0, b.height())))

    def _check_updates(self):
        """Only when asked: never automatic. MKReference reopens itself after an update."""
        try:
            self.sess.save_state()
        except Exception:
            pass
        from . import update
        cmds.evalDeferred(update.check_dialog, lowestPriority=True)   # after the menu has closed

    def _help(self):
        """Mouse and keys, as an ordinary panel inside the window (never a popup: on Linux a
        popup grabs the mouse and keyboard, and one drawn off-screen locks the machine)."""
        hp = getattr(self, "_help_panel", None)
        if hp is not None:
            hp.setVisible(not hp.isVisible())
            if hp.isVisible():
                hp.raise_()
            return
        txt = ("<b>Editor</b> (sound area)<br>"
               "Middle-drag: scroll the ref clip over the shot audio<br>"
               "Click a take box: line it up \u00b7 F: line up again \u00b7 A: whole clip<br>"
               "Ctrl+drag a take: slip it \u00b7 drag its edges: In / Out<br>"
               "Wheel or Alt+right-drag: zoom \u00b7 Alt+middle-drag: pan<br>"
               "Right-click: Set In / Set Out for a new take, Hide / Delete<br><br>"
               "<b>Keys</b> (MKReference window active)<br>"
               "Alt+, / Alt+. frame \u00b7 Alt+V play \u00b7 , / . take<br>"
               "I / O new take In / Out \u00b7 Ctrl+Z / Shift+Z undo / redo \u00b7 Del remove plane<br><br>"
               "<b>Colours</b><br>"
               "Plum: found by listening \u00b7 Teal: made by hand<br>"
               "Gold: constrained to the camera \u00b7 Periwinkle: free plane \u00b7 Orange: selected / waiting for Update")
        hp = QtWidgets.QFrame(self)
        hp.setObjectName("helppanel")
        hp.setStyleSheet("QFrame#helppanel { background: #2b2b2b; border: 1px solid #555; border-radius: 6px; }")
        lay = QtWidgets.QVBoxLayout(hp)
        lay.setContentsMargins(12, 8, 8, 12)
        top = QtWidgets.QHBoxLayout()
        top.addStretch(1)
        x = QtWidgets.QToolButton()
        x.setText("\u2715")
        x.setToolTip("Close")
        x.clicked.connect(hp.hide)
        top.addWidget(x)
        lay.addLayout(top)
        lab = QtWidgets.QLabel(txt)
        lab.setTextFormat(Qt.RichText)
        lab.setStyleSheet("font-size: 12px; color: #e2e2e2;")
        lay.addWidget(lab)
        hp.adjustSize()
        hp.move(16, 40)
        hp.show()
        hp.raise_()
        self._help_panel = hp

    def _switch_to_plane(self, uid):
        it = self._item(uid)
        if it is None:
            return
        self.sel_uid = uid
        self._set_other((uid, it.movie or (it.meta or {}).get("movie") or ""))
        self._load_other()

    # ================================================================ clips
    def _scene_key(self):
        try:
            return os.path.normcase(os.path.abspath(cmds.file(q=True, sceneName=True))) if cmds.file(q=True, sceneName=True) else ""
        except Exception:
            return ""

    def _read_scenes(self):
        try:
            with open(settings.SCENES) as f:
                return json.load(f)
        except Exception:
            return {}

    def _write_scenes(self, d):
        try:
            os.makedirs(os.path.dirname(settings.SCENES), exist_ok=True)
            if len(d) > 300:
                for k in list(d)[:len(d) - 300]:
                    d.pop(k, None)
            tmp = settings.SCENES + ".tmp"
            with open(tmp, "w") as f:
                json.dump(d, f, indent=0)
            os.replace(tmp, settings.SCENES)
        except Exception:
            pass

    def _saved_clips(self):
        key = self._scene_key()
        un = getattr(self.sess, "untitled_clips", [])
        if not key:
            return list(un)
        d = self._read_scenes()
        lst = d.get(key, [])
        if un:                       # a scene saved for the first time keeps the clips used before
            for p in un:
                if not any(_same_file(p, q) for q in lst):
                    lst.append(p)
            d[key] = lst
            self._write_scenes(d)
            self.sess.untitled_clips = []
        return list(lst)

    def _store_clips(self, lst):
        key = self._scene_key()
        if not key:
            self.sess.untitled_clips = list(lst)
            return
        d = self._read_scenes()
        d[key] = list(lst)
        self._write_scenes(d)

    def _hidden_clips(self):
        key = self._scene_key()
        if not key:
            return list(getattr(self.sess, "untitled_hidden", []))
        return list(self._read_scenes().get(key + "::hidden", []))

    def _store_hidden(self, lst):
        key = self._scene_key()
        if not key:
            self.sess.untitled_hidden = list(lst)
            return
        d = self._read_scenes()
        d[key + "::hidden"] = list(lst)
        self._write_scenes(d)

    def _remember_clip(self, path):
        lst = self._saved_clips()
        if not any(_same_file(path, q) for q in lst):
            lst.append(path)
            self._store_clips(lst)
        hid = self._hidden_clips()
        if any(_same_file(path, q) for q in hid):
            self._store_hidden([q for q in hid if not _same_file(q, path)])

    def _forget_clip(self, path):
        """Declutter: the clip leaves this scene's list (and is unloaded if open). MKReference keeps its
        takes on disk, so opening it again brings everything back. Planes in Maya stay."""
        if not path:
            return
        self._store_clips([q for q in self._saved_clips() if not _same_file(q, path)])
        hid = self._hidden_clips()
        if not any(_same_file(path, q) for q in hid):
            hid.append(path)
            self._store_hidden(hid)
        cur = (self.sess.movie or {}).get("path")
        if cur and _same_file(cur, path):
            self._stop()
            self.player.stop()
            self.sess.unload()
            self._loaded_movie = None
            self._set_other(None)
            self.sel_tid = None
            self.g_in = self.g_out = None
            self.off, self.va, self.vn, self.frame = 0, 0, 200, 1
            self._undo_list, self._redo_list = [], []
        else:
            self.sess.forget_mem(path)
        self.load_msg.setText("")
        self._refresh_takes()
        self._refresh_middle()
        self._refresh_planes()

    def _clip_paths(self):
        """This scene's clips: the ones opened in it, plus every clip a plane comes from."""
        out = []
        hid = self._hidden_clips()
        for p in self._saved_clips() + [it.movie or (it.meta or {}).get("movie") for it in self.sess.planes]:
            if p and not any(_same_file(p, q) for q in out) and not any(_same_file(p, q) for q in hid):
                out.append(p)
        cur = (self.sess.movie or {}).get("path")
        if cur and not any(_same_file(cur, q) for q in out):
            out.append(cur)
        return out

    def _clip_info(self, path):
        n_pl = len([1 for it in self.sess.planes if it.state != "remove" and
                    _same_file(it.movie or (it.meta or {}).get("movie") or "", path)])
        if not os.path.isfile(path):
            return "missing \u00b7 %d plane%s" % (n_pl, "" if n_pl == 1 else "s")
        summ = self.sess.clip_summary(path, self._current_sound())
        parts = []
        if summ is not None:
            parts.append("%d take%s" % (summ[0], "" if summ[0] == 1 else "s"))
        else:
            parts.append("not listened yet")
        parts.append("%d plane%s" % (n_pl, "" if n_pl == 1 else "s"))
        return " \u00b7 ".join(parts)

    def _refresh_clip_btn(self):
        info = self.sess.movie
        self.clip_trash.setEnabled(bool(info))
        if not info:
            self.clip_btn.set_clip("No clip yet: Open\u2026", "")
            return
        self.clip_btn.set_clip(os.path.basename(info["path"]), self._clip_info(info["path"]))
        self.clip_btn.setToolTip(info["path"] + "\nClick to switch between this scene's reference clips")

    def _clip_menu(self):
        m = QtWidgets.QMenu(self)
        cur = (self.sess.movie or {}).get("path")
        for p in self._clip_paths():
            is_cur = bool(cur and _same_file(p, cur))
            has_planes = any(_same_file(it.movie or (it.meta or {}).get("movie") or "", p) for it in self.sess.planes)
            row = ClipRow(p, os.path.basename(p), self._clip_info(p), is_cur, True)
            row.setToolTip(p)
            row.picked.connect(lambda path, mm=m: (mm.close(), self._switch_clip(path)))
            row.forget.connect(lambda path, mm=m: (mm.close(), self._forget_clip(path)))
            wa = QtWidgets.QWidgetAction(m)
            wa.setDefaultWidget(row)
            m.addAction(wa)
        if m.actions():
            m.addSeparator()
        m.addAction("Open another clip\u2026", self._open_movie)
        m.setMinimumWidth(max(340, self.clip_btn.width()))
        self._run_menu(m, self.clip_btn.mapToGlobal(QtCore.QPoint(0, self.clip_btn.height())))

    def _switch_clip(self, path):
        cur = (self.sess.movie or {}).get("path")
        if cur and _same_file(path, cur):
            return
        if not os.path.isfile(path):
            self._flash("%s isn't at %s any more." % (os.path.basename(path), os.path.dirname(path)))
            return
        self._load(path)
        self._after_load_flash = "Switched to %s" % os.path.basename(path)

    # ================================================================ delete, restore, listen again
    def _delete_take(self, tid):
        s = self.sess
        t = s.take(tid)
        if t is None:
            self._refresh_takes()
            self._flash("Take %s isn't in this clip any more. The list is up to date now." % tid)
            return
        if self._added_label(tid):
            self._flash("%s is in the scene: remove its plane first." % t.label())
            return
        self._remember("delete " + t.label())
        s.delete_take(tid)
        if self.sel_tid == tid:
            vis = [x.id for x in s.takes if x.id not in s.hidden]
            self.sel_tid = vis[0] if vis else None
            if self.sel_tid:
                self.frame = s.take(self.sel_tid).first
        self._refresh_takes()
        self._refresh_middle()
        self._flash("%s deleted \u00b7 Deleted takes below brings it back, or Ctrl+Z" % t.label())

    def _restore_take(self, tid):
        self._remember("restore Take " + tid)
        t = self.sess.restore_take(tid)
        self._refresh_takes()
        if t is not None:
            self._pick_take(tid)

    def _empty_deleted(self):
        self._remember("empty Deleted takes")
        n = self.sess.empty_deleted()
        self._refresh_takes()
        self._flash("%d take%s deleted for good (Ctrl+Z right away still brings %s back)" % (
            n, "" if n == 1 else "s", "it" if n == 1 else "them"))

    def _listen_again(self):
        if self.sess.matcher is None:
            return
        if not getattr(self, "_listen_armed", False):
            self._listen_armed = True
            self.listen_b.setText("Sure? Click again")
            self.listen_b.setStyleSheet("background: %s; color: #1d1d1d;" % "#f39a3c")
            self.listen_b.setToolTip("Found takes come back fresh (slips and In/Out reset, hidden and deleted "
                                     "ones too). Takes you made by hand stay.")

            def disarm():
                self._listen_armed = False
                try:
                    self.listen_b.setText("Analyze")
                    self.listen_b.setStyleSheet("")
                except RuntimeError:
                    pass
            QtCore.QTimer.singleShot(4000, disarm)
            return
        self._listen_armed = False
        self.listen_b.setText("Analyze")
        self.listen_b.setStyleSheet("")
        self._remember("Analyze")
        n = self.sess.listen_again()
        if self.sel_tid is None or self.sess.take(self.sel_tid) is None or self.sel_tid in self.sess.hidden:
            vis = [x.id for x in self.sess.takes if x.id not in self.sess.hidden]
            self.sel_tid = vis[0] if vis else None
            if self.sel_tid:
                self.frame = self.sess.take(self.sel_tid).first
        self._refresh_takes()
        self._refresh_middle()
        self._flash("%d take%s found \u00b7 Ctrl+Z undoes it" % (n or 0, "" if n == 1 else "s"), color=None)

    # ================================================================ MKReference's own undo (take changes)
    def _ukey(self):
        return [(self.sess.movie or {}).get("path"), self.sess.skey]

    def _plane_snap(self):
        out = []
        for it in self.sess.planes:
            d = {"state": it.state, "take_id": it.take_id, "kind": it.kind, "camera": it.camera,
                 "size_choice": it.size_choice, "wav": it.wav, "movie": it.movie,
                 "new_setup": list(it.new_setup) if it.new_setup else None,
                 "take": it.take.to_dict() if it.take is not None else None,
                 "shape": it.shape if it.state != "new" else None}
            out.append(d)
        return out

    def _plane_restore(self, items):
        live = {}
        for it in self.sess.planes:
            if it.shape:
                live[ap._key(it.shape)] = it
        planes = []
        for d in items:
            take = tk.Take.from_dict(d["take"]) if d.get("take") else None
            if d["state"] == "new":
                it = ses.PlaneItem(d["take_id"], d["kind"], state="new", camera=d["camera"],
                                   size_choice=d["size_choice"], wav=d["wav"])
                it.movie, it.take = d["movie"], take
                planes.append(it)
                continue
            it = live.get(ap._key(d["shape"])) if d.get("shape") else None
            if it is None:
                continue                      # gone from the scene since (deleted in Maya)
            it.state = d["state"]
            it.new_setup = tuple(d["new_setup"]) if d.get("new_setup") else None
            it.size_choice = d["size_choice"]
            it.take = take
            planes.append(it)
        for it in self.sess.planes:          # planes made in the scene since stay
            if it.state != "new" and it not in planes:
                planes.append(it)
        self.sess.planes = planes

    def _full_snapshot(self):
        return json.dumps({"k": self._ukey(), "takes": self.sess.snapshot() if self.sess.movie else None,
                           "planes": self._plane_snap()}, sort_keys=True)

    def _push_undo(self, label, snap):
        self._undo_list = getattr(self, "_undo_list", [])
        self._undo_list.append((label, snap))
        del self._undo_list[:-100]
        self._redo_list = []

    def _remember(self, label):
        """Call before changing takes or the plane list: Ctrl+Z over the MKReference window brings it back."""
        self._push_undo(label, self._full_snapshot())

    def _undo_take(self):
        self._undo_redo("_undo_list", "_redo_list", "Undid")

    def _redo_take(self):
        self._undo_redo("_redo_list", "_undo_list", "Redid")

    def _undo_redo(self, src, dst, verb):
        st = getattr(self, src, [])
        if not st:
            self._flash("Nothing to %s in MKReference." % ("undo" if verb == "Undid" else "redo"), color=None)
            return
        label, snap = st.pop()
        d = json.loads(snap)
        was_lined = self._lined()
        lst = getattr(self, dst, None)
        if lst is None:
            lst = []
            setattr(self, dst, lst)
        lst.append((label, self._full_snapshot()))
        if d.get("takes") is not None:
            k = d["k"]
            if k == self._ukey():
                self.sess.restore_snapshot(d["takes"])
            elif k[0]:
                self.sess.restore_snapshot_for(k[0], k[1], d["takes"])
        self._plane_restore(d["planes"])
        s = self.sess
        t = self._take()
        if t is None or t.id in s.hidden:
            self._home()
        elif was_lined:
            self.off = t.base - t.slip          # a slip undone: stay lined up
        self._refresh_takes()
        self._refresh_middle()
        self._refresh_planes()
        self.load_msg.setText("")

    def _place_controls(self):
        """The selected row opens in place: its controls sit right under it."""
        self.rows_lay.removeWidget(self.ctl_box)
        r = self._rows.get(self.sel_uid)
        if r is None:
            self.ctl_box.setVisible(False)
            QtCore.QTimer.singleShot(0, self._fit_rows)
            return
        self.rows_lay.insertWidget(self.rows_lay.indexOf(r) + 1, self.ctl_box)
        self.ctl_box.setVisible(True)
        QtCore.QTimer.singleShot(0, self._fit_rows)
        QtCore.QTimer.singleShot(0, lambda: self.rows_area.ensureWidgetVisible(self.ctl_box, 0, 10))

    def _show_all(self, on):
        for it in self.sess.planes:
            if it.shape and cmds.objExists(it.shape):
                cmds.setAttr(scene._transform(it.shape) + ".visibility", bool(on))
        for uid, r in self._rows.items():
            it = self._item(uid)
            if it:
                self._fill_row(r, it)

    def _can_reorder(self, uid, target):
        a, b = self._item(uid), self._item(target)
        return bool(a and b and a.kind == "cam" and b.kind == "cam" and a.camera == b.camera
                    and a.shape and b.shape and not a.new_setup and not b.new_setup)

    def _reorder(self, uid, target, above):
        """Drop a row above another = put that plane just in front of it (same camera)."""
        it, tg = self._item(uid), self._item(target)
        if not self._can_reorder(uid, target):
            return
        same = sorted([p for p in self.sess.planes if p.kind == "cam" and p.camera == it.camera and p.shape and p is not it],
                      key=ap.depth_of)
        i = same.index(tg)
        dt = ap.depth_of(tg)
        if above:
            prev = ap.depth_of(same[i - 1]) if i > 0 else None
            d = (prev + dt) / 2.0 if prev is not None else dt * 0.8
        else:
            nxt = ap.depth_of(same[i + 1]) if i + 1 < len(same) else None
            d = (nxt + dt) / 2.0 if nxt is not None else dt * 1.25
        with scene.undo_chunk("ref_tool reorder"):
            cmds.setAttr(it.shape + ".depth", d)
        st = scene.after_change(scene.plugs_for(it.shape, "depth", "cam"))
        if st == "changed":
            self.kstate[(it.uid, "depth")] = "changed"
        self.sel_uid = uid
        self._refresh_planes()

    def _plane_setup(self, uid, kind, cam):
        """The camera dropdown or the Constrained | Free switch in a row: a pending plane just
        takes it; a plane in the scene is rebuilt on Update scene."""
        it = self._item(uid)
        if not it:
            return
        self._remember("set up " + it.name)
        self.last_camera, self.last_kind = cam, kind
        _ov_set("refTool_camera", cam)
        _ov_set("refTool_kind", kind)
        if it.state == "new":
            it.kind, it.camera = kind, cam
        else:
            if (kind, cam) == (it.kind, it.camera):
                it.new_setup = None
                if it.state == "changed" and it.take is None:
                    it.state = "live"
            else:
                it.new_setup = (kind, cam)
                if it.state != "remove":
                    it.state = "changed"
        self.sel_uid = uid
        self._refresh_planes()

    def _trash(self, uid):
        if uid is None or not self._item(uid):
            return
        self.sel_uid = uid
        self._remove_sel()

    def _hidden_menu(self, tid, gpos):
        t = self.sess.take(tid)
        if t is None:
            return
        m = QtWidgets.QMenu(self)
        m.addAction("Show %s" % t.label(), lambda: self._hide_take(tid))
        m.addAction("Delete %s" % t.label(), lambda: self._delete_take(tid))
        self._run_menu(m, gpos)

    def _toggle_eye(self, uid):
        it = self._item(uid)
        if not it or not it.shape:
            return
        tr = scene._transform(it.shape)
        cmds.setAttr(tr + ".visibility", not cmds.getAttr(tr + ".visibility"))
        self._fill_row(self._rows[uid], it)

    def _refresh_update_button(self):
        ps = self.sess.planes
        n_add = len([p for p in ps if p.state == "new"])
        n_chg = len([p for p in ps if p.state == "changed"])
        n_rem = len([p for p in ps if p.state == "remove"])
        parts = []
        if n_add:
            parts.append("%d to add" % n_add)
        if n_chg:
            parts.append("%d to change" % n_chg)
        if n_rem:
            parts.append("%d to remove" % n_rem)
        if self._update is None:
            n = n_add + n_chg + n_rem
            self.update_b.setText(("Update scene (%d)" % n) if n else "Scene is up to date")
            self.update_b.setToolTip(", ".join(parts) if parts else "")
        self.update_b.setProperty("pending", bool(parts))
        self.update_b.setEnabled(bool(parts) and self._update is None)
        repolish(self.update_b)

    def _update_scene(self):
        if self._update is not None:
            return
        self._stop()
        try:
            self._update = ap.Update(self.sess).start()
            self.update_b.setEnabled(False)
        except Exception as e:
            self._update = None
            self.update_note.setText("Couldn't start: %s" % e)

    # ================================================================ controls
    def _refresh_controls(self):
        if self._other and (self.sel_uid != self._other[0] or self._item(self._other[0]) is None):
            self._set_other(None)
        it = self._item()
        if it is None:
            self.stack.setCurrentIndex(0)
            return
        if it.state == "new":
            self.stack.setCurrentIndex(2)
            self._fill_pending(it)
            return
        self.stack.setCurrentIndex(1)
        self.live_name.setText(it.name)
        self.live_sub.setText(("on " + (it.camera or "?")) if it.kind == "cam" else "free in the set")
        path = (self.sess.movie or {}).get("path")
        self.open_movie_b.setVisible(False)      # the orange bar above the picture does this now
        self.remove_b.setText("Keep it" if it.state == "remove" else "Remove")
        cam = it.camera
        aspect = it.meta.get("aspect", 16 / 9.0)
        ok = it.shape and cmds.objExists(it.shape) and cam and cmds.objExists(cam)
        for row in (self.c_depth, self.c_pos, self.c_size, self.c_op):
            row.setEnabled(bool(ok))
        self.c_pos.setVisible(it.kind == "cam")
        for b in self.c_depth.snaps.values():
            b.setVisible(it.kind == "cam")
        self.free_box.setVisible(it.kind == "free")
        self.c_depth.label.setText("Depth" if it.kind == "cam" else "Distance")
        if not ok:
            return
        if it.kind == "cam":
            d = cmds.getAttr(it.shape + ".depth")
            size = cmds.getAttr(it.shape + ".sizeY") / max(1e-6, scene.best_height(cam, aspect)) * 100.0
            pos = scene.cam_position_pct(it.shape, cam, aspect, size)
            self.c_pos.set_value(pos)
            self.c_pos.show_state("centre" if abs(pos) < 0.5 else ("%s %d%%" % ("right" if pos > 0 else "left", abs(pos))),
                                  self._kst(it, "pos"))
        else:
            v = scene.free_view(it.shape, cam)
            d = v["d"]
            size = scene.free_size_pct(it.shape, cam)
            self.free_note.setText(getattr(self, "_free_msg", "") or "")
            self.free_note.setVisible(bool(self.free_note.text()))
        self.c_depth.set_value(self._d2v(d))
        self.c_depth.show_state(("%.2f" % d) if d < 10 else ("%.1f" % d), self._kst(it, "depth"))
        self.c_size.set_value(size)
        self.c_size.show_state("%d%%" % round(size), self._kst(it, "size"))
        op = cmds.getAttr(it.shape + ".alphaGain") * 100.0
        self.c_op.set_value(op)
        self.c_op.show_state("%d%%" % round(op), self._kst(it, "opacity"))

    def _kst(self, it, ctl):
        k = self.kstate.get((it.uid, ctl))
        if k == "changed":
            return k
        try:
            return scene.key_state(scene.plugs_for(it.shape, ctl, it.kind))
        except Exception:
            return "none"

    def _clip(self, it):
        cs = scene._cam_shape(it.camera)
        return cmds.getAttr(cs + ".nearClipPlane"), cmds.getAttr(cs + ".farClipPlane")

    def _d2v(self, d):
        it = self._item()
        near, far = self._clip(it) if it and it.camera and cmds.objExists(it.camera) else (0.1, 10000.0)
        import math
        d = max(near, min(far, d))
        return math.log(d / near) / math.log(far / near) * 1000.0

    def _v2d(self, v):
        it = self._item()
        near, far = self._clip(it)
        return near * (far / near) ** (v / 1000.0)

    def _open_chunk(self):
        if not self._chunk:
            cmds.undoInfo(openChunk=True, chunkName="ref_tool slider")
            self._chunk = True

    def _close_chunk(self):
        if self._chunk:
            cmds.undoInfo(closeChunk=True)
            self._chunk = False

    def _apply(self, it, ctl, v):
        cam, aspect = it.camera, it.meta.get("aspect", 16 / 9.0)
        if ctl == "depth":
            d = self._v2d(v)
            if it.kind == "cam":
                cmds.setAttr(it.shape + ".depth", d)
            else:
                scene.set_free_distance(it.shape, cam, d)
        elif ctl == "pos" and it.kind == "cam":
            size = cmds.getAttr(it.shape + ".sizeY") / max(1e-6, scene.best_height(cam, aspect)) * 100.0
            scene.set_cam_position(it.shape, cam, aspect, size, v)
        elif ctl == "opacity":
            cmds.setAttr(it.shape + ".alphaGain", max(0.0, min(1.0, v / 100.0)))
        elif ctl == "size":
            if it.kind == "cam":
                old = cmds.getAttr(it.shape + ".sizeY") / max(1e-6, scene.best_height(cam, aspect)) * 100.0
                pos = scene.cam_position_pct(it.shape, cam, aspect, old)
                scene.set_cam_size(it.shape, cam, aspect, v)
                scene.set_cam_position(it.shape, cam, aspect, v, pos)
            else:
                scene.set_free_size(it.shape, cam, aspect, v)

    def _ctl_changed(self, ctl, v):
        it = self._item()
        if not it or not it.shape:
            return
        dragging = self._chunk
        if not dragging:
            self._open_chunk()
        try:
            self._apply(it, ctl, v)
        finally:
            if not dragging:
                self._close_chunk()
                self._ctl_released(ctl)
        if ctl == "depth":
            r = self._rows.get(it.uid)
            if r:
                self._fill_row(r, it)

    def _ctl_released(self, ctl):
        self._close_chunk()
        it = self._item()
        if not it or not it.shape:
            return
        st = scene.after_change(scene.plugs_for(it.shape, ctl, it.kind))
        if st == "changed":
            self.kstate[(it.uid, ctl)] = "changed"
        else:
            self.kstate.pop((it.uid, ctl), None)
        if ctl == "depth":
            self._refresh_planes()
        else:
            self._refresh_controls()

    def _ctl_key(self, ctl):
        it = self._item()
        if not it or not it.shape:
            return
        scene.set_key(scene.plugs_for(it.shape, ctl, it.kind))
        self.kstate.pop((it.uid, ctl), None)
        self._refresh_controls()

    def _ctl_step(self, ctl, fwd):
        it = self._item()
        if it and it.shape:
            scene.step_key(scene.plugs_for(it.shape, ctl, it.kind), fwd)

    def _snap_depth(self, where):
        it = self._item()
        if not it or not it.shape:
            return
        near, far = self._clip(it)
        if where == "front":
            d = near * 1.5 + 0.001
        elif where == "back":
            d = far * 0.98
        else:
            d = ap.distance_to_selection(it.camera)
            if d is None:
                self.update_note.setText("Select something in Maya first; the plane goes just behind it.")
                return
        self._open_chunk()
        try:
            if it.kind == "cam":
                cmds.setAttr(it.shape + ".depth", d)
            else:
                scene.set_free_distance(it.shape, it.camera, d)
        finally:
            self._close_chunk()
        self._ctl_released("depth")

    def _snap_pos(self, pct):
        it = self._item()
        if it and it.shape:
            self._open_chunk()
            try:
                self._apply(it, "pos", pct)
            finally:
                self._close_chunk()
            self._ctl_released("pos")

    def _snap_free(self, key):
        it = self._item()
        if not it or not it.shape:
            return
        m = dict(it.meta)
        view = dict(m.get("view") or {"x": 0, "y": 0, "d": 20, "size": 33})
        f = scene.current_frame()
        if m.get("view_frame") == f or m.get("view_frame") is None:
            view.update(scene.free_view(it.shape, it.camera))   # keep moves made by hand at this frame
        view["size"] = scene.free_size_pct(it.shape, it.camera)
        with scene.undo_chunk("ref_tool snap"):
            scene.place_free(it.shape, it.camera, m.get("aspect", 16 / 9.0), view)
            # if key:                      # parked with "Snap and key"
            #     scene.key_transform(it.shape)
            m["view"], m["view_frame"] = view, f
            scene.set_meta(it.shape, m)
            st = scene.after_change(scene.plugs_for(it.shape, "depth", "free") + [
                scene._transform(it.shape) + "." + a for a in ("rotateX", "rotateY", "rotateZ")])
        if st == "changed":
            self.kstate[(it.uid, "depth")] = "changed"
        it.meta = m
        self._free_msg = "Snapped to %s at frame %d: same spot in the view, facing the camera. Key it in Maya if you want it to stay." % (it.camera, f)
        self._refresh_controls()
        self._free_msg = ""

    def _remove_sel(self):
        it = self._item()
        if not it:
            return
        self._remember("take %s off the list" % it.name if it.state == "new" else
                       ("keep " if it.state == "remove" else "remove ") + it.name)
        if it.state == "new":
            self.sess.planes.remove(it)
            self.sel_uid = None
        else:
            it.state = "live" if it.state == "remove" else "remove"
        self._refresh_planes()

    def _fill_swap(self):
        self.swap_menu.clear()
        it = self._item()
        for t in self.sess.takes:
            a = self.swap_menu.addAction(t.label())
            a.triggered.connect(lambda _c=False, tid=t.id: self._swap(tid))
        if not self.sess.takes:
            self.swap_menu.addAction("Open this plane's movie first").setEnabled(False)

    def _swap(self, tid):
        it = self._item()
        t = self.sess.take(tid)
        if not it or not t:
            return
        it.take_id, it.take = tid, t
        if it.state == "live":
            it.state = "changed"
            it.meta = dict(it.meta)
            it.meta["exported_slip"] = -99999   # forces a fresh export
        self._refresh_planes()

    def _open_plane_movie(self):
        it = self._item()
        if it and it.meta.get("movie") and os.path.isfile(it.meta["movie"]):
            self._load(it.meta["movie"], it.meta.get("sound") or self._current_sound())

    # ---------------------------------------------------------------- pending page
    def _fill_pending(self, it):
        self.pend_name.setText(it.name)

    def _pend_camera(self, i):
        it = self._item()
        if it:
            it.camera = self.cam_box.itemText(i)
            self.last_camera = it.camera
            _ov_set("refTool_camera", it.camera)
            self._refresh_planes()

    def _pend_kind(self, k):
        it = self._item()
        if it:
            it.kind = k
            self.last_kind = k
            _ov_set("refTool_kind", k)
            self._refresh_planes()

    def _pend_size(self, k):
        it = self._item()
        if it:
            it.size_choice = k
            s = dict(self.sess.s)
            s["frame_size"] = k
            self.sess.s["frame_size"] = k
            try:
                settings.save(s)
            except Exception:
                pass
            self._fill_pending(it)

    def _pend_wav(self, on):
        it = self._item()
        if it:
            it.wav = bool(on)
