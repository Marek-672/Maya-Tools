"""0.9.0b31: display layer members followed after Start (Marek, 2026-12-02:
geometry put in a layer after Start stayed visible in the player when the
layer was turned off)."""
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(TESTS, "test_sync.py")).read().split("sys.path.insert")[0])
sys.path.insert(0, os.path.dirname(TESTS))
from bgcache import common, controller, scene, worker_assets


class FakeMaya(object):
    """Display layers as a dict: layer -> set of members."""
    def __init__(self, layers, nodes):
        self.layers = dict((k, set(v)) for k, v in layers.items())
        self.nodes = set(nodes)
        self.calls = []

    def ls(self, type=None):
        return ["defaultLayer"] + sorted(self.layers)

    def objExists(self, name):
        return name in self.layers or name in self.nodes or name == "defaultLayer"

    def createDisplayLayer(self, name, empty, noRecurse):
        self.layers[name] = set()
        self.calls.append(("create", name))

    def delete(self, name):
        del self.layers[name]
        self.calls.append(("delete", name))

    def editDisplayLayerMembers(self, layer, *args, **kw):
        if kw.get("query"):
            return sorted(self.layers.get(layer, ()))
        members = args[0]
        for others in self.layers.values():
            others.difference_update(members)
        if layer != "defaultLayer":
            self.layers[layer].update(members)
        self.calls.append(("members", layer, tuple(members)))


# ------------------------------------------------ your Maya: what's in each layer
mine = FakeMaya({"props_lyr": ["|cup"], "bg_lyr": ["|wall"]}, ["|cup", "|wall", "|lamp"])
real_cmds = scene.cmds
scene.cmds = mine
assert scene.display_layer_members() == {"bg_lyr": ["|wall"], "props_lyr": ["|cup"]}
print("ok: bgcache reads who's in each display layer (defaultLayer left out)")

ctl = controller.Controller()
ctl.session = common.new_session()
ctl.cfg = {"start": 1001, "end": 1048}
ctl._refresh_sent = {"_layer_members": scene.display_layer_members()}
sent, told = [], []
real_post = common.post_message
common.post_message = lambda session, msg: sent.append(msg)
ctl._tell_player = told.append
scene.display_layer_values = lambda: [["props_lyr.visibility", False], ["bg_lyr.visibility", True]]

ctl._send_layer_members()
assert sent == [], "nothing changed: nothing sent"
mine.layers["props_lyr"].add("|lamp")                 # Marek puts the lamp in the layer after Start
mine.layers["new_lyr"] = set(["|wall"])               # and makes a layer from the wall
mine.layers["bg_lyr"].discard("|wall")
ctl._send_layer_members()
msg = sent[-1]
assert msg["op"] == "layer_members" and msg["ranges"] == [[1001, 1048]]
assert msg["layers"] == {"props_lyr": ["|cup", "|lamp"], "new_lyr": ["|wall"], "bg_lyr": []}
assert ["props_lyr.visibility", False] in msg["values"] and "display layer" in told[-1]
ctl._send_layer_members()
assert len(sent) == 1, "sent once"
del mine.layers["new_lyr"]
ctl._send_layer_members()
assert sent[-1]["layers"] == {"new_lyr": None}
common.post_message = real_post
scene.cmds = real_cmds
print("ok: something put in a layer, a new layer and a deleted layer are sent once, with the layers' settings")

# ------------------------------------------------ the background Maya brings its copy in line
bg = FakeMaya({"props_lyr": ["|cup"], "bg_lyr": ["|wall"]}, ["|cup", "|wall", "|lamp"])
worker_assets.cmds = bg
setted, logged = [], []
worker_assets.log = logged.append


class W(worker_assets.AssetsWorkerMixin):
    pass


w = W()
w._set = lambda plug, value: setted.append((plug, value))
w.set_layer_members(msg["layers"], msg["values"])
E = bg.layers
assert E["props_lyr"] == set(["|cup", "|lamp"]) and E["new_lyr"] == set(["|wall"]) and E["bg_lyr"] == set()
assert ("create", "new_lyr") in bg.calls and ("props_lyr.visibility", False) in setted
assert "display layers followed" in logged[-1]
w.set_layer_members({"new_lyr": None, "ghost_lyr": ["|not_in_this_maya"]}, [])
assert "new_lyr" not in E and E["ghost_lyr"] == set()
print("ok: the background Maya moves the members, makes new layers, deletes gone ones, skips objects it hasn't got, "
      "then sets the layers' V: turning the layer off hides the lamp there too")

src = open(os.path.join(os.path.dirname(TESTS), "bgcache", "controller_refresh.py")).read()
assert "self._send_layer_members()" in src
assert 'sent["_layer_members"] = scene.display_layer_members()' in open(
    os.path.join(os.path.dirname(TESTS), "bgcache", "controller_scene.py")).read()
print("ok: Refresh also brings the layers' members across; the baseline is taken at Start and Reload scene")
