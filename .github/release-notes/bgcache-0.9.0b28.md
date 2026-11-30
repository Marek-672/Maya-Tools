**BGCache 0.9.0 beta 28.** Live playback for heavy Maya shots, while you keep animating. Maya 2024 or later.

### New since beta 25
- **Zoom and pan in the player.** Hold your Maya 2D Pan/Zoom key (\\ unless you changed it): middle-drag pans, right-drag zooms; tap it for the whole frame and again to go back. The mouse wheel zooms at the pointer. Drawings zoom with the picture, so you can zoom in to draw a detail.
- **Send to Maya** in the Draw strip: one click puts your drawings straight into Blue Pencil in your Maya, with nothing to pick (on Maya 2024 bgcache fills in Blue Pencil's import window for you).

### Fixed
- Linux: a background Maya could be left running after Stop during start-up, when Maya is started through a launcher script.

### Download
**Which one?** Simple if you just want your own shot playing in real time with drawing. Full adds continuity: the shots around yours playing with it. Full does everything Simple does, and continuity stays off until you set it up, so if you're unsure, take Full. **Help > About** in the player says which one you have.

Click a file to download it (they're also under **Assets** at the bottom of this page).

| Your system | Simple (cache, player, drawing) | Full (+ continuity) |
|---|---|---|
| Windows | [bgcache-0.9.0b28-windows-simple.zip](https://github.com/Marek-672/Maya-Tools/releases/download/bgcache-v0.9.0b28/bgcache-0.9.0b28-windows-simple.zip) | [bgcache-0.9.0b28-windows-full.zip](https://github.com/Marek-672/Maya-Tools/releases/download/bgcache-v0.9.0b28/bgcache-0.9.0b28-windows-full.zip) |
| macOS (Apple Silicon; the least tested so far) | [bgcache-0.9.0b28-macos-simple.zip](https://github.com/Marek-672/Maya-Tools/releases/download/bgcache-v0.9.0b28/bgcache-0.9.0b28-macos-simple.zip) | [bgcache-0.9.0b28-macos-full.zip](https://github.com/Marek-672/Maya-Tools/releases/download/bgcache-v0.9.0b28/bgcache-0.9.0b28-macos-full.zip) |
| Linux | [bgcache-0.9.0b28-linux-simple.zip](https://github.com/Marek-672/Maya-Tools/releases/download/bgcache-v0.9.0b28/bgcache-0.9.0b28-linux-simple.zip) | [bgcache-0.9.0b28-linux-full.zip](https://github.com/Marek-672/Maya-Tools/releases/download/bgcache-v0.9.0b28/bgcache-0.9.0b28-linux-full.zip) |

### Install or update
- **Already have BGCache:** in the player, **Help > Check for updates** offers the newest of your edition. To move from Simple to Full, drag in the Full zip's installer.
- **New:** unzip the file for your system, drag **`DRAG_ME_INTO_MAYA.py`** into a Maya viewport and choose **Install**, then click the **bgcache** shelf button.

Full list of changes: [CHANGELOG](https://github.com/Marek-672/Maya-Tools/blob/main/bgcache/CHANGELOG.md). User guide: [bgcache/README.md](https://github.com/Marek-672/Maya-Tools/blob/main/bgcache/bgcache/README.md).

**Beta:** problems to **Help > Report a problem > Send**, or [Issues](https://github.com/Marek-672/Maya-Tools/issues/new/choose). If BGCache saves you time, you can say thanks at [ko-fi.com/marekkochout](https://ko-fi.com/marekkochout).
