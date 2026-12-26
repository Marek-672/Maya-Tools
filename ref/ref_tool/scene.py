"""Everything that touches the Maya scene.

Rules: nothing is keyed at import except Image Number (2 linear keys); other image
planes are never touched; the driver Maya puts on Image Number (a time conversion or
an expression) is removed only when it feeds nothing else, and time1 is never deleted.
"""
import contextlib
import json
import math
import os

import maya.cmds as cmds

ATTR = "refToolData"
FPS = 24


@contextlib.contextmanager
def undo_chunk(name="ref_tool"):
    cmds.undoInfo(openChunk=True, chunkName=name)
    try:
        yield
    finally:
        cmds.undoInfo(closeChunk=True)


# ---------------------------------------------------------------- scene info
def scene_fps():
    u = cmds.currentUnit(q=True, time=True)
    return {"film": 24.0, "game": 15.0, "pal": 25.0, "ntsc": 30.0, "show": 48.0, "palf": 50.0,
            "ntscf": 60.0}.get(u, None) or _fps_from_unit(u)


def _fps_from_unit(u):
    try:
        return float(u.replace("fps", ""))
    except Exception:
        return 0.0


def scene_name():
    sn = cmds.file(q=True, sceneName=True, shortName=True) or "untitled"
    return os.path.splitext(sn)[0] or "untitled"


def playback_range():
    return int(round(cmds.playbackOptions(q=True, min=True))), int(round(cmds.playbackOptions(q=True, max=True)))


def current_frame():
    return int(round(cmds.currentTime(q=True)))


def set_frame(f):
    cmds.currentTime(f, update=True)


def shot_sounds(prefer=()):
    """Audio nodes as dicts, best first: time slider sound, then name preference, then unmuted."""
    nodes = cmds.ls(type="audio") or []
    slider = None
    try:
        import maya.mel as mel
        ctl = mel.eval("$tmp=$gPlayBackSlider")
        slider = cmds.timeControl(ctl, q=True, sound=True)
    except Exception:
        pass

    def rank(n):
        r = 0 if n == slider else 1
        low = n.lower()
        r2 = 0 if any(p in low for p in prefer) else 1
        r3 = 1 if cmds.getAttr(n + ".mute") else 0
        return (r, r2, r3, n)
    out = []
    for n in sorted(nodes, key=rank):
        d = {"node": n, "file": cmds.getAttr(n + ".filename"), "start": float(cmds.getAttr(n + ".offset")),
             "on_slider": n == slider}
        # Trimmed sound (Source Start / Source End, in scene frames): seconds into the file
        try:
            fps = scene_fps() or 24.0
            s0 = float(cmds.getAttr(n + ".sourceStart"))
            s1 = float(cmds.getAttr(n + ".sourceEnd"))
            try:
                full = float(cmds.sound(n, q=True, length=True))
            except Exception:
                full = 0.0
            end = s1 if (s1 > s0 and (not full or s1 < full - 0.5)) else None
            if s0 > 0.0005 or end:
                d["trim"] = [round(s0 / fps, 4), round(end / fps, 4) if end else None]
        except Exception:
            pass
        out.append(d)
    return out


def cameras():
    """Cameras worth offering: renderable or non-startup first."""
    out = []
    for shp in cmds.ls(type="camera", long=True) or []:
        tr = cmds.listRelatives(shp, parent=True, fullPath=True)[0]
        short = tr.split("|")[-1]
        startup = cmds.camera(shp, q=True, startupCamera=True)
        rank = 0 if (cmds.getAttr(shp + ".renderable") and not startup) else (1 if not startup else (2 if short == "persp" else 3))
        out.append((rank, short, tr))
    return [c[1] for c in sorted(out)]


def camera_groups():
    """(shot cameras, start-up cameras) for the camera dropdown."""
    shot, startup = [], []
    for c in cameras():
        try:
            (startup if cmds.camera(c, q=True, startupCamera=True) else shot).append(c)
        except Exception:
            shot.append(c)
    return shot, startup


def default_camera():
    try:
        p = cmds.getPanel(withFocus=True)
        if cmds.getPanel(typeOf=p) == "modelPanel":
            c = cmds.modelPanel(p, q=True, camera=True)
            c = cmds.listRelatives(c, parent=True)[0] if cmds.nodeType(c) == "camera" else c
            if not cmds.camera(c, q=True, startupCamera=True):
                return c
    except Exception:
        pass
    cams = cameras()
    return cams[0] if cams else "persp"


