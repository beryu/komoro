"""Model and check the C power assembly. Run with FreeCAD's Python."""
import hashlib
from itertools import combinations
import json
from pathlib import Path
import runpy
import os

import FreeCAD as App
import Part

HERE = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get('POWER_FIT_SOURCE', HERE.parent / 'generated' / 'folding-unibody-rev-a.FCStd'))
OUT = Path(os.environ.get('POWER_FIT_OUTPUT', HERE))
V = App.Vector
RETAINED = globals().get('RETAINED', False)
routes = runpy.run_path(str(HERE.parent / 'c-design.py'))
source_shapes = globals().get('SOURCE_SHAPES')
source = App.openDocument(str(SOURCE)) if source_shapes is None else None
scene = App.newDocument('PowerFit') if source_shapes is None else None
geometry = {}
materials = {}
groups = {}
cad_groups = {}
wires = {}


def original(name):
    return (source.getObject(name).Shape if source_shapes is None else source_shapes[name]).copy()


def box(x, y, z, w, l, h):
    return Part.makeBox(w, l, h, V(x, y, z))


def cylinder(radius, length, start, direction=(0, 0, 1)):
    return Part.makeCylinder(radius, length, V(*start), V(*direction))


def add(group, name, shape, color):
    assert shape.isValid() and shape.Solids, name
    geometry[name] = shape
    materials[name] = color
    groups[name] = group
    if scene is None:
        return None
    if group not in cad_groups:
        cad_groups[group] = scene.addObject('App::DocumentObjectGroup', group)
    obj = scene.addObject('Part::Feature', name)
    obj.Shape = shape
    cad_groups[group].addObject(obj)
    if obj.ViewObject:
        obj.ViewObject.ShapeColor = tuple(int(color[i:i+2], 16)/255 for i in (0, 2, 4))
    return obj


def lead(name, color, points, radius=.43, net=None):
    route = routes['path'](points)
    shape = routes['tube'](route, radius)
    wires[name] = (net or name, route[0].Length, route[-1])
    add('Harness', name, shape, color)


def straight_between(start, stop, radius):
    delta = V(*stop) - V(*start)
    return Part.makeCylinder(radius, delta.Length, V(*start), delta)


def grouped(*shapes):
    return Part.makeCompound(shapes)


STEEL, GOLD, BLACK = 'a4abb4', 'dba84d', '252c35'
RAW, VIN, EN, GROUND, VBUS = 'd44e36', 'f18c23', '39afdb', '35475b', 'd72660'
add('Chassis', 'Right_tray', original('Print_right_tray'), 'cbd6df')
add('Chassis', 'Right_keyboard_PCB', original('Reference_right_PCB_reference'), '436a67')
add('Chassis', 'FFSD', original('Cable_ribbon_open'), 'a6a0bb')
add('Chassis', 'Trackball_sensor', original('Reference_Fixed19_SensorPCB'), '407563')
add('Chassis', 'Trackball', original('Reference_Trackball_visual_only'), '354959')
add('Recipient', 'XIAO_nRF52840_Plus', original('Reference_right_XIAO_reference'), '253532')
for pad, y, z in (('GND', 70.48, 7.1), ('5V', 73.02, 8.55)):
    add('Recipient', f'XIAO_{pad}_joint_reference',
        cylinder(.51, 1, (43, y, z), (1, 0, 0)), GOLD)

# GB-BH-4X1-WP is the existing modified-holder envelope. The contact
# shapes and terminals below are visual estimates inside that envelope.
add('BT1', 'Battery_holder_GB_BH_4X1_WP', original('Reference_AAA_holder_assumed'), BLACK)
add('BT1', 'AAA_cell', cylinder(5.25, 43.6, (10, 18.75, 12), (0, 1, 0)), 'c99754')
add('BT1', 'AAA_button_positive', cylinder(1.85, .9, (10, 62.35, 12), (0, 1, 0)), STEEL)
add('BT1', 'Holder_positive_contact', cylinder(2.1, .35, (10, 63.25, 12), (0, 1, 0)), STEEL)
add('BT1', 'Holder_negative_contact', cylinder(2.8, .25, (10, 18.5, 12), (0, 1, 0)), STEEL)

# U1 is shown component side up. With the 4/5/6 row toward the rear,
# the silk-side diagram maps to 4/5/6 from low to high X in this frame.
pads = {n: (x, y, 6.42)
        for row, y in (((3, 2, 1), 29.26), ((4, 5, 6), 34.34))
        for n, x in zip(row, (-9.74, -7.2, -4.66))}
