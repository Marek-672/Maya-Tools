"""A small stand-in for maya.cmds: enough of a scene (cameras, audio, image planes, keys)
to run the whole MKReference window without Maya. Not a Maya emulator: undo is not modelled."""
import itertools
import math

_n = itertools.count(1)
NODES = {}          # long name -> dict(type, attrs, uuid, keys)
OPT = {}
STATE = {}


def _reset():
    NODES.clear()
    OPT.clear()
    STATE.update(time=1001.0, sel=[], project="/tmp", scene="", autokey=False, min=1001, max=1100, answers=[])
    for name, startup in (("shotCam1", False), ("shotCam2", False), ("persp", True), ("top", True)):
        _add("|" + name, "transform", tx=0.0, ty=0.0, tz=20.0)
        _add("|%s|%sShape" % (name, name), "camera", horizontalFilmAperture=1.417, verticalFilmAperture=0.945,
             focalLength=35.0, nearClipPlane=0.1, farClipPlane=10000.0, renderable=not startup, startup=startup)


def _add(path, typ, **attrs):
    attrs.setdefault("visibility", True)
    NODES[path] = {"type": typ, "attrs": attrs, "uuid": "U%d" % next(_n), "keys": {}}
    return path


def _add_audio(name, filename, offset):
    _add("|" + name, "audio", filename=filename, offset=offset, mute=False, sourceStart=0.0, sourceEnd=0.0)


def _find(n):
    if n in NODES:
        return n
    hits = [p for p in NODES if p.split("|")[-1] == n.split("|")[-1]]
    if not hits:
        raise ValueError("No object matches name: %s" % n)
    return hits[0]


def _split(plug):
    node, attr = plug.split(".", 1)
    return NODES[_find(node)], attr


SHORT = {"sx": "scaleX", "sy": "scaleY", "sz": "scaleZ", "tx": "translateX"}


def objExists(n):
    try:
        _find(n)
        return True
    except ValueError:
        return False


def nodeType(n):
    return NODES[_find(n)]["type"]


objectType = nodeType


def ls(*a, **k):
    if k.get("selection"):
        return list(STATE["sel"])
    if k.get("uuid"):
        return [NODES[_find(a[0])]["uuid"]]
    t = k.get("type")
    out = [p for p in NODES if t is None or NODES[p]["type"] == t]
    return out if k.get("long") else [p.split("|")[-1] for p in out]


def select(*a, **k):
    STATE["sel"] = [_find(x) for x in a]


def listRelatives(n, parent=False, shapes=False, fullPath=False, type=None, **k):
    p = _find(n)
    if parent:
        out = [p.rsplit("|", 1)[0]]
    else:
        out = [q for q in NODES if q.rsplit("|", 1)[0] == p and (type is None or NODES[q]["type"] == type)]
    out = [q for q in out if q]
    return (out if fullPath else [q.split("|")[-1] for q in out]) or None


def camera(n, q=False, startupCamera=False, **k):
    p = _find(n)
    if NODES[p]["type"] != "camera":
        p = listRelatives(p, shapes=True, fullPath=True)[0]
    return NODES[p]["attrs"].get("startup", False)


def getAttr(plug, **k):
    d, a = _split(plug)
    a = SHORT.get(a, a)
    if a == "rotate":
        return [tuple(d["attrs"].get("rotate", (0.0, 0.0, 0.0)))]
    ks = d["keys"].get(a)
    if ks:
        t = STATE["time"]
        ts = sorted(ks)
        if t <= ts[0]:
            return ks[ts[0]]
        if t >= ts[-1]:
            return ks[ts[-1]]
        for x, y in zip(ts, ts[1:]):
            if x <= t <= y:
                return ks[x] + (ks[y] - ks[x]) * (t - x) / float(y - x)
    return d["attrs"].get(a, {"alphaGain": 1.0, "scaleX": 1.0, "scaleY": 1.0, "scaleZ": 1.0}.get(a, 0.0))


def setAttr(plug, *v, **k):
    d, a = _split(plug)
    d["attrs"][SHORT.get(a, a)] = v[0] if len(v) == 1 else tuple(v)


def addAttr(n, longName=None, **k):
    NODES[_find(n)]["attrs"][longName] = ""


def attributeQuery(a, node=None, exists=False):
    return a in NODES[_find(node)]["attrs"]


