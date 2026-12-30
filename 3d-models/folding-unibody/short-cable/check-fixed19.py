"""Compare the saved folding mount with the split assembly and sample final closure."""
from pathlib import Path
import json
import math
import runpy
import FreeCAD as App
import Part

here = Path(__file__).resolve().parent
out = here / "generated"
base = runpy.run_path(str(here.parent / "generate.py"), run_name="library")
folded = base["folded"]
doc = App.openDocument(str(out / "folding-unibody-rev-a.FCStd"))
split = App.openDocument(str(here.parents[1] / "FreeCAD/generated/fixed19/Komoro-Fixed19.FCStd"))
mount = runpy.run_path(str(here.parents[1] / "FreeCAD/fixed19.py"))
V = App.Vector
offset = V(20.05, 0, 0)
ball = doc.Reference_Trackball_visual_only.Shape
cover = doc.Print_trackball_cover.Shape
tray = doc.Print_right_tray.Shape
center = ball.CenterOfMass
assert (center - offset - V(61.5, 5, 11.3)).Length < 1e-6
report = dict(center_mm=list(center), adjusted_split_difference_mm3={}, closure=[])
# The measured assembly height includes both switch and installed cap.
pcb_z = doc.Reference_left_PCB_reference.Shape.BoundBox.ZMax
keys = doc.Reference_Keys_left.Shape
height = keys.BoundBox.ZMax - pcb_z
assert all(abs(k.BoundBox.ZMax - pcb_z - 10.5) < 1e-6 for k in keys.Solids)
closed_z = folded(keys, 180).BoundBox.ZMin
report["installed_key_mm"] = dict(
    pcb_surface_z=pcb_z, switch_and_keycap_height=height,
    unpressed_closed_z=closed_z, ball_top_z=ball.BoundBox.ZMax,
    ball_overlap=ball.BoundBox.ZMax-closed_z,
    cover_vertical_clearance=closed_z-cover.BoundBox.ZMax,
)
# Bound the raised shoulder through the entire rotation, including angles
# between samples. Until 90 degrees the moving parts cannot reach its X.
# From 90 to 180, Z = axis - x*sin(theta) + (axis-z)*abs(cos(theta)).
# For objects entirely left and below the axis, sin + abs(cos) >= 1.
axis = base["AXIS_Z"]
shoulder = cover.common(Part.makeBox(11, 21, 20, V(center.x+14.6, center.y-10, 0)))
assert shoulder.Volume > 0 and abs(shoulder.BoundBox.ZMax - mount["cover_shoulder_height"]) < 1e-5


def sweep_clearances(region, names=None):
    bounds = {}
    for obj in doc.Objects:
        if not obj.Name.startswith(("Print_left_", "Reference_left_", "Reference_Keys_left",
                                    "Reference_Closure_magnets_left")):
            continue
        if names is not None and obj.Name not in names:
            continue
        bb = obj.Shape.BoundBox
        dx = region.XMin - max(bb.XMax, 0) - max(bb.ZMax-axis, 0)
        if bb.XMax <= 0 and bb.ZMax <= axis:
            low = axis + min(-bb.XMax, axis-bb.ZMax)
        else:
            # Include the integral hinge ears that straddle the rotation axis.
            low = axis - max(bb.XMax, 0) - max(bb.ZMax-axis, 0)
        gap = min(dx, low-region.ZMax)
        assert gap > 0, (obj.Name, gap)
        bounds[obj.Name] = round(gap, 5)
    return bounds


ramp = shoulder.BoundBox
bounds = sweep_clearances(ramp, {"Reference_Keys_left"})
assert bounds["Reference_Keys_left"] >= closed_z - mount["cover_shoulder_height"] - 1e-5
report["shoulder"] = dict(top_z_mm=round(ramp.ZMax, 5), sweep_lower_bounds_mm=bounds)
report["cover_key_sweep_lower_bound_mm"] = sweep_clearances(
    cover.BoundBox, {"Reference_Keys_left"}
)["Reference_Keys_left"]


def cover_sweep_lower_bound(shape):
    # Rotation preserves the distance to the Y axis. Exclude the part of
    # the moving tray near the hinge that can never reach the cover's X.
    bb = shape.BoundBox
    cb = cover.BoundBox
    early = cb.XMin - max(bb.XMax, 0) - max(bb.ZMax - axis, 0)
    dz = max(abs(bb.ZMin - axis), abs(bb.ZMax - axis))
    reach_x = math.sqrt(cb.XMin**2 - dz**2)
    assert bb.XMax < reach_x and early > 0
    slab = Part.makeBox(-reach_x - bb.XMin + 1, cb.YLength, bb.ZLength + 2,
                        V(bb.XMin - 1, cb.YMin, bb.ZMin - 1))
    reachable = shape.common(slab).BoundBox
    assert reachable.ZMax < axis
    late = axis + min(-reachable.XMax, axis - reachable.ZMax) - cb.ZMax
    assert late > 0
    return min(early, late)


