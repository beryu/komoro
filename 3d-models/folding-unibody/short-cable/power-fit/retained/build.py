"""Fit the insulated power harness and screw-down component restraints to the C tray."""
import hashlib
import json
import os
from pathlib import Path
import runpy

import FreeCAD as App
import Part

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get('POWER_FIT_OUTPUT', HERE))
base = runpy.run_path(str(HERE.parent / 'model.py'), init_globals={'RETAINED': True})
V = App.Vector
box, original, geometry, add, groups, scene, materials, wires, overlap, bounds = (
    base[name] for name in ('box', 'original', 'geometry', 'add', 'groups', 'scene',
                            'materials', 'wires', 'overlap', 'bounds'))
RESIN = 'cbd6df'
PAD = '4c5059'


retention = runpy.run_path(str(HERE.parents[1] / 'power-retention.py'))
baseline = Path(os.environ['POWER_FIT_BASELINE']) if 'POWER_FIT_BASELINE' in os.environ else None
baseline_doc = App.openDocument(str(baseline)) if baseline else None
models = {n: original('Print_' + n) for n in ('right_tray', 'battery_cap', 'power_lid', 'power_rear_lid')}
before = {n: baseline_doc.getObject('Print_' + n).Shape for n in models} if baseline_doc else models
if baseline_doc:
    expected = retention['apply'](before)
    for name, shape in models.items():
        assert expected[name].cut(shape).Volume + shape.cut(expected[name]).Volume < .001, name
    unchanged = {}
    for obj in baseline_doc.Objects:
        if obj.Name.startswith('Print_') and obj.Name[6:] not in models:
            shape = original(obj.Name)
            diff = obj.Shape.cut(shape).Volume + shape.cut(obj.Shape).Volume
            assert diff < .001, (obj.Name, diff)
            unchanged[obj.Name[6:]] = diff
else:
    unchanged = {}
tray, battery, front, rear = (models[n] for n in ('right_tray', 'battery_cap', 'power_lid', 'power_rear_lid'))
for name, shape in models.items():
    if name != 'right_tray':
        add('Covers', name, shape, RESIN)

screw_centers = ((-13.2, 15.85), (-2.5, 15.85), (-13.2, 56.5), (-2.5, 65))
for i, (x, y) in enumerate(screw_centers, 1):
    shank = Part.makeCylinder(1, 4, V(x, y, 12.3))
    head = Part.makeCylinder(2, .3, V(x, y, 16.3))
    add('M2_fasteners', f'M2x4_{i}', shank.fuse(head), '555f68')

compressed_pads = {
    'U1': box(-12.11, 30.48, 6.30, .83, 2.38, .38),
    'J1': box(-10.80, 22.45, 7.80, 2.14, 1.73, .38),
    'F1': box(-6.82, 54.68, 7.60, 2.09, 2.09, .38),
    'D1': box(-12.05 - .37, 52.91, 7.055, .74, .99, .365).cut(geometry['Diode_1S4_body']).cut(geometry['Diode_1S4_cathode_band']),
    'SW1': box(-13.58, 60.08, 12.50, 2.68, 7.59, .38),
}
for name, shape in compressed_pads.items():
    add('Insulating_pads', 'Pad_' + name, shape, PAD)

