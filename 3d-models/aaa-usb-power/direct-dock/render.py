"""Render the direct-dock enclosure and the three keyboard arrangements."""
import json
import os
from pathlib import Path

import bpy as b
from mathutils import Vector

HERE = Path(__file__).resolve().parent
OUT = HERE / "generated"
VIEW = Path(os.environ["KOMORO_AAA_DOCK_MESHES"])
b.ops.wm.read_factory_settings(use_empty=True)
scene = b.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 18
scene.cycles.use_denoising = True
scene.world = b.data.worlds.new("Studio")
scene.world.use_nodes = True
background = scene.world.node_tree.nodes["Background"]
background.inputs["Color"].default_value = (0.67,0.75,0.83,1)
background.inputs["Strength"].default_value = 0.48


def material(name, rgb, metal=0):
    mat = b.data.materials.new(name)
    mat.diffuse_color = (*rgb,1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*rgb,1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = 0.41
    return mat


shell = material("Graphite",(.09,.128,.16))
cover = material("Slate",(.22,.30,.36))
keys = material("Keycaps",(.34,.39,.44))
dark = material("Insulating plastic",(.037,.048,.06))
metal = material("Metal",(.59,.65,.69),.8)
retainer = material("Internal retainer",(.13,.285,.36))
palette = {
    "Body":shell, "Lid":cover, "Clamp":retainer,
    "InternalScrews":metal,
    "ElectronicsClamp":retainer, "HolderClipA":retainer, "HolderClipB":retainer,
    "Holder":dark, "Terminals":metal,
    "Cell":material("AAA cell",(.79,.49,.15),.45), "PTC":material("PTC allowance",(.73,.61,.22)),
    "Boost":material("Boost module",(.065,.38,.22)), "Diode":dark,
    "PlugBody":dark, "PlugTip":metal, "PlugTail":dark, "Switch":dark, "Actuator":metal,
    "LeftBase":shell, "RightBase":shell, "LeftTop":cover, "RightTop":cover,
    "Keys":keys, "LeftKeys":keys, "FrontLid":cover, "RearLid":cover, "PowerCover":cover,
    "BallCover":cover, "Ball":material("Ball",(.57,.65,.72),.58), "CableCover":shell, "KeyboardFeet":dark, "PowerFeet":dark,
}


def load(stem,name):
    b.ops.wm.stl_import(filepath=str(VIEW / f"{stem}.stl"))
    obj = b.context.object
    obj.name = stem
    obj.data.materials.append(palette[name])
    if name == "Ball":
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj


names = ("Body","Lid","Clamp","InternalScrews",
         "ElectronicsClamp","HolderClipA","HolderClipB","Holder","Terminals","Cell",
         "PTC","Boost","Diode","PlugBody","PlugTip","PlugTail","Switch","Actuator")
parts = {n:load(n,n) for n in names}
parts["Lid"].location = (0,32,9)
# Export the exploded model at metre scale.
b.ops.object.select_all(action="DESELECT")
for obj in parts.values():
    obj.scale = (.001,)*3
    obj.location *= .001
    obj.select_set(True)
b.ops.export_scene.gltf(filepath=str(OUT/"komoro-aaa-direct.glb"),use_selection=True,export_format="GLB")
for obj in parts.values():
    obj.scale = (1,)*3
    obj.location *= 1000

b.ops.mesh.primitive_plane_add(size=1600,location=(0,0,-0.03))
floor = b.context.object
floor.data.materials.append(material("Studio floor",(.57,.64,.68)))
b.ops.object.camera_add()
camera=b.context.object
scene.camera=camera
camera.data.type="ORTHO"
camera.data.clip_end=2200

def aim(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()

lights=[]
for position,power,size in [((-85,-95,195),580000,150),((143,-35,127),320000,110),((0,151,150),300000,119)]:
    b.ops.object.light_add(type="AREA")
    light=b.context.object
    light.data.energy=power
    light.data.size=size
    lights.append((light,Vector(position)))


def shot(name, target, position, width, size):
    target=Vector(target)
    camera.location=target+Vector(position)
    aim(camera,target)
    for light,offset in lights:
        light.location=target+offset
        aim(light,target)
    camera.data.ortho_scale=width
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath=str(OUT/f"{name}.png")
    b.ops.render.render(write_still=True)


shot("interior",(48,17,8),(17,-123,185),158,(1400,950))
for obj in parts.values():
    obj.location = (0,0,0)
parts["Cell"].location.z = 11
shot("battery-access",(49,9,9),(24,-107,174),128,(1400,900))
views = json.loads((VIEW/"scenes.json").read_text())
for variant, setup in views.items():
    floor.location.z = setup["desk_z"] - 0.03
    for obj in parts.values():
        obj.location=setup["offset"]
    keyboard = []
    for name in setup["names"]:
        source = variant
        if variant=="Closed" and name not in ("LeftBase","LeftTop","LeftKeys"):
            source="Folding"
        keyboard.append(load(f"{source}-{name}",name))
    if variant == "Closed":
        shot("folded",(73,44,12),(79,110,160),225,(1300,890))
    else:
        shot(variant.lower(),(-3,44,5),(21,-96,210),344,(1400,850))
        if variant == "Folding":
            shot("rear-fit",(69,78,8),(0,-35,245),128,(1400,750))
            shot("desktop-fit",(65,75,7),(-105,-22,12),105,(1400,700))
    for obj in keyboard:
        b.data.objects.remove(obj,do_unlink=True)