def images_root(settings_folder=""):
    if settings_folder:
        return os.path.join(settings_folder, scene_name())
    root = cmds.workspace(q=True, rootDirectory=True)
    rule = cmds.workspace(fileRuleEntry="sourceImages") or "sourceimages"
    return os.path.join(root, rule, "ref", scene_name())


# ---------------------------------------------------------------- planes
def _cam_shape(cam):
    if cmds.nodeType(cam) == "camera":
        return cam
    return cmds.listRelatives(cam, shapes=True, type="camera", fullPath=True)[0]


def _shape(node):
    if cmds.nodeType(node) == "imagePlane":
        return node
    s = cmds.listRelatives(node, shapes=True, type="imagePlane", fullPath=True)
    return s[0] if s else node


def _transform(shape):
    return cmds.listRelatives(shape, parent=True, fullPath=True)[0]


def get_meta(shape):
    shape = _shape(shape)
    if not cmds.attributeQuery(ATTR, node=shape, exists=True):
        return None
    try:
        return json.loads(cmds.getAttr(shape + "." + ATTR) or "{}")
    except Exception:
        return None


def set_meta(shape, meta):
    shape = _shape(shape)
    if not cmds.attributeQuery(ATTR, node=shape, exists=True):
        cmds.addAttr(shape, longName=ATTR, dataType="string")
    cmds.setAttr(shape + "." + ATTR, json.dumps(meta), type="string")


def ref_planes():
    """[(shape, meta)] for every plane this tool made."""
    out = []
    for s in cmds.ls(type="imagePlane", long=True) or []:
        m = get_meta(s)
        if m:
            out.append((s, m))
    return out


def _unique(name):
    if not cmds.objExists(name):
        return name
    i = 2
    while cmds.objExists("%s_%d" % (name, i)):
        i += 1
    return "%s_%d" % (name, i)


def create_plane(kind, camera, first_image, name, aspect, size_pct=100.0, depth=None, view=None):
    """Make a camera-attached ('cam') or free ('free') image plane on the first image file."""
    if kind == "cam":
        tr, shp = cmds.imagePlane(camera=camera, fileName=first_image)
        cmds.setAttr(shp + ".displayOnlyIfCurrent", 1)
    else:
        tr, shp = cmds.imagePlane(fileName=first_image)
    tr = cmds.rename(tr, _unique(name))
    shp = _shape(tr)
    cmds.setAttr(shp + ".imageName", first_image, type="string")
    if kind == "cam":
        set_cam_size(shp, camera, aspect, size_pct)
        if depth is not None:
            cmds.setAttr(shp + ".depth", depth)
    else:
        place_free(shp, camera, aspect, view or {"x": 0.0, "y": 0.0, "d": depth or 20.0, "size": size_pct})
    return shp


def remove_plane(shape):
    shape = _shape(shape)
    drv = _driver(shape)
    tr = _transform(shape)
    cmds.delete(tr)
    for n in drv:
        if cmds.objExists(n) and not cmds.listConnections(n, s=False, d=True):
            cmds.delete(n)


# ---------------------------------------------------------------- Image Number
def _driver(shape):
    """Nodes driving frameExtension that this plane alone uses (unitConversion / expression)."""
    src = cmds.listConnections(shape + ".frameExtension", s=True, d=False, skipConversionNodes=False) or []
    return [n for n in src if cmds.nodeType(n) in ("unitConversion", "timeToUnitConversion", "expression")]


def key_image_number(shape, f0, v0, f1, v1):
    """Two linear keys on Image Number, constant before and after.

    The order matters for Maya's redo: switching useFrameExtension on makes Maya connect its own
    time driver when nothing drives Image Number yet, and does so again during a redo, which then
    blocks the curve ("Destination attribute must be writable") and stops the redo half way. So the
    keys go on first and the switch comes last; Maya then leaves the curve alone."""
    shape = _shape(shape)
    plug = shape + ".frameExtension"
    old = cmds.keyframe(plug, q=True, timeChange=True) or []
    if not old:
        for p in cmds.listConnections(plug, s=True, d=False, plugs=True, skipConversionNodes=False) or []:
            node = p.split(".")[0]
            cmds.disconnectAttr(p, plug)
            if cmds.nodeType(node) in ("unitConversion", "timeToUnitConversion", "expression") and node != "time1":
                if not cmds.listConnections(node, s=False, d=True):
                    cmds.delete(node)
    for f, v in ((f0, v0), (f1, v1)):
        cmds.setKeyframe(shape, attribute="frameExtension", time=f, value=v, inTangentType="linear", outTangentType="linear")
    for t in old:                       # re-key in place: the curve is never emptied
        if t not in (f0, f1):
            cmds.cutKey(plug, time=(t, t), clear=True)
    cmds.keyTangent(plug, inTangentType="linear", outTangentType="linear")
    cmds.setInfinity(plug, preInfinite="constant", postInfinite="constant")
    cmds.setAttr(shape + ".frameOffset", 0)
    if not cmds.getAttr(shape + ".useFrameExtension"):
        cmds.setAttr(shape + ".useFrameExtension", 1)