report["cover_left_case_sweep_lower_bounds_mm"] = {
    name: round(cover_sweep_lower_bound(doc.getObject("Print_" + name).Shape), 5)
    for name in ("left_tray", "left_plate")
}
# Compare the complete printed holder area, including all three walls,
# directly against the split CAD. The full trays have different perimeters.
anchor = mount["C"] + offset
_, ffc, _, sensor_clearance, window = mount["split_sensor_fit"]()
for label, envelope in (("optical_window", window), ("ffc_entry", ffc)):
    probe = envelope.translated(anchor)
    report[label + "_overlap_mm3"] = {}
    for name, solid in (("cover", cover), ("tray", tray)):
        overlap = solid.common(probe).Volume
        assert overlap < 1e-5, (name, label, overlap)
        report[label + "_overlap_mm3"][name] = round(overlap, 7)
sample = Part.makeBox(39, 25.95, 7, V(anchor.x-14, anchor.y-14, 0))
# Bound all backing material through the full rotation by the three uncut
# pads. This also checks that the slot and the retaining lip remain clear.
pocket, slot = mount["bearing_cutters"]()
relief = mount["bearing_relief"](pocket)
retainers = Part.makeCompound(mount["split_holder_stops"]()).translated(anchor)
report["bearing_walls"] = {}
for angle in (60, 180, 300):
    def place(s):
        return mount["rot"](s.copy(), angle).translated(anchor)
    assert tray.common(place(slot)).Volume < 1e-5
    assert cover.common(place(relief).cut(retainers)).Volume < 1e-5
    x = mount["ar"] + 2.33
    for part, lo, hi in [(tray, 0, 6.1), (cover, 6.15, 7.57)]:
        strip = place(mount["box"](x,-1.27,lo,x+1.2,1.27,hi))
        assert strip.cut(part).Volume < 1e-5, (angle, lo)
    region = place(mount["backing_pad"](0, 8.85)).BoundBox
    gaps = sweep_clearances(region)
    assert gaps["Reference_Keys_left"] >= 11.55
    report["bearing_walls"][angle] = dict(sweep_lower_bounds_mm=gaps)
shapes = dict(Tray=tray, Cover=cover, Ball=ball)
shapes.update({o.Name[18:]:o.Shape for o in doc.Objects if o.Name.startswith("Reference_Fixed19_")})
assert len(shapes) == 13, list(shapes)
lens_face = min(shapes["Lens"].Faces, key=lambda face: face.normalAt(0, 0).x)
optical_axis = lens_face.normalAt(0, 0)
lens_center = lens_face.CenterOfMass
ray = Part.makeLine(lens_center, lens_center + optical_axis * 10)
hit, = ball.section(ray).Vertexes
surface_gap = (lens_center - hit.Point).Length
hit_drop = center.z - hit.Point.z
assert abs(surface_gap - mount["sensor_standoff"]) < 1e-5
assert abs(hit_drop - mount["sensor_hit_drop"]) < 1e-5
report["optical_geometry"] = dict(
    surface_gap_mm=round(surface_gap, 5), hit_below_ball_center_mm=round(hit_drop, 5),
)
audit = runpy.run_path(str(here / 'check-insert-geometry.py'))
report['cover_mounts'] = audit['check_mounts'](
    shapes, split.Cover.Shape.translated(offset), sensor_clearance.translated(anchor), y_delta=-6,
)
for name, actual in shapes.items():
    expected = split.getObject(name).Shape.translated(offset)
    if name == "Tray":
        expected, actual = expected.common(sample), actual.common(sample)
    delta = actual.cut(expected).Volume + expected.cut(actual).Volume
    assert abs(delta) < 1e-4, (name, delta)
    report["adjusted_split_difference_mm3"][name] = delta
for name, obj in shapes.items():
    if name not in ("Tray","Inserts"):
        assert abs(obj.common(tray).Volume)<1e-5, name
    if name != "Cover":
        assert abs(obj.common(cover).Volume)<1e-5, name
    if name != "Tray":
        for fixed in (doc.Print_right_plate,doc.Reference_right_PCB_reference,doc.Reference_Keys_right):
            assert abs(obj.common(fixed.Shape).Volume)<1e-5,(name,fixed.Name)
# Exact distance to the ball centre with a conservative full-height key box.
# The keeper is the highest part of the cover.
for i in range(51):
    angle = 175 + i/10
    presses = []
    for key in doc.Reference_Keys_left.Shape.Solids:
        if key.BoundBox.YMin > center.y + 9.525:
            continue
        moved = folded(key, angle)
        assert moved.BoundBox.ZMin > cover.BoundBox.ZMax
        for step in range(21):
            moved = folded(key.translated(V(0,0,-step/10)),angle)
            if moved.distToShape(Part.Vertex(center))[0] >= 9.525:
                break
        else:
            raise AssertionError(("insufficient key travel",angle))
        if step:
            presses.append([round(key.CenterOfMass.x,2), round(key.CenterOfMass.y,2),step/10])
    report["closure"].append(dict(angle_deg=angle, pressed_xy_mm_and_depth=presses))
report["max_press_mm"]=max([p[2] for row in report["closure"] for p in row["pressed_xy_mm_and_depth"]],default=0)
(out/"fixed19-validation.json").write_text(json.dumps(report,indent=2)+"\n")
print("FIXED19_OK",report["max_press_mm"], report["closure"][-1])