holder = geometry['Battery_holder_GB_BH_4X1_WP']
add('Insulating_pads', 'Holder_tape', retention['holder_tape'](), PAD)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    body_objects = {n: s for n, s in geometry.items() if groups[n] in ('BT1', 'F1', 'D1', 'SW1', 'U1', 'J1')}
    blockers = {**models, 'right_plate': original('Print_right_plate'),
                'holder': holder, 'AAA': geometry['AAA_cell'],
                'FFSD_open': geometry['FFSD'], 'FFSD_closed': original('Cable_ribbon_closed'),
                'right_keyboard_PCB': geometry['Right_keyboard_PCB'],
                **{f'pad_{k}': v for k,v in compressed_pads.items()}}
    report = {'source_sha256': hashlib.sha256(base['SOURCE'].read_bytes()).hexdigest(),
              'unchanged_print_parts_mm3': unchanged,
              'baseline_sha256': hashlib.sha256(baseline.read_bytes()).hexdigest() if baseline else None,
              'body_overlaps_mm3': {}, 'wire_checks': {}, 'unrelated_wire_overlaps_mm3': {},
              'cover_overlap_mm3': {}}
    for name, shape in body_objects.items():
        fixtures = {n: s for n, s in blockers.items() if n not in ('holder', 'AAA')}
        if (hits := base['clean_hits'](shape, fixtures)):
            report['body_overlaps_mm3'][name] = hits
    for a,b in (('right_tray','battery_cap'), ('right_tray','power_lid'), ('right_tray','power_rear_lid'),
                ('battery_cap','power_lid'), ('battery_cap','power_rear_lid')):
        report['cover_overlap_mm3'][a+'/'+b] = round(overlap(models[a], models[b]), 6)
    for name, (_, length, radius) in wires.items():
        hits = base['clean_hits'](geometry[name], blockers)
        report['wire_checks'][name] = {
            'length_mm': round(length,2), 'minimum_centerline_radius_mm': round(radius,2),
            'overlaps_mm3': hits,
            'bounds_mm': {n:[bounds(s) for s in geometry[name].common(blockers[n]).Solids] for n in hits}}
        print(name, report['wire_checks'][name], flush=True)
    # Both slide detents, followed by the open-to-inside installation path.
    knob = geometry['SS12D01G4_knob']
    shell = Part.makeCompound([shape for name,shape in geometry.items()
                              if groups[name] == 'SW1' and name != 'Switch_shim'])
    switch_positions = [(0, -2 + i/10, 0) for i in range(21)]
    switch_installation = ([(3.9, -4.4, h) for h in (9, 6, 3, 1, 0)]
                           + [(3.9, -4.4 + i*.2, 0) for i in range(1,23)]
                           + [(3.9-i*.195, 0, 0) for i in range(1,21)])
    report['switch_travel_max_overlap_mm3'] = max(
        overlap(knob.translated(V(*p)), tray) for p in switch_positions)
    report['switch_insertion_max_overlap_mm3'] = max(
        overlap(shell.translated(V(*p)), tray) for p in switch_installation)
    report['component_insertion_max_overlap_mm3'] = {}
    for group in ('U1', 'J1', 'D1', 'F1'):
        body = Part.makeCompound([s for name,s in body_objects.items() if groups[name] == group])
        if group == 'D1':
            # Enter from the hinge well, then slide back along the saddle
            # beneath the left rear lid boss before installing the switch.
            path = ([(0,-4.5,z) for z in range(12,-1,-1)]
                    + [(0,-4.5+i*.1,0) for i in range(1,46)])
        else:
            path = [(0,0,i*.25) for i in range(49)]
        report['component_insertion_max_overlap_mm3'][group] = max(
            overlap(body.translated(V(*point)), tray) for point in path)
    report['cover_closure_max_overlap_mm3'] = {}
    installed = {**body_objects, **{n: geometry[n] for n in wires}, 'tray': tray}
    installed.pop('Switch_shim')
    for name in ('power_lid', 'power_rear_lid'):
        report['cover_closure_max_overlap_mm3'][name] = max(
            max(base['clean_hits'](models[name].translated(V(0,0,z)), installed).values(),default=0)
            for z in (0,.2,.5,1,2,4,8,12))
    # Check only the new geometry against every stored cable pose; the
    # existing source assembly supplies and already validates the baseline.
    added = Part.makeCompound([shape.cut(before[n]) for n, shape in models.items()]) if baseline else Part.makeCompound(list(models.values()))
    folding = runpy.run_path(str(HERE.parents[2] / 'generate.py'), run_name='geometry_library')
    loom = runpy.run_path(str(HERE.parents[1] / 'cable.py'))
    left = Part.makeCompound([original('Print_left_tray'), original('Print_left_plate'),
                              original('Reference_Keys_left')])
    harness = Part.makeCompound([geometry[n] for n in wires])
    angles = (0, 30, 60, 90, 120, 150, 170, 175, 180)
    report['folding_checks'] = {}
    for angle in angles:
        ribbon = loom['solid'](angle)
        report['folding_checks'][angle] = {
            'additions_vs_FFSD_mm3': round(overlap(added, ribbon), 6),
            'harness_vs_FFSD_mm3': round(overlap(harness, ribbon), 6),
            'additions_vs_left_half_mm3': round(overlap(added, folding['folded'](left,angle)), 6),
            'harness_vs_left_half_mm3': round(overlap(harness, folding['folded'](left,angle)), 6),
        }
    print('FOLDING',report['folding_checks'],flush=True)
    # The reliefs terminate above the FFSD chamber and preserve all four
    # original M2 pilots and their full surrounding bosses.
    report['pilot_changes_mm3'] = {}
    for x,y in screw_centers:
        zone = Part.makeCylinder(2.5,3.5,V(x,y,11.3))
        old = before['right_tray'].common(zone)
        new = tray.common(zone)
        report['pilot_changes_mm3'][f'{x},{y}'] = round(old.cut(new).Volume + new.cut(old).Volume,6)
    report['entry_roof_thickness_mm'] = .40
    report['holder_uplift_mm'] = round(
        12.70 - 12.50,2)
    # Only the central service bay should change; verify the entire fixed
    # trackball neighborhood against the original right tray.
    right_side = box(20.05, -20, -2, 180, 125, 60)
    original_outer = before['right_tray'].common(right_side)
    revised_outer = tray.common(right_side)
    report['right_tray_outside_power_bay_difference_mm3'] = round(
        original_outer.cut(revised_outer).Volume + revised_outer.cut(original_outer).Volume,6)
    assert report['right_tray_outside_power_bay_difference_mm3'] < .001
    for a,b in base['combinations'](wires,2):
        if wires[a][0] != wires[b][0] and (v := overlap(geometry[a], geometry[b])) > .001:
            report['unrelated_wire_overlaps_mm3'][a+'/'+b] = v
    print('BODY',report['body_overlaps_mm3'], flush=True)
    print('COVER',report['cover_overlap_mm3'], flush=True)
    print('WIRE_PAIR',report['unrelated_wire_overlaps_mm3'], flush=True)
    print('SWITCH',report['switch_travel_max_overlap_mm3'],report['switch_insertion_max_overlap_mm3'],flush=True)
    print('LID_STROKE',report['cover_closure_max_overlap_mm3'],flush=True)
    (OUT / 'fit.json').write_text(json.dumps(report,indent=2)+'\n')
    assert not report['body_overlaps_mm3'], report['body_overlaps_mm3']
    assert not report['unrelated_wire_overlaps_mm3'], report['unrelated_wire_overlaps_mm3']
    assert not any(row['overlaps_mm3'] for row in report['wire_checks'].values())
    assert max(report['cover_overlap_mm3'].values()) < .001
    assert max(report['cover_closure_max_overlap_mm3'].values()) < .001
    assert max(report['component_insertion_max_overlap_mm3'].values()) < .001
    assert report['switch_travel_max_overlap_mm3'] < .001
    assert report['switch_insertion_max_overlap_mm3'] < .001
    assert all(max(row.values()) < .001 for row in report['folding_checks'].values())
    assert max(report['pilot_changes_mm3'].values()) < .001
    scene.recompute()
    scene.saveAs(str(OUT / 'power-assembly.FCStd'))
    meshdata = {}
    for name, shape in geometry.items():
        vs, faces = shape.tessellate(.075)
        meshdata[name] = {'group':groups[name], 'color':materials[name],
                          'verts':[list(v) for v in vs], 'faces':faces}
    for name in ('power_lid', 'power_rear_lid'):
        meshdata[name]['underside_highlight'] = '3e818a'
    (OUT / 'scene.json').write_text(json.dumps(meshdata,separators=(',',':')))
    print('POWER_RETENTION_COMPLETE', flush=True)


if __name__ == '__main__':
    main()
