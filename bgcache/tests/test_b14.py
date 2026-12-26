"""0.8.0b14: the player's toolbar after the toolbar/menu guidelines (menus
first: bgcache, View, Help; then camera, Draw, the three cache buttons, Pause;
Loop/Sound/Sync with the playback buttons; one Continuity switch on the strip,
Update footage beside it); image planes as in your Maya."""
import _source  # noqa: E402 (tests/_source.py)
import os, re
TESTS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TESTS)
p = _source.source("player")
bar = p[p.index("    def _build_ui(self):"):p.index("    def _build_playback_toggles(self):")]
order = [bar.index(x) for x in ('_menu_word(row, "bgcache"',
                                'self.cam_button = _tool', 'self.b_refresh = _tool',
                                'self.b_pause = _tool')]
assert order == sorted(order), order
print("ok: toolbar order: the bgcache menu (b30: one menu), then camera, Refresh, Pause (b33: Draw is on the playback bar)")
assert '_menu_word(row, "View"' not in bar and '_menu_word(row, "Help"' not in bar
for gone in ('menu_button("Cache"', 'menu_button("Scene"', 'MenuButtonPopup', 'QLabel("Camera")', '_tool("Scrub"',
             '_tool("Stop"', '_tool("Gate"', '_tool("Drawings"'):
    assert gone not in bar, gone
print("ok: no Cache/Scene menu, no split button (Sound is a plain on/off), no extra Camera label")
menu = bar[bar.index('_menu_word(row, "bgcache"'):bar.index("    def _build_view_buttons")]
items = ('"View")', '"Film gate"', '"Keep on top (T)"', '"Clear focus range', '"Sound")',
         '"Sound while scrubbing"', '"Sync test"', '"Reset sound offset"', '"Scene")', '"Reload scene"', '"Help")',
         '"Self-test"', '"Report a problem..."', '"Re-render all"', '"Check for updates"', '"Restart bgcache"',
         '"Stop bgcache"', '"About bgcache')
where = [menu.index(item) for item in items]
assert where == sorted(where), items
assert "Sync test..." not in bar and "Sync test…" not in bar
print("ok: one bgcache menu: VIEW (Film gate, Keep on top, Clear focus range) | SOUND | SCENE | "
      "HELP (Self-test, Report, Re-render all, Check for updates) | Restart, Stop | About")
tr = p[p.index("    def _build_transport(self):"):p.index("    # ---------------------------------------------------------------- updates")]
assert "for b in (self.b_loop, self.b_sound, self.b_sync, self.b_match):" in tr
assert '"Show drawings"' not in menu and tr.index("self._build_draw_button(row)") < tr.index("self._build_picture_size(row)")
print("ok: Loop, Sound and Sync sit with the playback buttons at the bottom")
assert "QToolButton:checked { background: #3d6a8f; border-color: #8fc0e8;" in p
print("ok: lit buttons have a bright outline as well as the colour")
u = open(os.path.join(REPO, "bgcache", "continuity", "ui.py")).read()
assert 'self.switch = _tool("Continuity", True' in u and "self.b_cont = self.browser.switch" in u
assert '"""b14: nothing on the toolbar; the Continuity switch is on the strip\'s header."""\n        return []' in u
assert '_tool("Update footage"' in u and '"Update this shot\'s footage"' in u and '"Refresh all"' not in u
assert "self.browser.setVisible(True)" in u and "return 26 + (116 if self.browser_open and self.continuity_on else 0)" in u
print("ok: one Continuity switch, on the strip's header (always there, lit when on); Update footage next to it")