pcb = box(-12.2, 28.05, 5.2, 10, 7.5, 1.1)
for n, (x, y, z) in pads.items():
    bore = cylinder(.40, 1.5, (x, y, 5.05))
    pcb = pcb.cut(bore)
    ring = cylinder(.66, .12, (x, y, 6.3)).cut(bore)
    add('U1', f'U1_pad_{n}', ring, GOLD)
add('U1', 'AE_XCL103_5V0_PCB', pcb, '248464')
add('U1', 'U1_mounting_tape', box(-11.85, 28.3, 4.7, 9.3, 7.0, .5), 'a3c9b5')
add('U1', 'XCL103_inductor_IC', box(-8.75, 30.65, 6.3, 2.5, 3.2, 1.05), BLACK)
add('U1', 'U1_passives', grouped(box(-11.15, 31.15, 6.3, 1.3, 2, .85),
                               box(-3.95, 30.4, 6.3, 1.1, 1.8, .75),
                               box(-5.7, 31.32, 6.3, .7, 1, .45)), 'baa680')

# F1 lies flat. 1S4 is a 2.6 mm by 3.5 mm axial body with a cathode band.
f1a, f1b = (-6.85, 62.4, 6.05), (-4.35, 62.4, 6.05)
add('F1', 'MF_R050_body', cylinder(3.95, 3.1, (-5.6, 56.8, 4.5)), 'd9aa3b')
add('F1', 'MF_R050_leads', grouped(
    straight_between((-6.85, 59.5, 6.05), f1a, .255),
    straight_between((-4.35, 59.5, 6.05), f1b, .255)), STEEL)
anode, cathode = (-12.05, 57.8, 5.8), (-12.05, 51.0, 5.8)
add('D1', 'Diode_1S4_body', cylinder(1.3, 3.5, (-12.05, 52.65, 5.8), (0, 1, 0)), BLACK)
add('D1', 'Diode_1S4_cathode_band', cylinder(1.31, .52, (-12.05, 52.78, 5.8), (0, 1, 0)), STEEL)
add('D1', 'Diode_1S4_leads', grouped(
    straight_between(anode, (-12.05, 56.15, 5.8), .32),
    straight_between(cathode, (-12.05, 52.65, 5.8), .32)), STEEL)

add('SW1', 'SS12D01G4_body', box(-14, 59.5, 9, 3.9, 8.8, 3.5), '343333')
add('SW1', 'SS12D01G4_shell', box(-14.03, 59.54, 9.12, .34, 8.72, 3.26), STEEL)
add('SW1', 'SS12D01G4_knob', box(-18, 64.15, 10, 4, 1.5, 2), BLACK)
shim = (box(-14.49, 59.52, 9.01, .45, 8.76, 3.46).cut(box(-15, 61.4, 9.5, 2, 5, 3))
        if RETAINED else original('Reference_Switch_shim'))
add('SW1', 'Switch_shim', shim, '89ad9b')
sw_en, sw_ground = (-8.8, 63.9, 10.45), (-8.8, 65.9, 10.45)
for i, y in enumerate((61.9, 63.9, 65.9), start=1):
    add('SW1', f'SW1_terminal_{i}', box(-10.15, y-.25, 10.30, 1.35, .50, .30), GOLD)

# A mated 2-circuit PicoBlade approximation, with a 1.25 mm pitch.
plug = [(-11.6, 23.575, 6.32), (-11.6, 24.825, 6.32)]
socket = [(-3.4, point[1], point[2]) for point in plug]
add('J1', 'PicoBlade_51047_0200', box(-11.6, 22.075, 4.7, 4.8, 4.25, 3.1), 'e8dcc0')
add('J1', 'PicoBlade_51021_0200', box(-6.8, 22.475, 4.95, 3.4, 3.45, 2.6), 'fbefd7')
add('J1', 'PicoBlade_latch', box(-8.1, 23.5, 7.8, 2.0, 1.15, .55), 'e8dcc0')

# Plans for five separate insulated conductors in the 5.3 mm channel.
# Source and load grounds stay separate across the removable J1.
lanes = [(8.55, 30.95, 63.1), (7.5, 32.0, 62.05), (6.45, 33.05, 61),
         (5.4, 34.1, 59.95), (4.35, 35.15, 58.95)]


def loom(index):
    x, front, rear = lanes[index]
    if RETAINED:
        x = 8.46 - index * 1.04
        front = 30.96 + index * 1.02
        rear = 63.05 - index * 1.02
        return [(-.35, front, 6.25), (1.92, front, 4.02), (x, front, 4.02),
                (x, rear, 4.02), (1.92, rear, 4.02), (-.35, rear, 6.25)]
    return [(-.35, front, 6.25), (2.55, front, 3.98), (x, front, 3.98),
            (x, rear, 3.98), (2.55, rear, 3.98), (-.35, rear, 6.25)]


