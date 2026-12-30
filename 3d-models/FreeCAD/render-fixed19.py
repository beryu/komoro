"""Render the temporary CAD meshes written by fixed19.py with Blender 5."""
from pathlib import Path
import json
import bpy as b

out = Path(__file__).resolve().parent / "generated/fixed19"
from mathutils import Vector

b.ops.wm.read_factory_settings(use_empty=True)
s = b.context.scene
s.render.engine = "CYCLES"
s.cycles.samples = 9
s.cycles.use_denoising = True
s.render.resolution_x = 1280
s.render.resolution_y = 840
s.render.resolution_percentage = 100
s.world = b.data.worlds.new("Studio")
s.world.use_nodes = True
s.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.53, 0.62, 0.8, 1)
s.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.48


def mat(rgb, metal=0, rough=0.36):
    m = b.data.materials.new("Finish")
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs[0].default_value = (*rgb, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    return m


ivory = mat((0.77, 0.8, 0.84))
silver = mat((0.54, 0.57, 0.60), 0.91, 0.24)
parts = {}
for n, m in dict(
    Tray=ivory,
    Cover=mat((0.055, 0.27, 0.34)),
    Bearings=silver,
    BearingScrews=mat((0.28, 0.32, 0.37), 0.80, 0.27),
    Holders=mat((0.055, 0.36, 0.39)),
    Screws=silver,
    Inserts=mat((0.86, 0.46, 0.11), 0.72, 0.29),
    Ball=mat((0.41, 0.45, 0.52), 0.82, 0.22),
    SensorPCB=mat((0.05, 0.44, 0.22)),
    Lens=mat((0.025, 0.055, 0.09), 0.35, 0.16),
    Connector=mat((0.9, 0.74, 0.39)),
    LensMountA=ivory,
    LensMountB=ivory,
    TopPlate=ivory,
    KeyboardPCB=mat((0.08, 0.14, 0.19)),
).items():
    b.ops.wm.stl_import(filepath="/tmp/komoro19-" + n + ".stl")
    o = b.context.object
    parts[n] = o
    o.data.materials.append(m)
    if n == "Ball":
        for f in o.data.polygons:
            f.use_smooth = True
    else:
        bev = o.modifiers.new("Edge", "BEVEL")
        bev.width = 0.095
        bev.segments = 3
        bev.harden_normals = True
        o.modifiers.new("Normals", "WEIGHTED_NORMAL")
b.ops.mesh.primitive_plane_add(size=1400, location=(0, 0, -0.05))
b.context.object.data.materials.append(mat((0.16, 0.20, 0.25)))


def aim(o, t):
    o.rotation_euler = (Vector(t) - o.location).to_track_quat("-Z", "Y").to_euler()


for p, w, d in [
    ((-35, -24, 62), 62000, 46),
    ((36, -14, 37), 24000, 24),
    ((4, 38, 55), 55000, 32),
]:
    b.ops.object.light_add(type="AREA", location=p)
    o = b.context.object
    aim(o, (0, 0, 5))
    o.data.energy = w
    o.data.shape = "DISK"
    o.data.size = d
b.ops.object.camera_add()
cam = b.context.object
s.camera = cam
cam.data.type = "ORTHO"


def shot(n, pos, target, scale):
    cam.location = pos
    aim(cam, target)
    cam.data.ortho_scale = scale
    s.render.filepath = str(out / (n + ".png"))
    b.ops.render.render(write_still=True)


b.ops.object.select_all(action="DESELECT")
for name, obj in parts.items():
    obj.name = name
    obj.select_set(True)
    obj.scale = (0.001,) * 3

b.ops.export_scene.gltf(
    filepath=str(out / "Komoro-Fixed19.glb"),
    export_apply=False,
    use_selection=True,
    export_format="GLB",
)
for obj in parts.values():
    obj.scale = (1,) * 3
shot("right", (0, -65, 145), (2, 32, 4), 156)
parts["TopPlate"].hide_render = True
shot("mount", (-27, 84, 30), (-20, 69, 5), 20)
parts["TopPlate"].hide_render = False
shot("main", (-14, -64, 74), (4, 0, 7), 58)
shot("slope", (65, -58, 44), (9, 0, 8), 45)
shot("top", (3, -0.1, 70), (3, 0, 6), 49)
for n in ["Screws", "Cover", "Ball"]:
    parts[n].hide_render = True
shot("open", (-29, -55, 88), (4, 0, 5), 53)

for n in ["Tray", "Cover"]:
    parts[n].hide_render = True
    b.ops.wm.stl_import(filepath="/tmp/komoro19-section" + n + ".stl")
    b.context.object.data.materials.append(parts[n].data.materials[0])
for n in [
    "TopPlate",
    "KeyboardPCB",
    "Inserts",
    "BearingScrews",
    "Holders",
    "Bearings",
    "Connector",
]:
    parts[n].hide_render = True
parts["Ball"].hide_render = False
s.render.resolution_y = 650
shot("section", (5, -65, 10), (5, 0, 10), 48)

# Centered ball at the first upward contact with the cover.
import math
from mathutils import Quaternion

capture = json.loads((out / "capture.json").read_text())
parts["Ball"].location.z = capture["travel_to_cover_mm"]["upward"]
cam.rotation_euler = (
    cam.rotation_euler.to_quaternion() @ Quaternion((0, 0, 1), math.pi)
).to_euler()
s.render.filepath = str(out / "inverted.png")
b.ops.render.render(write_still=True)

# Align the actual carrier, bearing and screw on their common axis.
for o in s.objects:
    if o.type == "MESH" and o.name != "Plane":
        o.hide_render = True
components = {}
for n, src in [("Holder", "Holders"), ("Race", "Bearings"), ("Screw", "BearingScrews")]:
    b.ops.wm.stl_import(filepath="/tmp/komoro19-single" + n + ".stl")
    obj = b.context.object
    obj.data.materials.append(parts[src].data.materials[0])
    components[n] = obj
    bevel = obj.modifiers.new("Illustration", "BEVEL")
    bevel.width = 0.027
    bevel.segments = 2
    obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
s.render.resolution_y = 830
s.cycles.samples = 16
shot("holder", (16, -12, 12), (0, 0, 2.8), 11)
components["Screw"].location.y = -6.7
components["Race"].location.z = 4.1
shot("assembly", (21, -13, 14), (0, -3.0, 4.7), 17.5)
