"""Check continuous rigid insertion strokes against the saved C assembly."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

import FreeCAD as App
import Part

out = Path(__file__).resolve().parent / 'generated'
cad = out / 'folding-unibody-rev-a.FCStd'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--previous-cad', type=Path)
parser.add_argument('--before-wall-reinforcement', type=Path)
args = parser.parse_args()
doc = App.openDocument(str(cad))
V = App.Vector
parts = {o.Name[6:]: o.Shape for o in doc.Objects if o.Name.startswith('Print_')}
refs = {o.Name[10:]: o.Shape for o in doc.Objects if o.Name.startswith('Reference_')}
report = {'CAD_sha256': hashlib.sha256(cad.read_bytes()).hexdigest(), 'strokes': {}}


def box(lo, hi):
    return Part.makeBox(*(b - a for a, b in zip(lo, hi)), V(*lo))


def envelope(shape):
    b = shape.BoundBox
    return tuple(getattr(b, a + 'Min') for a in 'XYZ'), tuple(getattr(b, a + 'Max') for a in 'XYZ')


def sweep(name, lo, hi, start, end, blockers):
    """Exact swept box for an axis-aligned translation, including endpoints."""
    assert sum(a != b for a, b in zip(start, end)) == 1
    swept_lo = [a + min(s, t) for a, s, t in zip(lo, start, end)]
    swept_hi = [b + max(s, t) for b, s, t in zip(hi, start, end)]
    swept = box(swept_lo, swept_hi)
    hits = {n: swept.common(s).Volume for n, s in blockers.items()
            if swept.BoundBox.intersect(s.BoundBox)}
    overlap = max(hits.values(), default=0.)
    assert overlap < .001, (name, hits)
    report['strokes'][name] = {'box_size_mm': [b - a for a, b in zip(lo, hi)],
                               'sweep_bounds_mm': [swept_lo, swept_hi],
                               'max_overlap_mm3': overlap}
    print('ASSEMBLY_STROKE', name, overlap, flush=True)


# Fit both plates and PCBs first. Leave the battery holder and service lids out.
chassis = {n: parts[n] for n in ('left_tray', 'right_tray', 'left_plate', 'right_plate')}
chassis.update({n: refs[n] for n in ('left_PCB_reference', 'right_PCB_reference',
                                     'right_XIAO_reference')})
# 6-position FFSD, standard IDC without optional strain relief. Y includes
# drawing tolerance and the listed cable protrusion. Extra X is a design allowance.
lo, hi = (-1.75, -6.25, -2.75), (1.75, 6.25, 2.75)
report['FFSD_gauge_mm'] = [3.5, 12.5, 5.5]
for side, throat_x, throat_y, pcb_x in (
        ('left', -12., 42.9, -33.85), ('right', 16.6, 44.5, 34.25)):
    sweep(side + '_through_tray', lo, hi,
          (throat_x, throat_y, -5), (throat_x, throat_y, 19), chassis)
    if throat_y != 44.5:
        sweep(side + '_align_row', lo, hi,
              (throat_x, throat_y, 19), (throat_x, 44.5, 19), chassis)
    sweep(side + '_above_board', lo, hi, (throat_x, 44.5, 19), (pcb_x, 44.5, 19), chassis)
    sweep(side + '_lower_to_header', lo, hi, (pcb_x, 44.5, 19), (pcb_x, 44.5, 10.66), chassis)

if args.previous_cad:
    previous = App.openDocument(str(args.previous_cad))
    path = report['strokes']['right_through_tray']['sweep_bounds_mm']
    previous_overlap = box(*path).common(previous.Print_right_tray.Shape).Volume
    assert previous_overlap > 1., previous_overlap
    unchanged_print_parts = {}
    for name, shape in parts.items():
        if name in ('right_tray', 'power_lid'):
            continue
        was = previous.getObject('Print_' + name).Shape
        difference = was.cut(shape).Volume + shape.cut(was).Volume
        assert difference < .001, (name, difference)
        unchanged_print_parts[name] = difference
    report['baseline'] = {
        'CAD_sha256': hashlib.sha256(args.previous_cad.read_bytes()).hexdigest(),
        'right_FFSD_path_overlap_mm3': previous_overlap,
        'unchanged_print_part_difference_mm3': unchanged_print_parts,
    }

# The bottom lid can close without pushing on the final ribbon or terminal.
bottom = parts['right_cable_cover']
ribbon = doc.getObject('Cable_ribbon_open').Shape
assert bottom.common(ribbon).Volume < .001

installed = {'right_tray': parts['right_tray']}
for name in ('Power_disconnect_reserved', 'Boost_wired_envelope',
             'Diode_assumed', 'PTC_assumed'):
    shape = refs[name]
    lo, hi = envelope(shape)
    if name == 'Diode_assumed':
        # Drop the formed diode forward of the switch, then slide it under
        # the existing lid boss before the switch is installed.
        entry_y = 9.0
        sweep(name + '_lower', lo, hi, (0, entry_y, 17), (0, entry_y, 0), installed)
        sweep(name + '_slide', lo, hi, (0, entry_y, 0), (0, 0, 0), installed)
    elif name == 'PTC_assumed':
        # Install before the FFSD. Use the edge of the flex well to get
        # below the rear screw boss without restricting XIAO wire access.
        sweep(name + '_lower', lo, hi, (0, -2.2, 17), (0, -2.2, 0), installed)
        sweep(name + '_slide', lo, hi, (0, -2.2, 0), (0, 0, 0), installed)
    else:
        sweep(name + '_lower', lo, hi, (0, 0, 17), (0, 0, 0), installed)
    installed[name] = shape

for name in ('Switch_assumed', 'Switch_knob_assumed', 'Switch_wired_envelope'):
    lo, hi = envelope(refs[name])
    if name == 'Switch_knob_assumed':
        # The saved 4 mm Y envelope includes both switch positions.
        # Seat the actual 1.5 +/- .3 mm knob at the rearward stop.
        lo, hi = (-18.3, 64.0, lo[2]), (hi[0], 65.8, hi[2])
    # The prewired pins pass in front of the rear lid boss, then below it.
    sweep(name + '_lower', lo, hi, (3.9, -4.4, 12), (3.9, -4.4, 0), installed)
    sweep(name + '_align', lo, hi, (3.9, -4.4, 0), (3.9, 0, 0), installed)
    sweep(name + '_seat', lo, hi, (3.9, 0, 0), (0, 0, 0), installed)

holder = refs['AAA_holder_assumed']
loom = refs['Power_loom_under_holder']
assert loom.common(holder).Volume < .001
assert loom.common(ribbon).Volume < .001
cable = runpy.run_path(str(out.parent / 'cable.py'))
# Under the holder at X=4..8.7, the ribbon is on the straight Z=2.4
# run. Use the vertical separation there and the holder's lowest face.
loom_ribbon_gap = loom.BoundBox.ZMin - (2.4 + cable['THICKNESS'] / 2)
loom_holder_gap = holder.BoundBox.ZMin - loom.BoundBox.ZMax
assert loom_ribbon_gap > .7 and loom_holder_gap >= .119
report['loom_to_ribbon_gap_mm'] = loom_ribbon_gap
report['loom_to_holder_gap_mm'] = loom_holder_gap
roof = box((4., 40.7, 3.), (8.7, 48.3, 3.45))
assert roof.cut(parts['right_tray']).Volume < .001
report['loom_roof_thickness_over_ribbon_mm'] = .45
# Require continuous material both at the saddle end and at the joint to
# the battery floor. Also check that the full wire opening remains clear.
reinforced_wall = box((-1., 35.6, 1.35), (1., 38.2, 14.8))
wall_foot = box((.75, 35.6, 1.35), (3.35, 38.2, 4.5))
front_saddle = box((-1.15, 30.4, 4.5), (9., 35.6, 14.8))
assert reinforced_wall.cut(parts['right_tray']).Volume < .001
assert wall_foot.cut(parts['right_tray']).Volume < .001
assert front_saddle.common(parts['right_tray']).Volume < .001
report['front_saddle_wall_mm'] = {'x_width': 2., 'y_width': 2.6, 'open_y_width': 5.2}
if args.before_wall_reinforcement:
    prior_doc = App.openDocument(str(args.before_wall_reinforcement))
    prior_tray = prior_doc.Print_right_tray.Shape
    tray = parts['right_tray']
    added = tray.cut(prior_tray)
    assert prior_tray.cut(tray).Volume < .001
    assert added.cut(reinforced_wall.fuse(wall_foot)).Volume < .001
    original_section = prior_tray.common(box((-1., 35.6, 12.), (1., 38.2, 13.)))
    report['front_saddle_wall_mm']['previous_y_width'] = round(original_section.BoundBox.YLength, 3)
    report['front_saddle_wall_mm']['added_volume_mm3'] = round(added.Volume, 3)
holder_blockers = (parts['right_tray'], parts['right_plate'], loom, ribbon)
for height in (0, .25, .5, 1, 2, 4, 8, 16, 24):
    moved = holder.translated(V(0, 0, height))
    overlap = max((moved.common(blocker).Volume for blocker in holder_blockers
                   if moved.BoundBox.intersect(blocker.BoundBox)), default=0.)
    assert overlap < .001, ('trimmed holder insertion', height, overlap)
    report.setdefault('holder_insertion_overlap_mm3', {})[height] = overlap

walls = Part.makeCompound(list(parts.values()))
receipts = {}
for name in ('Boost_wired_envelope', 'Power_disconnect_reserved', 'PTC_assumed',
             'Diode_assumed', 'Switch_assumed', 'Switch_knob_assumed', 'Switch_shim',
             'Switch_wired_envelope', 'Power_loom_under_holder'):
    shape = refs[name]
    overlap = shape.common(walls).Volume
    assert overlap < .001, (name, 'closed assembly', overlap)
    lo, hi = envelope(shape)
    receipts[name] = {'size_mm': [round(b - a, 4) for a, b in zip(lo, hi)],
                      'min_mm': lo, 'max_mm': hi, 'case_overlap_mm3': overlap}
report['power_components'] = receipts
report['scope'] = ('Rigid connector and part envelopes and final installed ribbon geometry. '
                   'Hand motion, temporary ribbon bends and printed fit require a physical trial.')
(out / 'assembly-validation.json').write_text(json.dumps(report, indent=2) + '\n')
print('ASSEMBLY_CHECK_COMPLETE', len(report['strokes']))
