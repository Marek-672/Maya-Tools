# MKReference

**Bring your acting reference into Maya, already lined up to your shot.** Part of MK Anim Tools.

Film yourself acting to the shot's dialogue, open the movie in MKReference, and it finds every take by
listening for the line. Check them against the shot audio, trim and slip them in a small editor,
then put the ones you want in your scene: constrained to the shot camera, in front of or behind
your character, or as free planes in the set.

Made by an animator for animators. Free and open source (MIT). In code and file names it's `ref_tool`.

> **Beta.** This is the first public release. Please report anything odd.

## What you get
- **Takes found by sound.** Play the shot's line out loud while you film; MKReference matches it. No sound
  in your clip? Set In and Out by hand and line it up by eye.
- **24 fps, always.** Phone clips with odd or changing frame rates come out even.
- **A small editor** with pictures and sound over the shot audio: trim, slip, make new takes.
- **Light planes.** Image sequences on ordinary Maya image planes, driven by two keys on Image
  Number, with no expression. A slip only moves the keys.
- **Several clips per scene**, each remembering its own takes.
- **One undo.** Update scene is a single step.

## Requirements
- Maya **2024 or later**. Runs on **Windows** (Maya 2027) and **Linux** (Maya 2024). **macOS** should
  work but hasn't been tested on a real Mac yet: please say how it goes.
- **ffmpeg** (free, with ffprobe): [ffmpeg.org/download.html](https://ffmpeg.org/download.html).

## Install
1. Download `ref_tool-<version>.zip` from
   [Releases](https://github.com/Marek-672/Maya-Tools/releases) and unzip it. It's the same file
   for every system.
2. Drag **`DRAG_ME_INTO_MAYA.py`** into a Maya viewport and choose **Install**. A MKReference button
   appears on the shelf you have open. No restart needed.
3. Click it, then **Open…** your reference movie.

If MKReference can't find ffmpeg, put its full path in `~/.ref_tool/settings.json`:
`{"ffmpeg": "C:/ffmpeg/bin/ffmpeg.exe"}`. It looks there first, then in `$REF_TOOL_FFMPEG`, BGCache's
profile, the PATH and the usual folders.

**Updates** come from **? > Check for updates** in MKReference. It never updates by itself, and the copy you
had is kept. Drag the installer in again to go back to it, or to uninstall.

## Using it
Open MKReference, **Open…** a reference clip. MKReference converts it to 24 fps for previewing (cached), listens
to it against the shot audio and lists the takes on the left. Hover anything for a tip; **?**
(top left) opens a small panel with the mouse moves and keys (✕ or Esc closes it).

**Left: clips and takes**
- Clip dropdown: this scene's clips (opened here, or a plane comes from them). Each keeps its own
  takes, slips, In/Out, hidden and deleted takes; switching back is instant.
- Trash next to the dropdown (or on a clip in the list): takes the clip off the list to declutter.
  MKReference remembers its takes, so opening it again brings everything back; planes in Maya stay.
- **Analyze** (click twice): listen again. Found takes come back fresh; takes you made stay.
- Shot audio: the sound takes are matched to (Maya's timeline sound by default). If music or
  effects get in the way, pick another sound.
- Take cards: eye (hide) on the left, trash (delete) on the right, **Add** puts the take in the
  plane list. Once added, the card shows [Constrained] / [Free] and its size.
- Deleted takes wait in **▸ Deleted takes (N)** under the list: Restore, or Empty… (asks first).
- Nothing matched? **Whole clip as a take**.

**Middle: the editor**
- Ruler and playhead in shot frames. The ref clip (pictures over its sound) slides over the
  shot audio, which never moves.
- Middle-drag: scroll the ref clip. Click a take box: line it up. **F**: line it up again,
  **A**: whole clip. Wheel or Alt+right-drag: zoom; Alt+middle-drag: pan.
- Ctrl+drag a take box: slip it (the box stays, the clip slides inside). −1 / +1 too.
- Drag the selected take's edge handles: In / Out.
- Right-click / I / O: Set In / Set Out for a **new** take, anywhere (between takes or across
  them). It's made lined up as it sits on screen.
- The whole-movie bar above is the map: numbered takes, the part the editor shows; click a take
  to jump to it, drag to browse.

**Right: planes**
- Each row: eye, name, clip, trash; then **[camera ▾] [Constrained | Free] [size ▾]**. Pick the
  camera once; the switch says how the plane rides: constrained to that camera, or free in the
  set and placed facing it. A new plane's trash takes
  it off the list; a plane in the scene turns red and goes on Update scene.
- Click a row for Depth / Position / Size / Opacity. Drag rows to reorder camera planes.
- **Update scene (N)** exports the images and makes, changes or removes planes in one undo step.

**Undo**: with the MKReference window active, Ctrl+Z / Shift+Z undo and redo take and plane-list changes
(add, trash, camera, Constrained/Free, size, delete, restore, hide, slip, trim, made takes, Analyze). Over Maya,
Ctrl+Z is Maya's undo (Update scene is one Maya undo step, and redo brings it back whole).

Keys: Alt+, / Alt+. frame, Alt+V play, , / . take, I / O, F, A, Del.

## What lands in the scene
- Images: `<project>/sourceimages/ref/<scene>/ref_take<N>_v###/ref_take<N>.<frame>.jpg`,
  24 fps, numbered by shot frame, with 24 extra frames each side so slips and small trims
  only move keys.
- Image Number gets **two linear keys** (constant before and after). Maya's own frame driver
  is removed; nothing else on the plane is keyed.
- Constrained planes show only through their camera. Free planes land in the camera's view,
  facing it, about a third of the frame tall; move them like any object.
- Depth / Position / Size sliders work live. MKReference sets no keys on planes: key them in Maya.
  If a channel already has keys and Maya's Auto Key is on, changes are keyed like any edit;
  an orange field means "changed, not keyed".
- Free planes: **Snap to camera** puts the plane back where it sat in the view, facing the
  camera. Moving camera: snap, key in Maya, next frame, repeat.
- MKReference only ever touches planes it made (they carry a `refToolData` attribute).

## Settings (`~/.ref_tool/settings.json`, or `$REF_TOOL_SETTINGS`)
`ffmpeg`, `images_folder` (default: the project's sourceimages/ref), `frame_size`,
`save_wav`, `proxy_height`, `jpeg_quality`, `audio_name_prefer` (e.g. `["_dx_"]`),
`cache_keep`.

## Something not working?
Run `import ref_tool; ref_tool.selftest()` in the Script Editor (Python tab). It prints a short
report and saves it to `~/.ref_tool/logs/selftest.txt`. Then open an
[issue](https://github.com/Marek-672/Maya-Tools/issues/new/choose). Please leave out anything from a
studio production.

Everything MKReference remembers is in `~/.ref_tool`: `cache` (previews and sound, cleaned up by itself),
`clips` (each clip's takes) and `scenes.json` (which clips each scene uses).

## Studios
Put `ref_tool/profile.json` in your build with `{"releases_folder": "/your/share/ref"}`, holding
`releases/ref_tool_<version>.zip`: **Check for updates** then looks there instead of GitHub. The
installer, dragged from that folder, installs the newest build in it.

## Tests
`python3 tests/run_tests.py` runs everything without Maya: the window runs for real in Qt, on a small
stand-in scene and a made-up movie. It needs numpy, PySide6 and ffmpeg. `tests/maya_real.py` checks
planes, undo and redo in a real Maya through `mayapy`.

## Licence
MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Marek Kochout.