def set_image_path(shape, first_image):
    cmds.setAttr(_shape(shape) + ".imageName", first_image, type="string")


# ---------------------------------------------------------------- camera planes
def _aperture(camera):
    cs = _cam_shape(camera)
    return cmds.getAttr(cs + ".horizontalFilmAperture"), cmds.getAttr(cs + ".verticalFilmAperture")


def best_height(camera, aspect):
    hfa, vfa = _aperture(camera)
    return min(vfa, hfa / max(aspect, 1e-6))


def set_cam_size(shape, camera, aspect, size_pct):
    """Size as % of 'Best' fit; keeps the clip's shape."""
    shape = _shape(shape)
    h = best_height(camera, aspect) * size_pct / 100.0
    cmds.setAttr(shape + ".fit", 4)
    cmds.setAttr(shape + ".sizeY", h)
    cmds.setAttr(shape + ".sizeX", h * aspect)


def set_cam_position(shape, camera, aspect, size_pct, pos_pct):
    """-100 = against the left of the gate, 0 = centred, 100 = against the right."""
    hfa, _ = _aperture(camera)
    w = best_height(camera, aspect) * size_pct / 100.0 * aspect
    room = max(0.0, (hfa - w) / 2.0)
    cmds.setAttr(_shape(shape) + ".offsetX", room * pos_pct / 100.0)


def cam_position_pct(shape, camera, aspect, size_pct):
    hfa, _ = _aperture(camera)
    w = best_height(camera, aspect) * size_pct / 100.0 * aspect
    room = max(1e-6, (hfa - w) / 2.0)
    return max(-100.0, min(100.0, cmds.getAttr(_shape(shape) + ".offsetX") / room * 100.0))


# ---------------------------------------------------------------- free planes
def _cam_matrix(camera):
    return cmds.xform(camera, q=True, worldSpace=True, matrix=True)


def _vfov(camera):
    cs = _cam_shape(camera)
    vfa = cmds.getAttr(cs + ".verticalFilmAperture") * 25.4
    fl = cmds.getAttr(cs + ".focalLength")
    return 2.0 * math.atan(vfa / 2.0 / fl)


def _mul(m, v):
    # row-vector convention used by Maya matrices
    x, y, z = v
    return (x * m[0] + y * m[4] + z * m[8] + m[12], x * m[1] + y * m[5] + z * m[9] + m[13], x * m[2] + y * m[6] + z * m[10] + m[14])


def place_free(shape, camera, aspect, view):
    """Put a free plane in the camera's view: view = {x, y (fractions of half the frame), d (distance), size (% of frame height)}."""
    shape = _shape(shape)
    tr = _transform(shape)
    d = max(0.01, float(view.get("d", 20.0)))
    fh = 2.0 * d * math.tan(_vfov(camera) / 2.0)
    h = fh * float(view.get("size", 33.0)) / 100.0
    cmds.setAttr(shape + ".fit", 4)
    cmds.setAttr(shape + ".height", h)
    cmds.setAttr(shape + ".width", h * aspect)
    m = _cam_matrix(camera)
    x = float(view.get("x", 0.0)) * fh / 2.0
    y = float(view.get("y", 0.0)) * fh / 2.0
    pos = _mul(m, (x, y, -d))
    old = cmds.xform(tr, q=True, worldSpace=True, rotation=True)
    cmds.xform(tr, worldSpace=True, matrix=m)
    cmds.xform(tr, worldSpace=True, translation=pos)
    _closest_rotation(tr, old)
    for a in ("sx", "sy", "sz"):
        cmds.setAttr(tr + "." + a, 1)