def imagePlane(camera=None, fileName=None, **k):
    i = 1
    while objExists("imagePlane%d" % i):
        i += 1
    tr = "|imagePlane%d" % i
    _add(tr, "transform")
    _add("%s|imagePlaneShape%d" % (tr, i), "imagePlane", imageName=fileName, depth=100.0, sizeX=1.0, sizeY=1.0,
         width=10.0, height=5.0, offsetX=0.0, offsetY=0.0, alphaGain=1.0, camera=camera)
    return ["imagePlane%d" % i, "imagePlaneShape%d" % i]


def rename(n, new):
    p = _find(n)
    q = p.rsplit("|", 1)[0] + "|" + new
    for k in list(NODES):
        if k == p or k.startswith(p + "|"):
            NODES[q + k[len(p):]] = NODES.pop(k)
    return new


def delete(*names):
    for n in names:
        p = _find(n)
        for k in [k for k in NODES if k == p or k.startswith(p + "|")]:
            del NODES[k]


def listConnections(*a, **k):
    return None


def disconnectAttr(*a):
    pass


def setKeyframe(n, attribute=None, time=None, value=None, **k):
    d = NODES[_find(n)]
    for a in attribute if isinstance(attribute, (list, tuple)) else [attribute]:
        t = STATE["time"] if time is None else time
        d["keys"].setdefault(a, {})[t] = d["attrs"].get(a, 0.0) if value is None else value


def cutKey(plug, time=None, **k):
    d, a = _split(plug)
    if time is None:
        d["keys"].pop(a, None)
    else:
        d["keys"][a] = {t: v for t, v in d["keys"].get(a, {}).items() if not time[0] <= t <= time[1]}


def keyframe(plug, q=False, keyframeCount=False, time=None, timeChange=False, valueChange=False, **k):
    d, a = _split(plug)
    ks = d["keys"].get(a, {})
    ts = [t for t in sorted(ks) if time is None or time[0] <= t <= time[1]]
    return len(ts) if keyframeCount else ([ks[t] for t in ts] if valueChange else ts)


def keyTangent(*a, **k):
    pass


setInfinity = filterCurve = undoInfo = copyKey = pasteKey = keyTangent


def xform(n, q=False, worldSpace=False, matrix=None, translation=None, rotation=None):
    d = NODES[_find(n)]["attrs"]
    m = d.setdefault("_m", [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, d.get("tx", 0.0), d.get("ty", 0.0), d.get("tz", 0.0), 1.0])
    if q:
        return list(m) if matrix else (m[12:15] if translation else [0.0, 0.0, 0.0])
    if matrix:
        d["_m"] = list(matrix)
    if translation:
        d["_m"][12:15] = list(translation)


def exactWorldBoundingBox(*a, **k):
    return [1e20, 1e20, 1e20, -1e20, -1e20, -1e20] if "shotAudio" in str(a) else [-1, -1, -1, 1, 1, 1]


def currentTime(*a, **k):
    if a:
        STATE["time"] = float(a[0])
    return STATE["time"]


def currentUnit(**k):
    return "film"


def playbackOptions(q=False, **k):
    return STATE["min"] if "min" in k else STATE["max"]


def autoKeyframe(**k):
    return STATE["autokey"]


def optionVar(exists=None, q=None, stringValue=None, **k):
    if exists is not None:
        return exists in OPT
    if stringValue:
        OPT[stringValue[0]] = stringValue[1]
        return None
    return OPT.get(q)


def file(q=False, sceneName=False, shortName=False, **k):
    return STATE["scene"].split("/")[-1] if shortName else STATE["scene"]


def workspace(q=False, rootDirectory=False, fileRuleEntry=None):
    return "sourceimages" if fileRuleEntry else STATE["project"]


def scriptJob(event=None, exists=None, kill=None, **k):
    return next(_n) if event else False


def evalDeferred(fn, **k):
    if callable(fn):
        fn()


def getPanel(**k):
    return ""


def timeControl(*a, **k):
    return ""


def about(**k):
    return "2024"


def confirmDialog(**k):
    a = STATE["answers"].pop(0) if STATE["answers"] else k.get("defaultButton")
    return k["button"][a] if isinstance(a, int) else a


def sound(*a, **k):
    return 0.0


_reset()
