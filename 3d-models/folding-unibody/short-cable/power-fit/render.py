"""Render the cover-off power assembly and the exposed wire channel in Blender."""
import json
import os
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get('POWER_FIT_OUTPUT', HERE))
SCALE = .001
bpy.ops.wm.read_factory_settings(use_empty=True)
data = json.loads((OUT / 'scene.json').read_text())


def material(name, hex_color, emission=False):
    rgb = [int(hex_color[i:i+2], 16) / 255 for i in (0, 2, 4)]
    linear = tuple(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in rgb)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*linear, 1)
    mat.use_nodes = True
    mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (*linear, 1)
    if emission:
        shader = mat.node_tree.nodes.new('ShaderNodeEmission')
        shader.inputs['Color'].default_value = (*linear, 1)
        mat.node_tree.links.new(shader.outputs[0], mat.node_tree.nodes.get('Material Output').inputs[0])
    return mat


def collection(scene, name):
    coll = bpy.data.collections.new(name)
    scene.collection.children.link(coll)
    return coll


parts = {}
palette = {}
for name, item in data.items():
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([[SCALE*k for k in v] for v in item['verts']], [], item['faces'])
    mesh.update()
    if item['color'] not in palette:
        palette[item['color']] = material(item['color'], item['color'], item['group'] == 'Interferences')
    mesh.materials.append(palette[item['color']])
    if finish := item.get('underside_highlight'):
        mesh.materials.append(material(name + ' Retainer', finish))
        for face in mesh.polygons:
            if face.center.z < 14.79*SCALE:
                face.material_index = 1
    obj = bpy.data.objects.new(name, mesh)
    obj['CAD group'] = item['group']
    parts[name] = obj

ink = material('Caption ink', '263649', True)
pink = material('Interference annotation', 'd91843', True)
paper = material('Backdrop', 'b4c4ce')


def aimed(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def shot(name, filename, focus, offset, width, keep, title, subtitle, labels, poses=None):
    scene = bpy.data.scenes.new(name)
    bpy.context.window.scene = scene
    groups = {}
    for part, obj in parts.items():
        group = data[part]['group']
        if keep(group, part):
            if group not in groups:
                groups[group] = collection(scene, group)
            if poses and part in poses:
                obj = obj.copy()
                obj.matrix_world = poses[part]
            groups[group].objects.link(obj)
    studio = collection(scene, 'Studio')
    mesh = bpy.data.meshes.new('Ground')
    mesh.from_pydata([(-1,-1,-.0014), (1,-1,-.0014), (1,1,-.0014), (-1,1,-.0014)], [], [(0,1,2,3)])
    floor = bpy.data.objects.new('Ground', mesh)
    mesh.materials.append(paper)
    studio.objects.link(floor)

    scene.world = bpy.data.worlds.new('Neutral studio')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (.66, .76, .9, 1)
    bg.inputs[1].default_value = .35
    for label, loc, energy, size in (
            ('Key', (-.085, .01, .13), 1.1, .10),
            ('Fill', (.055, .15, .13), .65, .093),
            ('Rim', (.13, .02, .08), .85, .12)):
        lamp = bpy.data.lights.new(label, 'AREA')
        lamp.energy = energy
        lamp.shape = 'DISK'
        lamp.size = size
        obj = bpy.data.objects.new(label, lamp)
        studio.objects.link(obj)
        obj.location = loc
        aimed(obj, (.01, .044, .005))

    cam_data = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cam_data)
    studio.objects.link(cam)
    cam.location = Vector(focus) * SCALE + Vector(offset).normalized() * .18
    forward = Vector(offset).normalized()
    right = Vector((0, 1, 0))
    right = (right - forward * right.dot(forward)).normalized()
    up = forward.cross(right)
    cam.rotation_euler = Matrix((right, up, forward)).transposed().to_euler()
    cam_data.clip_start = .005
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = width*SCALE
    scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1680
    scene.render.resolution_y = 1100
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.25
    scene.render.filepath = str(OUT / filename)
    scene.view_layers[0].update()

    captions = collection(scene, 'Annotations')
    screen_width = cam_data.ortho_scale
    screen_height = screen_width * scene.render.resolution_y / scene.render.resolution_x

    def screen(u, v):
        return cam.matrix_world @ Vector(((u-.5)*screen_width, (v-.5)*screen_height, -.06))

    def caption(text, u, v, size, mat=ink):
        body = bpy.data.curves.new(text, 'FONT')
        body.body = text
        body.size = size * screen_width
        obj = bpy.data.objects.new(text, body)
        captions.objects.link(obj)
        obj.location = screen(u, v)
        obj.rotation_euler = cam.rotation_euler
        obj.data.materials.append(mat)
        obj.visible_shadow = False

    def line(start, end, mat):
        curve = bpy.data.curves.new('Leader', 'CURVE')
        curve.dimensions = '3D'
        curve.bevel_depth = screen_width*.00065
        spline = curve.splines.new('POLY')
        spline.points.add(1)
        for p, q in zip(spline.points, (start, end)):
            p.co = (*screen(*q), 1)
        obj = bpy.data.objects.new('Leader', curve)
        captions.objects.link(obj)
        obj.data.materials.append(mat)
        obj.visible_shadow = False

    caption(title, .035, .936, .027)
    caption(subtitle, .035, .897, .0135)
    for label, uv, point, mat in labels:
        xy = world_to_camera_view(scene, cam, Vector(point)*SCALE)
        caption(label, *uv, .014, mat)
        line((uv[0], uv[1]-.011), (xy.x, xy.y), mat)

    # Open the saved Blender scene in the inspection camera.
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            area.spaces.active.region_3d.view_perspective = 'CAMERA'
            area.spaces.active.clip_start = .001
    return scene