def free_view(shape, camera):
    """Where a free plane sits in the camera's view now (x, y, d)."""
    shape = _shape(shape)
    tr = _transform(shape)
    p = cmds.xform(tr, q=True, worldSpace=True, translation=True)
    m = _cam_matrix(camera)
    # inverse of a rigid matrix: rotate by transpose
    t = (p[0] - m[12], p[1] - m[13], p[2] - m[14])
    lx = t[0] * m[0] + t[1] * m[1] + t[2] * m[2]
    ly = t[0] * m[4] + t[1] * m[5] + t[2] * m[6]
    lz = t[0] * m[8] + t[1] * m[9] + t[2] * m[10]
    sx = math.sqrt(m[0] ** 2 + m[1] ** 2 + m[2] ** 2) or 1.0
    lx, ly, lz = lx / sx / sx, ly / sx / sx, lz / sx / sx
    d = max(0.01, -lz)
    fh = 2.0 * d * math.tan(_vfov(camera) / 2.0)
    return {"x": lx / (fh / 2.0), "y": ly / (fh / 2.0), "d": d}


def _closest_rotation(tr, old):
    """Pick the Euler equivalent nearest the old rotation so keys never spin."""
    r = cmds.getAttr(tr + ".rotate")[0]
    cands = [r, (r[0] + 180.0, 180.0 - r[1], r[2] + 180.0)]
    best = None
    for c in cands:
        c = [c[i] + 360.0 * round((old[i] - c[i]) / 360.0) for i in range(3)]
        dist = sum((c[i] - old[i]) ** 2 for i in range(3))
        if best is None or dist < best[0]:
            best = (dist, c)
    cmds.setAttr(tr + ".rotate", *best[1])


def key_transform(shape):
    tr = _transform(_shape(shape))
    cmds.setKeyframe(tr, attribute=["translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ"])
    try:
        cmds.filterCurve([tr + ".rotateX", tr + ".rotateY", tr + ".rotateZ"], filter="euler")
    except Exception:
        pass


# ---------------------------------------------------------------- keys on controls
def plugs_for(shape, control, kind):
    shape = _shape(shape)
    if control == "opacity":
        return [shape + ".alphaGain"]
    if kind == "cam":
        return {"depth": [shape + ".depth"], "pos": [shape + ".offsetX"], "size": [shape + ".sizeX", shape + ".sizeY"]}[control]
    tr = _transform(shape)
    if control == "size":
        return [shape + ".width", shape + ".height"]
    return [tr + "." + a for a in ("translateX", "translateY", "translateZ")]


def key_state(plugs):
    """'none' | 'keyed' (keys elsewhere) | 'onkey' (key on this frame)."""
    f = cmds.currentTime(q=True)
    any_keys = False
    for p in plugs:
        n = cmds.keyframe(p, q=True, keyframeCount=True) or 0
        if n:
            any_keys = True
            if cmds.keyframe(p, q=True, time=(f, f), keyframeCount=True):
                return "onkey"
    return "keyed" if any_keys else "none"


def set_key(plugs):
    for p in plugs:
        node, attr = p.split(".", 1)
        cmds.setKeyframe(node, attribute=attr)


def after_change(plugs):
    """Behave like Maya after a value change: Auto Key keys channels that already have keys."""
    st = key_state(plugs)
    if st != "none" and cmds.autoKeyframe(q=True, state=True):
        set_key(plugs)
        return "onkey"
    return "changed" if st != "none" else "none"


def step_key(plugs, forward=True):
    f = cmds.currentTime(q=True)
    times = set()
    for p in plugs:
        times.update(cmds.keyframe(p, q=True, timeChange=True) or [])
    times = sorted(times)
    nxt = [t for t in times if t > f + 1e-6] if forward else [t for t in times if t < f - 1e-6]
    if nxt:
        cmds.currentTime(nxt[0] if forward else nxt[-1])


def _frame_height(camera, d):
    return 2.0 * d * math.tan(_vfov(camera) / 2.0)


def free_size_pct(shape, camera):
    shape = _shape(shape)
    d = free_view(shape, camera)["d"]
    return cmds.getAttr(shape + ".height") / max(1e-6, _frame_height(camera, d)) * 100.0


def set_free_size(shape, camera, aspect, pct):
    shape = _shape(shape)
    d = free_view(shape, camera)["d"]
    h = _frame_height(camera, d) * pct / 100.0
    cmds.setAttr(shape + ".height", h)
    cmds.setAttr(shape + ".width", h * aspect)


