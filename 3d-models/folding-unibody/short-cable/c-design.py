"""Approved C variant: solid tapers, flat floors and nominal 1 mm power wires.

Coordinates use the folding assembly frame, in mm. No study CAD is an input.
The split generator's default remains unchanged; its optional flat construction
provides exact differences without filling PCB, USB or mounting clearances.
"""
from pathlib import Path
import math
import runpy
import FreeCAD as App
import Part

V = App.Vector
ROOT = Path(__file__).resolve().parents[3]
WIRE_OD = 1.0
INSERT_RECESS = .50
PLATE_RELIEF = .20
# Lower the low-profile head by the same amount as the insert.
HEAD_RECESS = .20
HEAD_POCKET_RADIUS = 2.2
# Stack the leads through the narrow passage behind the removable cell cap.
# Both turns around the XIAO are above the main board, clear of the USB end.
def route(x, y, start_z, z, pad_y):
    return [(x,y,start_z),(x,y,z),(-3.4,68.85,z),
            (23.65,68.85,z),(23.65,46.75,z),(44,46.75,z),(44,pad_y,z)]


ROUTES = [route(-9.05,67.55,11.7,7.10,64.48),
          route(-7.35,69.02,12.9,8.55,67.02)]


def groove(box, union):
    # Extrude from below so the plate can always lift off the soldered leads.
    shape = union([box(1,68.05,6,23.45,1.60,3.35),
                   box(22.85,45.95,6,1.60,23.7,3.35),
                   box(22.85,45.95,6,21.95,1.60,3.35),
                   box(43.20,45.95,6,1.60,22.25,3.35),
                   box(41.25,63.15,6,3.6,5.05,3.35)]).removeSplitter()
    # Round the inside of each elbow to clear the jacket through the arc.
    corners = [(22.85,68.05),(24.45,47.55),(43.2,47.55)]
    edges = [e for e in shape.Edges if e.BoundBox.ZLength>3
             and any(abs(e.CenterOfMass.x-x)+abs(e.CenterOfMass.y-y)<.001 for x,y in corners)]
    assert len(edges)==3
    return shape.makeFillet(.85,edges)


def path(coords):
    """Tangent line/arc centreline, preserving the approved corner trims."""
    ps = [V(*c) for c in coords]
    edges, radii = [], []
    last = ps[0]
    for before, p, after in zip(ps, ps[1:], ps[2:]):
        u, v = before-p, after-p
        angle = u.getAngle(v)
        if angle > math.pi-.0001:
            continue
        trim = min(1.65, u.Length*.44, v.Length*.44)
        u.normalize(); v.normalize()
        direction = u+v; direction.normalize()
        radius = trim*math.tan(angle/2)
        center = p+direction*(trim/math.cos(angle/2))
        q1, q2 = p+u*trim, p+v*trim
        edges.extend((Part.makeLine(last,q1), Part.Arc(q1,center-direction*radius,q2).toShape()))
        last = q2
        radii.append(radius)
    edges.append(Part.makeLine(last,ps[-1]))
    return Part.Wire(edges), ps[0], ps[1]-ps[0], min(radii)


def tube(route, radius):
    spine, start, axis, _ = route
    return spine.makePipeShell([Part.Wire([Part.makeCircle(radius,start,axis)])],True,True).removeSplitter()


def chamfer_top(shape, z, amount, predicate=lambda e: True):
    # Only straight perimeter edges: round screw bores are never candidates.
    edges = [e for e in shape.Edges if type(e.Curve).__name__ == 'Line'
             and abs(e.BoundBox.ZMin-z)<.001 and abs(e.BoundBox.ZMax-z)<.001
             and predicate(e)]
    assert edges, ('no C taper edges', z)
    result = shape.makeChamfer(amount,edges)
    assert result.isValid() and len(result.Solids)==1, 'C taper invalid'
    return result


# Index 2 is the right front mount next to the latch. Move it away
# from the housing without encroaching on the routed PCB corner.
MOUNT_OFFSETS = {'left': {}, 'right': {2: (.4, -.5)}}


