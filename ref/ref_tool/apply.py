"""Update scene: export images for new planes, re-key or re-export changed ones,
remove marked ones. Exports run first (ffmpeg, with progress); every scene change
then happens in one undo step.
"""
import math
import os

import maya.cmds as cmds

from . import media, scene, session as ses, takes as tk, VERSION

FPS = 24
HANDLES = 24      # extra frames exported each side, so slips and small trims are re-keys only


def refresh(sess):
    """Re-read planes from the scene. Items keep their identity (and pending state);
    planes deleted in Maya drop out; planes made by an undo/redo come back."""
    pending = [p for p in sess.planes if p.state == "new"]
    by_shape = {}
    for p in sess.planes:
        if p.shape:
            by_shape[_key(p.shape)] = p
    live = []
    for shape, meta in scene.ref_planes():
        it = by_shape.get(_key(shape))
        if it is None:
            it = ses.PlaneItem(meta.get("take", {}).get("id", "?"), meta.get("kind", "cam"), state="live",
                               shape=shape, meta=meta, camera=meta.get("camera"),
                               size_choice=meta.get("size_choice", "1080"))
            it.movie = meta.get("movie")
        else:
            it.shape = shape
            if it.state == "live":
                it.meta = meta
                it.take_id = meta.get("take", {}).get("id", it.take_id)
        live.append(it)
    sess.planes = live + pending
    return sess.planes


def _key(shape):
    """A plane's identity that survives renames of its path: the node's UUID."""
    try:
        return cmds.ls(shape, uuid=True)[0]
    except Exception:
        return shape


def depth_of(item):
    try:
        if item.shape and cmds.objExists(item.shape):
            if item.kind == "cam":
                return float(cmds.getAttr(item.shape + ".depth"))
            return float(scene.free_view(item.shape, item.camera).get("d", 0.0))
    except Exception:
        pass
    return float(item.meta.get("depth", 100.0 if item.kind == "cam" else 20.0))


def distance_to_selection(camera):
    """Distance from the camera to just behind what is selected, or None."""
    sel = cmds.ls(selection=True, long=True) or []
    def _skip(n):
        if cmds.objectType(n) in ("imagePlane", "camera"):
            return True
        shapes = cmds.listRelatives(n, shapes=True, fullPath=True) or []
        return bool(shapes) and all(cmds.objectType(s) in ("imagePlane", "camera") for s in shapes)
    sel = [s for s in sel if not _skip(s)]
    if not sel:
        return None
    try:
        bb = cmds.exactWorldBoundingBox(sel)
    except Exception:
        return None
    if any(abs(v) > 1e12 for v in bb) or bb[0] > bb[3]:
        return None                 # nothing with a size is selected (an audio node, an empty group...)
    m = cmds.xform(camera, q=True, worldSpace=True, matrix=True)
    fwd = (-m[8], -m[9], -m[10])
    ln = math.sqrt(sum(v * v for v in fwd)) or 1.0
    fwd = [v / ln for v in fwd]
    far = 0.0
    for x in (bb[0], bb[3]):
        for y in (bb[1], bb[4]):
            for z in (bb[2], bb[5]):
                d = (x - m[12]) * fwd[0] + (y - m[13]) * fwd[1] + (z - m[14]) * fwd[2]
                far = max(far, d)
    return far * 1.02 + 0.01 if far > 0 else None


def _folder(root, take_id):
    base = "ref_take" + take_id
    v = 1
    while os.path.exists(os.path.join(root, "%s_v%03d" % (base, v))):
        v += 1
    return os.path.join(root, "%s_v%03d" % (base, v)), base


