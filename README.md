# MK Anim Tools

Maya tools made by an animator for animators: less waiting, more animating.
Free and open source (MIT). Website: [mkanimtools.com](https://mkanimtools.com)

| Tool | What it does | Status |
|---|---|---|
| **[BGCache](bgcache/)** | Live playback for heavy shots. A hidden second Maya re-playblasts only the frames your edits change, and a player plays them at full speed with sound, while you keep animating. Draw over it, too. Two free editions: **Simple** (cache, player, drawing) and **Full**, which adds continuity: the shots around yours play as one reel with your live shot. | **Beta: download it** |
| **Shot Transfer** | Copy animation and constraints (prop attach setups too) from another shot's file into yours, one frame or the whole range, without opening that file. | Coming soon |
| **[MKReference](ref/)** | Bring your video reference into your shot. It finds the takes in your reference file automatically. Pick and trim the ones you want, then place them in Maya: on the shot camera, in front of or behind your character, or as free planes in the scene. | **Beta: download it** |

![The BGCache player](bgcache/docs/player.png)

## Download

Get the latest builds from [Releases](https://github.com/Marek-672/Maya-Tools/releases)
(BGCache: pick the zip for your system; MKReference: one zip for all). Unzip it, drag `DRAG_ME_INTO_MAYA.py` into a Maya
viewport and choose **Install**. Maya 2024 or later, on Windows, macOS or
Linux. More in [bgcache/README.md](bgcache/README.md) and
[ref/README.md](ref/README.md). MKReference also needs [ffmpeg](https://ffmpeg.org/download.html) (free).

## Help and feedback

Found a problem or have an idea? Open an
[issue](https://github.com/Marek-672/Maya-Tools/issues/new/choose).

## Support

The tools are free. If they save you time and you'd like to say thanks, a
donation helps me keep making them: [ko-fi.com/marekkochout](https://ko-fi.com/marekkochout).

## Licence

MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Marek Kochout.
