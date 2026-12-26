"""Compare the saved folding mount with the split assembly and sample final closure."""
from pathlib import Path
import json
import runpy
import FreeCAD as App
import Part

here = Path(__file__).resolve().parent
out = here / "generated"
base = runpy.run_path(str(here.parent / "generate.py"), run_name="library")
folded = base["folded"]
doc = App.openDocument(str(out / "folding-unibody-rev-a.FCStd"))
split = App.openDocument(str(here.parents[1] / "FreeCAD/generated/fixed19/Komoro-Fixed19.FCStd"))
V = App.Vector
offset = V(20.05, 6, 0)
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
shoulder = cover.common(Part.makeBox(7, 21, 20, V(center.x+18, center.y-10, 0)))
assert shoulder.Volume > 0 and abs(shoulder.BoundBox.ZMax - 11.75) < 1e-5
ramp = shoulder.BoundBox
bounds = {}
for obj in doc.Objects:
    if not obj.Name.startswith(("Print_left_", "Reference_left_", "Reference_Keys_left",
                                "Reference_Closure_magnets_left")):
        continue
    bb = obj.Shape.BoundBox
    dx = ramp.XMin - max(bb.XMax, 0) - max(bb.ZMax-axis, 0)
    if bb.XMax <= 0 and bb.ZMax <= axis:
        low = axis + min(-bb.XMax, axis-bb.ZMax)
    else:
        # Include the integral hinge ears that straddle the rotation axis.
        low = axis - max(bb.XMax, 0) - max(bb.ZMax-axis, 0)
    gap = min(dx, low-ramp.ZMax)
    assert gap > 0, (obj.Name, gap)
    bounds[obj.Name] = round(gap, 5)
assert bounds["Reference_Keys_left"] >= 8.65
report["shoulder"] = dict(top_z_mm=round(ramp.ZMax, 5), sweep_lower_bounds_mm=bounds)
# Normalize only the split-specific backing walls on a temporary copy.
# The physical folding tray and all subsequent collision checks stay intact.
mount = runpy.run_path(str(here.parents[1] / "FreeCAD/fixed19.py"))
anchor = mount["C"] + offset
backed = mount["reinforce_split"](tray.translated(-anchor)).translated(anchor)
backed_cover = mount["reinforce_split_cover"](cover.translated(-anchor)).translated(anchor)
assert backed.Volume > tray.Volume and backed_cover.Volume > cover.Volume
# Compare the original shared region including all bearing pockets.
sample = Part.makeBox(39, 23.95, 7, V(81.55-14, 11-12, 0))
shapes = dict(Tray=tray, Cover=cover, Ball=ball)
shapes.update({o.Name[18:]:o.Shape for o in doc.Objects if o.Name.startswith("Reference_Fixed19_")})
assert len(shapes)==12, list(shapes)
audit = runpy.run_path(str(here / 'check-insert-geometry.py'))
report['cover_mounts'] = audit['check_mounts'](shapes, split.Cover.Shape.translated(offset))
for name, actual in shapes.items():
    expected = split.getObject(name).Shape.translated(offset)
    if name == "Tray":
        expected, actual = expected.common(sample), backed.common(sample)
    elif name == "Cover":
        actual = backed_cover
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
# The highest point of any other mount component is the keeper at Z19.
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