def set_free_distance(shape, camera, d):
    """Slide a free plane toward/away from the camera along its line of sight; it keeps
    its spot and its size in the view."""
    shape = _shape(shape)
    tr = _transform(shape)
    v = free_view(shape, camera)
    k = max(0.01, d) / max(1e-6, v["d"])
    m = _cam_matrix(camera)
    p = cmds.xform(tr, q=True, worldSpace=True, translation=True)
    c = (m[12], m[13], m[14])
    cmds.xform(tr, worldSpace=True, translation=[c[i] + (p[i] - c[i]) * k for i in range(3)])
    for a in ("width", "height"):
        cmds.setAttr(shape + "." + a, cmds.getAttr(shape + "." + a) * k)



# ---------------------------------------------------------------- switching type / camera
def cam_plane_view(shape, camera):
    """Where a camera plane sits in the view: x, y (fractions of half the frame height),
    d (depth), size (% of frame height)."""
    shape = _shape(shape)
    _, vfa = _aperture(camera)
    half = vfa / 2.0
    return {"x": cmds.getAttr(shape + ".offsetX") / half, "y": cmds.getAttr(shape + ".offsetY") / half,
            "d": cmds.getAttr(shape + ".depth"), "size": cmds.getAttr(shape + ".sizeY") / vfa * 100.0}


def _set_cam_view(shape, camera, aspect, view):
    shape = _shape(shape)
    _, vfa = _aperture(camera)
    h = vfa * view.get("size", 100.0) / 100.0
    cmds.setAttr(shape + ".fit", 4)
    cmds.setAttr(shape + ".sizeY", h)
    cmds.setAttr(shape + ".sizeX", h * aspect)
    cmds.setAttr(shape + ".offsetX", view.get("x", 0.0) * vfa / 2.0)
    cmds.setAttr(shape + ".offsetY", view.get("y", 0.0) * vfa / 2.0)
    cmds.setAttr(shape + ".depth", view.get("d", 100.0))


def placement_keys(shape, kind):
    """Plugs on this plane's placement that have keys (set by the user in Maya)."""
    shape = _shape(shape)
    if kind == "cam":
        plugs = [shape + "." + a for a in ("depth", "offsetX", "offsetY", "sizeX", "sizeY")]
    else:
        tr = _transform(shape)
        plugs = [tr + "." + a for a in ("translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ",
                                        "scaleX", "scaleY", "scaleZ")] + [shape + ".width", shape + ".height"]
    return [p for p in plugs if cmds.keyframe(p, q=True, keyframeCount=True)]


def rebuild_plane(shape, old_kind, old_cam, kind, cam, aspect):
    """Make the plane again as `kind` on `cam`, at the same spot and size in the view.
    Image Number keys are set again by the caller. Keys the user set on the placement
    carry over only camera -> camera (same attributes); the new plane gets the old name."""
    shape = _shape(shape)
    old_tr = _transform(shape)
    name = old_tr.split("|")[-1].split("->")[-1]
    img = cmds.getAttr(shape + ".imageName")
    vis = cmds.getAttr(old_tr + ".visibility")
    if old_kind == "cam":
        view = cam_plane_view(shape, old_cam)
    else:
        view = free_view(shape, old_cam)
        view["size"] = free_size_pct(shape, old_cam)
    if kind == "cam":
        tr, new = cmds.imagePlane(camera=cam, fileName=img)
        cmds.setAttr(new + ".displayOnlyIfCurrent", 1)
    else:
        tr, new = cmds.imagePlane(fileName=img)
    new = _shape(tr)
    cmds.setAttr(new + ".imageName", img, type="string")
    if kind == "cam":
        _set_cam_view(new, cam, aspect, view)
    else:
        place_free(new, cam, aspect, view)
    if old_kind == "cam" and kind == "cam":
        for a in ("depth", "offsetX", "offsetY", "sizeX", "sizeY"):
            if cmds.keyframe(shape + "." + a, q=True, keyframeCount=True):
                cmds.copyKey(shape, attribute=a)
                cmds.pasteKey(new, attribute=a, option="replace")
    meta = get_meta(shape)
    remove_plane(shape)
    tr = _transform(new)
    tr = cmds.rename(tr, _unique(name))
    new = _shape(tr)
    cmds.setAttr(tr + ".visibility", vis)
    if meta:
        set_meta(new, meta)
    return new