def pigtail(pin, height):
    x, y, _ = pads[pin]
    return [pads[pin], (x, y, height)]


gnd_start, vbus_start = routes['ROUTES'][0][0], routes['ROUTES'][1][0]
vbus_return = [(-2.15, 63.1, 5.7), (-2.15, 67.35, 5.7),
               (-4.35, 67.35, 5.7), (-4.65, 67.35, 10.3), (-6.55, 68.82, 11.7)] if RETAINED else [
               (-2.15, 63.1, 5.7), (-2.15, 69.05, 5.7), (-4.8, 69.05, 5.7),
               (-5.65, 70.05, 9.9), (-6.55, 69.7, 11.7)]
lead('J1_to_XIAO_5V', VBUS, [socket[0], (-1.66, 23.575, 6.9), (-1.66, 30.95, 6.9),
                           *loom(0), *vbus_return, vbus_start])
lead('J1_to_XIAO_GND', GROUND, [socket[1], (-2.68, 24.825, 6.32), (-2.35, 26.5, 9.5), (-2.65, 31.8, 9.85),
                               *loom(1), (-2.1, 62.05, 7.75), (-7.1, 65.8, 7.75),
                               (-9.05, 67.55, 8.9), gnd_start])
for n, color, points in zip(('XIAO_GND', 'XIAO_5V'), (GROUND, VBUS), routes['ROUTES']):
    lead(n, color, points, net='J1_to_' + n)
lead('D1_to_U1_VIN', VIN, [*pigtail(6, 8.8), (-4.66, 33.05, 8.8), (-3.05, 33.05, 8.8), *loom(2),
                         (-3.5, 61, 8.5), (-9.95, 59, 8.5), (-10, 53.6, 8.5),
                         (-10, 50.1, 5.8), (-12.05, 50.1, 5.8), cathode])
lead('U1_to_SW1_EN', EN, [*pigtail(2, 9.5), (-4.65, 29.26, 10.6),
                         (-4.65, 34.1, 10.6), *loom(3), (-4.3, 59.95, 9.7),
                         (-5.3, 63.9, 10.45), sw_en])
lead('U1_to_SW1_GND', GROUND, [*pigtail(5, 10.1), (-6.8, 35.12, 10.1), (-2.75, 35.12, 9.5), *loom(4),
                             (-3.4, 58.95, 10.3), (-5.55, 62.8, 11.45),
                             (-6.2, 65.9, 11.4), sw_ground], net='source_ground')
lead('U1_to_J1_5V', VBUS, [*pigtail(4, 8.3), (-12.8, 34.34, 8.3),
                         (-13.6, 26.4, 7.2), (-13.75, 23.575, 6.32), plug[0]])
lead('U1_to_J1_GND', GROUND, [*pigtail(5, 10.1), (-8.55, 32.5, 10.1), (-8.55, 25.8, 10.1),
                            (-12.65, 25.45, 10.1), (-12.65, 24.825, 8.4), (-12.65, 24.825, 6.32), plug[1]], net='source_ground')

# Terminal exits at the modified holder ends are approximate. Internal
# contact metal and any alternate lead exits must be checked on the part.
bt_plus, bt_minus = ((10, 66.64, 8.5), (10, 15.36, 8.5)) if RETAINED else ((10, 66.5, 8.5), (10, 15.5, 8.5))
for name, end, inner in (('Positive', bt_plus, (10, 63.6, 11.0)),
                         ('Negative', bt_minus, (10, 18.5, 11.0))):
    add('BT1', 'Holder_' + name + '_terminal_reference',
        straight_between(end, inner, .24), STEEL)
lead('BT1_to_F1', RAW, [bt_plus, (10, 68.28, 7.83), (1.5, 68.28, 7.83),
                       (-1.8, 68.28, 7.83), (-3.55, 66.4, 6.05),
                       (-4.35, 64.3, 6.05), f1b])
lead('F1_to_D1', RAW, [f1a, (-6.85, 63.65, 6.05), (-11.6, 63.65, 6.05),
                      (-12.05, 59.1, 5.8), anode])
front_return = [(10, 13.68, 8.4), (2.50, 13.68, 8.4), (1.12, 14.65, 8.4),
                (-4.95, 14.65, 8.5)] if RETAINED else [
                (10, 13.68, 8.4), (1.5, 13.68, 8.4), (-5.1, 13.68, 8.5)]
lead('BT1_to_U1_GND', GROUND, [bt_minus, *front_return, (-5.1, 19.5, 8.6),
                             (-7.2, 24, 11.7), (-7.2, 34.34, 11.7),
                             (-7.2, 34.34, 10.1)], net='source_ground')


