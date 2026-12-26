"""Draw on the playback bar (b33, design A, Marek 2026-12-09): a split
button "pencil Draw | eye", left of the picture size pull-down.

    Draw   drawing mode on / off (and the Draw strip); D does the same
    eye    every drawing shown / hidden (eye-slash when hidden)

Draw always shows drawings (pressing it turns the eye on). b34 (Marek): the
eye is its own switch: hiding drawings keeps the tools up, and drawing a
stroke opens it again; lit blue when open, like Loop and Sound.

The red count on Draw's corner (b35, Marek 2026-12-16): how many people have
new drawings on shots of your sequence (drawui_news.py). It sits on the
button's corner so it shows even when the player is small. Click it: the
list of who drew on which shots, a tick box per shot; Show takes the ticked
ones (and adds their shots to your continuity), the rest are dismissed.
Two digits widen the pill; it stops at "99+".
"""
from bgcache.player_common import *  # noqa: F401,F403 (Qt, helpers)

NEW_DOT = QtGui.QColor(229, 53, 43)           # the red of the count: new drawings not landed on yet


def badge_text(count):
    """What the red pill says: nothing at 0, then 1..99, then 99+."""
    if count <= 0:
        return ""
    return "99+" if count > 99 else str(count)


INBOX_STYLE = """
QFrame#inbox { background: #2a2c31; border: 1px solid #5a5d66; border-radius: 8px; }
QLabel { color: #d8d9dc; font-size: 12px; }
QLabel#inboxHead { color: #a4a7ad; font-size: 11px; }
QLabel#inboxName { color: #f2f2f2; font-size: 12px; font-weight: bold; }
QCheckBox { color: #e6e6e6; font-size: 12px; spacing: 5px; background: #1d1e22;
            border: 1px solid #4a4d55; border-radius: 4px; padding: 3px 7px; }
QPushButton#inboxShow { background: #2f7fc1; color: #ffffff; font-weight: bold; font-size: 12px;
                        border: 1px solid #8fc0e8; border-radius: 5px; padding: 5px 16px; }
QPushButton#inboxShow:hover { background: #3a8fd4; }
QPushButton#inboxDismiss { background: #3a3d44; color: #f2f2f2; font-size: 12px;
                           border: 1px solid #8d9099; border-radius: 5px; padding: 5px 12px; }
QPushButton#inboxDismiss:hover { background: #4a4e57; }
"""