if __name__ == '__main__':
    assembly = shot('01 Assembly - covers removed', 'assembly-cover-off.png',
        (14, 43, 5), (.36, -.16, 1), 105,
        lambda g, n: g not in ('Interferences', 'Cover_interferences', 'Diagnostic') and n != 'Trackball',
        'C / INTERNAL POWER', 'Right tray, cover off  |  installed position  |  nominal component models',
        [('J1  Disconnect', (.14,.63), (-7.5,24,8.3), ink),
         ('U1  5 V boost', (.335,.63), (-7.1,31.9,8.75), ink),
         ('F1  PTC', (.55,.66), (-5.6,56.8,7.6), ink),
         ('D1  Schottky', (.55,.725), (-12.05,54.3,7.1), ink),
         ('SW1  EN switch', (.74,.68), (-13.3,65.2,12.5), ink),
         ('BT1  AAA + holder', (.365,.35), (10,42,17.2), ink),
         ('XIAO  5V / GND', (.69,.205), (33.5,66.5,10.9), ink)])
    routing = shot('02 Harness - cell and holder lifted', 'routing-cover-off.png',
        (5, 43, 5), (.20, 0, 1), 87,
        lambda g, n: g not in ('BT1', 'Recipient') and n not in ('Trackball', 'Right_keyboard_PCB', 'Trackball_sensor', 'Right_tray'),
        'C / WIRE ROUTING', 'Holder lifted; tray sectioned  |  pink: tray clash  /  purple: battery cover clash',
        [('Front transition', (.225,.746), (2.4,33.35,4.15), pink),
         ('Rear transition', (.699,.746), (2.4,61.0,4.15), pink),
         ('Battery + / return leads', (.12,.32), (2.8,12.2,8.4), ink),
         ('5 V and GND to XIAO', (.73,.35), (14,68.85,8.55), ink)])
    for scene in (assembly, routing):
        bpy.context.window.scene = scene
        bpy.ops.render.render(write_still=True, scene=scene.name)
    bpy.context.window.scene = assembly
    bpy.data.scenes.remove(bpy.data.scenes['Scene'])
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'power-assembly.blend'), compress=True)