class Update(object):
    """Run with start(); poll progress(); call finish() on the main thread when done()."""

    def __init__(self, sess):
        self.sess = sess
        self.jobs = []        # (item, job, folder, base, first, last)
        self.messages = []
        self.errors = []

    def start(self):
        s = self.sess
        root = scene.images_root(s.s.get("images_folder", ""))
        for it in s.planes:
            if it.state == "new" or (it.state == "changed" and self._needs_export(it)):
                t = it.take or tk.Take.from_dict(it.meta["take"])
                it.take = t
                movie = it.movie or (s.movie or {}).get("path")
                info = media.probe(movie) if movie != (s.movie or {}).get("path") else s.movie
                folder, base = _folder(root, t.id)
                first, last = t.first - HANDLES, t.last + HANDLES
                lo, hi = tk.clamp_range(first, last, t.base, t.slip, info["frames24"])
                lo = max(lo, min(1, t.first))     # no negative image numbers
                job = media.start_export(movie, folder, base, t.movie_frame(lo), hi - lo + 1, lo,
                                         it.size_choice, info["height"], s.s.get("jpeg_quality", 2))
                self.jobs.append((it, job, folder, base, lo, hi, info))
        return self

    def _needs_export(self, it):
        m = it.meta
        t = it.take or (tk.Take.from_dict(m["take"]) if m and m.get("take") else None)
        if not m or not t:
            return False
        if it.size_choice != m.get("size_choice", it.size_choice):
            return True                       # new image size: export again
        files = m.get("files") or [0, -1]
        d = t.slip - m.get("exported_slip", 0)
        if t.base != m.get("take", {}).get("base"):
            return True
        return not (files[0] <= t.first - d and t.last - d <= files[1])

    def progress(self):
        if not self.jobs:
            return 1.0
        return sum(j[1].progress for j in self.jobs) / float(len(self.jobs))

    def done(self):
        return all(j[1].done for j in self.jobs)

    def cancel(self):
        for j in self.jobs:
            j[1].cancel()

    def finish(self):
        s = self.sess
        exported = {}
        for it, job, folder, base, lo, hi, info in self.jobs:
            got = media.written_frames(folder, base)
            if job.error or not got:
                self.errors.append("%s: export failed (%s)" % (it.name, job.error or "no frames written"))
                continue
            if it.wav and s.matcher is not None:
                try:
                    t = it.take
                    media.export_wav(it.movie or s.movie["path"], os.path.join(folder, base + ".wav"),
                                     t.movie_frame(t.first) / float(FPS), t.length / float(FPS))
                except Exception:
                    pass
            exported[it.uid] = (folder, base, got, info)
        added = changed = removed = 0
        with scene.undo_chunk("ref_tool update scene"):
            for it in list(s.planes):
                try:
                    if it.state == "remove" and it.shape:
                        scene.remove_plane(it.shape)
                        removed += 1
                    elif it.state == "new" and it.uid in exported:
                        self._make(it, exported[it.uid])
                        added += 1
                    elif it.state == "changed":
                        self._rekey(it, exported.get(it.uid))
                        changed += 1
                except Exception as e:
                    self.errors.append("%s: %s" % (it.name, e))
                    ex = exported.get(it.uid)
                    if it.state == "new" and ex:
                        import shutil
                        shutil.rmtree(ex[0], ignore_errors=True)
        refresh(s)
        parts = []
        if added:
            parts.append("%d added" % added)
        if changed:
            parts.append("%d changed" % changed)
        if removed:
            parts.append("%d removed" % removed)
        msg = ("Updated: " + ", ".join(parts) + ". Ctrl+Z undoes it.") if parts else "Nothing changed."
        if self.errors:
            msg += " Problems: " + "; ".join(self.errors)
        return msg

    def _meta(self, it, folder, base, got, info):
        t = it.take
        return {"v": VERSION, "movie": it.movie or self.sess.movie["path"], "take": t.to_dict(), "kind": it.kind,
                "camera": it.camera, "size_choice": it.size_choice, "src_h": (info or {}).get("height", 0), "folder": folder, "base": base,
                "files": [got[0], got[-1]], "exported_slip": t.slip,
                "aspect": info["width"] / float(max(1, info["height"])),
                "sound": self.sess.sound, "size_pct": it.meta.get("size_pct", 100.0 if it.kind == "cam" else 33.0)}

    def _make(self, it, ex):
        folder, base, got, info = ex
        t = it.take
        aspect = info["width"] / float(max(1, info["height"]))
        first_img = os.path.join(folder, "%s.%04d.jpg" % (base, max(t.first, got[0]))).replace("\\", "/")
        cam = it.camera or scene.default_camera()
        d = it.meta.get("depth")
        if d is None:
            d = distance_to_selection(cam) or (100.0 if it.kind == "cam" else 20.0)
        view = {"x": 0.0, "y": 0.0, "d": d, "size": it.meta.get("size_pct", 33.0)}
        shp = scene.create_plane(it.kind, cam, first_img, "ref_take" + t.id, aspect,
                                 size_pct=it.meta.get("size_pct", 100.0), depth=d, view=view)
        f0, f1 = max(t.first, got[0]), min(t.last, got[-1])
        scene.key_image_number(shp, f0, f0, f1, f1)
        meta = self._meta(it, folder, base, got, info)
        if it.kind == "free":
            meta["view"] = view
        scene.set_meta(shp, meta)
        it.shape, it.meta, it.state = shp, meta, "live"

    def _rekey(self, it, ex):
        t = it.take or tk.Take.from_dict(it.meta["take"])
        m = dict(it.meta)
        if ex:
            folder, base, got, info = ex
            scene.set_image_path(it.shape, os.path.join(folder, "%s.%04d.jpg" % (base, got[0])).replace("\\", "/"))
            m.update(folder=folder, base=base, files=[got[0], got[-1]], exported_slip=t.slip, size_choice=it.size_choice)
        if it.new_setup:
            kind, cam = it.new_setup
            old_kind, old_cam = m.get("kind", "cam"), m.get("camera")
            if kind == "free" and old_kind == "free":
                pass                         # a free plane only changes which camera it lines up to
            else:
                it.shape = scene.rebuild_plane(it.shape, old_kind, old_cam, kind, cam, m.get("aspect", 16 / 9.0))
            m["kind"], m["camera"] = kind, cam
            it.kind, it.camera, it.new_setup = kind, cam, None
        d = t.slip - m.get("exported_slip", 0)
        files = m.get("files")
        f0, f1 = max(t.first, files[0] + d), min(t.last, files[1] + d)
        scene.key_image_number(it.shape, f0, f0 - d, f1, f1 - d)
        m["take"] = t.to_dict()
        scene.set_meta(it.shape, m)
        it.meta, it.state = m, "live"
