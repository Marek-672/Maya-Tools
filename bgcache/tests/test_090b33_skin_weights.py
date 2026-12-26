"""0.9.0b33: repainted skin weights show the orange note, and Refresh offers
Reload scene. One callback per skinCluster, all removed at the first weight
change (painting costs nothing after it), put back by the next reload."""
import os
import sys
import types

TESTS = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(TESTS, "test_sync.py")).read().split("sys.path.insert")[0])
sys.path.insert(0, os.path.dirname(TESTS))
from bgcache import common, controller, refreshing  # noqa: E402

added, removed, deferred = [], [], []
class Sel(object):
    def add(self, name): self.name = name
    def getDependNode(self, i): return self.name
class NodeMessage(object):
    kAttributeSet = 8
    @staticmethod
    def addAttributeChangedCallback(node, fn):
        added.append((node, fn)); return "cb_%s" % node
class Message(object):
    @staticmethod
    def removeCallback(cb): removed.append(cb)
om.MSelectionList, om.MNodeMessage, om.MMessage = Sel, NodeMessage, Message
cmds.ls = lambda *a, **k: ["skinA", "skinB"] if k.get("type") == "skinCluster" else []
maya.utils = types.SimpleNamespace(executeDeferred=lambda fn: deferred.append(fn))
sys.modules["maya.utils"] = maya.utils

ctl = controller.Controller()
ctl.session = common.new_session()
ctl.loading_since = None
ctl.structure_cb_ids, ctl._scene_events = ["other"], []
ctl._watch_skin_weights()
assert [n for n, _ in added] == ["skinA", "skinB"] and ctl.structure_cb_ids == ["other", "cb_skinA", "cb_skinB"]
print("ok: at Start (and every reload) one weight-change callback per skinCluster")

plug = lambda name: types.SimpleNamespace(name=lambda: name)
fn = added[0][1]
fn(NodeMessage.kAttributeSet, plug("skinA.envelope"))
fn(2, plug("skinA.weightList[3].weights[1]"))
assert ctl._scene_events == [] and ctl._skin_cb_ids
fn(NodeMessage.kAttributeSet, plug("skinA.weightList[3].weights[1]"))
assert ctl._scene_events == ["skin-weights"] and ctl._skin_cb_ids == []
fn(NodeMessage.kAttributeSet, plug("skinA.weightList[4].weights[1]"))       # straight out, nothing more
assert ctl._scene_events == ["skin-weights"]
assert len(deferred) == 1
deferred[0]()
assert removed == ["cb_skinA", "cb_skinB"] and ctl.structure_cb_ids == ["other"]
print("ok: the first weight change notes it once; every skin callback then goes (removed outside the callback)")

note = common.read_json(common.paths(ctl.session)["refresh_note"])
assert note["note"] == "Scene changed: skin weights changed", note
controller.structure = lambda: {}
ctl._structure = {}
import bgcache.controller_scene as cs
cs.structure = lambda: {}
assert ctl.changed_structure() == ["skin weights repainted"]
title, text = refreshing.question(ctl.changed_structure(), 40)
assert text.startswith("Skin weights repainted. To show that, the player has to reload the scene")
print("ok: the orange note says skin weights changed; Refresh asks to reload ('Skin weights repainted')")