class DrawButtonMixin(object):
    def _build_draw_button(self, row):
        box = QtWidgets.QWidget()
        box.setObjectName("drawSplit")
        lay = QtWidgets.QHBoxLayout(box)
        lay.setContentsMargins(10, 6, 0, 0)         # room for the red count over the corner
        lay.setSpacing(0)
        self.b_draw = _tool("Draw", True, "Draw over the picture (D)")
        self.b_draw.setIcon(self.drawui.icon("pen"))
        self.b_draw.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.b_draw.setObjectName("drawButton")
        self.b_draw.clicked.connect(lambda c: self.drawer.set_on(c))
        lay.addWidget(self.b_draw)
        self.b_eye = _tool("", True)
        self.b_eye.setObjectName("drawEye")
        self.b_eye.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.b_eye.clicked.connect(lambda c: self.drawer.set_show(c))
        lay.addWidget(self.b_eye)
        self.news_badge = QtWidgets.QPushButton("", box)     # b35: a button: it opens the list
        self.news_badge.setObjectName("newsBadge")
        self.news_badge.setCursor(Qt.PointingHandCursor)
        self.news_badge.setFocusPolicy(Qt.NoFocus)
        self.news_badge.clicked.connect(lambda *_: self.open_inbox())
        self.news_badge.setVisible(False)
        self.draw_split = box
        row.addWidget(box)
        self.update_draw_buttons()

    def update_draw_buttons(self):
        """Draw lit in drawing mode; the eye open while drawings show."""
        if not hasattr(self, "b_eye"):
            return
        self.b_draw.setChecked(self.drawer.on)
        show = self.drawer.show
        self.b_eye.setChecked(show)
        self.b_eye.setIcon(self.drawui.icon("eye" if show else "eye_off", "#ffffff" if show else "#6f7278"))
        self.b_eye.setToolTip("Hide all drawings" if show else "Show drawings (they're hidden)")
        self.update_news()

    def update_news(self):
        """The red count (people with new drawings) and its tooltip."""
        if not hasattr(self, "news_badge"):
            return
        text = badge_text(self.drawer.news_count())
        self.news_badge.setText(text)
        self.news_badge.setVisible(bool(text))
        if text:
            width = max(20, self.news_badge.fontMetrics().boundingRect(text).width() + 14)
            self.news_badge.setGeometry(0, 0, width, 20)
            self.news_badge.raise_()
        self.news_badge.setToolTip(self.drawer.news_text())
        try:
            self.canvas.update()
        except AttributeError:          # not built yet
            pass

    def open_inbox(self):
        """The red count's list: who drew on which shots; tick what to see."""
        items = self.drawer.inbox_list()
        if not items:
            return
        pop = QtWidgets.QFrame(self, Qt.Popup)
        pop.setObjectName("inbox")
        pop.setStyleSheet(INBOX_STYLE)
        lay = QtWidgets.QVBoxLayout(pop)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)
        head = QtWidgets.QLabel("New drawings in this sequence · tick the shots you want")
        head.setObjectName("inboxHead")
        lay.addWidget(head)
        boxes = []
        for item in items:
            name_row = QtWidgets.QHBoxLayout()
            dot = QtWidgets.QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet("background: %s; border-radius: 5px;" % item["color"])
            name = QtWidgets.QLabel(item["user"])
            name.setObjectName("inboxName")
            name_row.addWidget(dot)
            name_row.addWidget(name)
            name_row.addStretch(1)
            lay.addLayout(name_row)
            grid = QtWidgets.QGridLayout()
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(6)
            for i, shot in enumerate(item["shots"]):
                label = (shot["shot"] or "your shot") + ("  · live" if shot["live"] else "") + \
                    ("" if shot["staged"] else "  +")
                box = QtWidgets.QCheckBox(label)
                box.setChecked(shot["live"])
                box.setToolTip("New on %s: frames %s%s" % (shot["shot"] or "your shot",
                                                          self.drawui.drawing.frames_text(shot["frames"]),
                                                          "" if shot["staged"] else
                                                          "\n+ : Show adds this shot to your continuity"))
                grid.addWidget(box, i // 3, i % 3)
                boxes.append((item["user"], shot["shot"], box))
            lay.addLayout(grid)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        dismiss = QtWidgets.QPushButton("Dismiss all")
        dismiss.setObjectName("inboxDismiss")
        dismiss.setToolTip("Nothing is shown; these stop counting until that person saves on that shot again")
        show = QtWidgets.QPushButton("Show")
        show.setObjectName("inboxShow")
        show.setToolTip("Show the ticked shots' new drawings; the rest are dismissed")
        show.setDefault(True)
        buttons.addWidget(dismiss)
        buttons.addWidget(show)
        lay.addSpacing(4)
        lay.addLayout(buttons)

        def take():
            picks = [(user, shot) for user, shot, box in boxes if box.isChecked()]
            pop.close()
            self.drawer.take_news(picks)

        def drop():
            pop.close()
            self.drawer.dismiss_all()
        show.clicked.connect(take)
        dismiss.clicked.connect(drop)
        pop.adjustSize()
        corner = self.news_badge.mapToGlobal(QtCore.QPoint(self.news_badge.width(), 0))
        pop.move(corner.x() - pop.sizeHint().width(), corner.y() - pop.sizeHint().height() - 6)
        pop.show()
        self.inbox_popup = pop
        return pop

    def update_pencils(self):
        """The grey pencil on continuity cards (shots with other people's drawings)."""
        cards = getattr(getattr(self, "browser", None), "cards", None) or {}
        for shot, card in cards.items():
            if hasattr(card, "set_pencil"):
                card.set_pencil(self.drawer.who_drew(shot))