def overlap(a, b):
    return a.common(b).Volume if a.BoundBox.intersect(b.BoundBox) else 0.


def bounds(s):
    bb = s.BoundBox
    return [[getattr(bb, a + limit) for a in 'XYZ'] for limit in ('Min', 'Max')]


def clean_hits(a, blockers):
    return {n: round(volume, 4) for n, b in blockers.items()
            if (volume := overlap(a, b)) > .001}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tray = geometry['Right_tray']
    wall_areas = {'front_transition': box(-3, 30.4, 2, 12, 5.2, 5),
                  'rear_transition': box(-3, 58.5, 2, 12, 5.2, 5)}
    stowed = {name[6:]: original(name) for name in
              ('Print_power_lid', 'Print_power_rear_lid', 'Print_battery_cap', 'Print_right_plate')}
    blockers = {'right_tray': tray, 'holder': geometry['Battery_holder_GB_BH_4X1_WP'],
                'AAA': geometry['AAA_cell'], 'FFSD_open': geometry['FFSD'],
                'FFSD_closed': original('Cable_ribbon_closed'),
                'right_keyboard_PCB': geometry['Right_keyboard_PCB'], **stowed}
    channel_clearances = {'floor_mm': round(3.98 - .43 - 3.45, 3),
                          'holder_mm': round(4.5 - (3.98 + .43), 3),
                          'wire_to_wire_mm': round(8.55 - 7.5 - .86, 3)}
    report = {'straight_channel_nominal_clearances': channel_clearances, 'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              'wire_diameter_mm': .86, 'parts': {}, 'wires': {}, 'separate_wire_overlaps_mm3': {}}
    casing = {name: shape for name, shape in geometry.items()
              if groups[name] in ('U1', 'J1', 'F1', 'D1', 'SW1', 'BT1')}
    for name, shape in casing.items():
        report['parts'][name] = {'bounds_mm': bounds(shape),
                                 'overlaps_mm3': clean_hits(shape, {'right_tray': tray, **stowed})}
    diagnostics = {}
    for name, (_, length, radius) in wires.items():
        shape = geometry[name]
        hits = clean_hits(shape, blockers)
        report['wires'][name] = {'centerline_length_mm': round(length, 2),
                                 'minimum_model_radius_mm': round(radius, 2),
                                 'overlaps_mm3': hits, 'component_overlaps_mm3': clean_hits(shape, casing)}
        report['wires'][name]['obstruction_bounds_mm'] = {
            n: [bounds(s) for s in shape.common(blockers[n]).Solids]
            for n in hits if n != 'right_tray'}
        if hits.get('battery_cap'):
            diagnostics['Battery_cap_clash_' + name] = (
                'Cover_interferences', shape.common(stowed['battery_cap']), '9b27cd')
        if hits.get('right_tray'):
            hit = shape.common(tray)
            report['wires'][name]['tray_interference_bounds_mm'] = [bounds(s) for s in hit.Solids]
            diagnostics['Clash_' + name] = ('Interferences', hit, 'ff1d4e')
            report['wires'][name]['transition_overlaps_mm3'] = clean_hits(hit, wall_areas)
        print(name, report['wires'][name], flush=True)
    for a, b in combinations(wires, 2):
        if wires[a][0] != wires[b][0] and (volume := overlap(geometry[a], geometry[b])) > .001:
            report['separate_wire_overlaps_mm3'][a + ' / ' + b] = {
                'volume': round(volume, 4),
                'bounds_mm': [bounds(s) for s in geometry[a].common(geometry[b]).Solids]}
    (OUT / 'fit.json').write_text(json.dumps(report, indent=2) + '\n')
    scene.recompute()
    scene.saveAs(str(OUT / 'power-assembly.FCStd'))
    section = tray
    for cutaway in (box(.7, 30.38, 3.09, 8.6, 5.21, 1.52),
                    box(.7, 58.5, 3.09, 8.6, 5.22, 1.52)):
        section = section.cut(cutaway)
    diagnostics['Right_tray_local_cutaway'] = ('Diagnostic', section, 'cbd6df')
    for name, (group, shape, color) in diagnostics.items():
        add(group, name, shape, color)
    mesh = {}
    for name, shape in geometry.items():
        vs, faces = shape.tessellate(.055)
        mesh[name] = {'group': groups[name], 'color': materials[name],
                      'verts': [list(v) for v in vs], 'faces': faces}
    (OUT / 'scene.json').write_text(json.dumps(mesh, separators=(',', ':')))
    print('POWER_FIT_COMPLETE', flush=True)


if __name__ == '__main__':
    main()