def centres(lib, side, data):
    for i, point in enumerate(lib['MOUNT_CENTERS'][side]):
        x, y = data['transform'](point)
        dx, dy = MOUNT_OFFSETS[side].get(i, (0, 0))
        yield x + dx, y + math.copysign(lib['SPLIT_MOUNT_SHIFT'], y) + dy


def apply(parts, refs, base):
    box, union = base['box'], base['union']
    lib = runpy.run_path(str(ROOT/'3d-models/FreeCAD/generate-keyboard-case.py'),run_name='split_library')
    receipt = {'style':'C / solid perimeter chamfers preserve bores and closure lands',
               'wire_OD_mm':WIRE_OD, 'groove_width_mm':1.60,
               'route_points_mm':ROUTES, 'bottom_changes':{}, 'tapers':{}}
    for side,offset in [('left',V(-148.55,0,0)),('right',V(20.05,0,0))]:
        original_doc = App.newDocument('LegacyBottom')
        flat_doc = App.newDocument('FlatBottom')
        before,old_plate = lib['_make_side'](original_doc,ROOT,side)
        after,new_plate = lib['_make_side'](
            flat_doc,ROOT,side,legacy_bottom_features=False,reinforced=True,
            # fixed_mount cuts the sensor-aligned exit later. Restore the
            # original wall profile at the obsolete sliding mount exit.
            mount_offsets=MOUNT_OFFSETS[side], legacy_ffc_opening=False)
        # Transfer only changes to the screw pads, retaining the C cutouts.
        plate = parts[side+'_plate']
        add = new_plate.Shape.cut(old_plate.Shape).translated(offset)
        remove = old_plate.Shape.cut(new_plate.Shape).translated(offset)
        parts[side+'_plate'] = plate.fuse(add).cut(remove).removeSplitter()
        fill = after.Shape.cut(before.Shape).translated(offset)
        shave = before.Shape.cut(after.Shape).translated(offset)
        if side == 'right':
            # Undo the inherited under-PCB duct and rear return using the
            # uncut split wall and hood, preserving the actual board outline.
            region = box(20.05,65.9,0,26.3,10,6.1)
            flat_tray = after.Shape.translated(offset)
            floor = flat_tray.common(region)
            # Restore the original board floor where the parent's old
            # front-to-back cable duct extended into the outer shell.
            old_duct = box(20.05, 0, 0, 7.05, 43.1, 1.5)
            parts['right_tray'] = parts['right_tray'].fuse(
                [floor, flat_tray.common(old_duct)]).removeSplitter()
            patch = box(41,62.95,6.1,5,13,5)
            hood = new_plate.Shape.translated(offset).common(patch)
            parts['right_plate'] = parts['right_plate'].cut(patch).fuse(hood).removeSplitter()
            outer = box(20.05,-20,-2,180,125,60)
            fill,shave = fill.common(outer),shave.common(outer)
        name = side+'_tray'
        prior = parts[name]
        parts[name] = prior.fuse(fill).cut(shave)
        if side == 'left':
            parts[name] = parts[name].cut(box(-28,0,-1.21,10,54,1.21))
        # The hinge rails extend into space that was empty in BOTH
        # source trays. Drill after merging so no rail blocks a pilot.
        data = lib['_board_data'](ROOT/'pcb'/lib['PCB_FILENAMES'][side])
        top = base['PCB_TOP']
        seat = top - INSERT_RECESS
        head_seat = top + lib['TOP_THICKNESS'] - HEAD_RECESS
        depth = lib['M2_INSERT_PILOT_DEPTH']
        for x, y in centres(lib, side, data):
            pilot = Part.makeCylinder(lib['M2_INSERT_PILOT_DIAMETER']/2,
                                      depth + .1, offset + V(x,y,seat-depth))
            relief = Part.makeCylinder(lib['MELT_DIAMETER']/2,
                                       INSERT_RECESS + PLATE_RELIEF, offset + V(x,y,seat))
            head = Part.makeCylinder(HEAD_POCKET_RADIUS, HEAD_RECESS + .1,
                                     offset + V(x,y,head_seat))
            parts[name] = parts[name].cut(pilot).cut(relief)
            parts[side+'_plate'] = parts[side+'_plate'].cut(relief).cut(head)
        if side == 'right':
            sw70 = next(fp for fp in data['footprints'] if fp['reference'] == 'SW70')
            x, y = sw70['cad_x'] + offset.x, sw70['cad_y'] + offset.y
            # SW70's left socket lobe and pad 1 straddle the end of the
            # inner rail. Clear the lobe plus solder without cutting the floor.
            body_relief = box(x - 7.65, y - 6.35, 2.25, .95, 5.35, 2.30)
            lead_relief = box(x - 10.25, y - 5.70, 2.25, 2.80, 4.00, 2.30)
            parts[name] = parts[name].cut(body_relief.fuse(lead_relief))
            receipt['sw70_socket_relief'] = {'center_xy_mm': [x, y], 'bottom_z_mm': 2.25}
        parts[side+'_plate'] = parts[side+'_plate'].removeSplitter()
        parts[name] = parts[name].removeSplitter()
        receipt['bottom_changes'][side] = {'added_mm3':parts[name].cut(prior).Volume,
                                         'removed_mm3':prior.cut(parts[name]).Volume}
        App.closeDocument(original_doc.Name); App.closeDocument(flat_doc.Name)
    # Use small real solid tapers rather than deforming a mesh and its bores.
    # Top shoulder perimeter beside the hinge only; stop lands are lower.
    for side in ('left','right'):
        name = side+'_tray'
        s = parts[name]
        bands = ((.3,3.7),(70.3,73.7)) if side=='left' else ((-2.,0.),(4.,6.),(74.,76.))
        for lo,hi in bands:
            for y,direction in ((lo,1),(hi,-1)):
                # Wedge starts above the pin bore (top Z19.55), preserving
                # its complete diameter and all closure contact surfaces.
                poly=[V(-4,y,19.7),V(-4,y,22.),V(-4,y+direction*.45,22.),V(-4,y,19.7)]
                s=s.cut(Part.Face(Part.makePolygon(poly)).extrude(V(8,0,0)))
        parts[name] = s.removeSplitter()
        receipt['tapers'][name] = .35
    for name,z,amount in [('latch_cap',15.8,.3),('power_lid',16.3,.65),('power_rear_lid',16.3,.65)]:
        parts[name] = chamfer_top(parts[name].removeSplitter(),z,amount,lambda e: name!='latch_cap' or e.BoundBox.YMin<13.49)
        receipt['tapers'][name] = amount
    paths = [path(c) for c in ROUTES]
    wires = [tube(p,WIRE_OD/2) for p in paths]
    # Downward-open bridge across the battery/hinge gap. The 2.1 mm
    # spine thickens the unsupported span, clear of the moving cap.
    bridge = box(1.15,67.90,9.35,21.8,1.90,2.10)
    root = box(19.8,67.25,6.1,4.95,3.2,4.1)
    left = box(22.05,45.20,6.1,2.70,25.25,4.1)
    front = box(22.05,45.20,6.1,23.60,2.45,4.1)
    right = box(43.55,45.20,6.1,2.10,23.80,4.1)
    plate = union([parts['right_plate'],bridge,root,left,front,right])
    # Flare the entry to the full gap. Avoid leaving slivers at the
    # battery-side end of the two groove walls.
    mouth = box(17.9,67.90,6,1.9,1.90,3.35)
    parts['right_plate'] = plate.cut(mouth).cut(groove(box,union)).removeSplitter()
    # Only an open saddle at the power-bay wall. No enclosed feedthrough.
    saddle = box(1,67.85,4.5,17,2.15,1.60)
    notch = box(-1.1,67.90,6.1,2.2,2.10,9)
    parts['right_tray'] = parts['right_tray'].fuse(saddle).cut(notch).removeSplitter()
    refs['Power_wire_internal_reserved'] = Part.makeCompound(wires)
    refs['Power_wire_GND_nominal'] = wires[0]
    refs['Power_wire_VBUS_nominal'] = wires[1]
    receipt['minimum_wire_surface_gap_mm'] = wires[0].distToShape(wires[1])[0]
    receipt['minimum_centerline_bend_radius_mm'] = [p[-1] for p in paths]
    return receipt
