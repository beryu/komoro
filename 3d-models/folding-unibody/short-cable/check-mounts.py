"""Check the saved folding trays, screw pads and conservative growth during folding."""
import hashlib
import json
import math
from pathlib import Path
import runpy
import FreeCAD as App
import Part

here = Path(__file__).resolve().parent
out = here / "generated"
design = runpy.run_path(str(here / "c-design.py"))
lib = runpy.run_path(
    str(here.parents[1] / "FreeCAD/generate-keyboard-case.py"), run_name="library"
)
base = runpy.run_path(str(here.parent / "generate.py"), run_name="library")
V = App.Vector
cad = out / "folding-unibody-rev-a.FCStd"
doc = App.openDocument(str(cad))
parts = {o.Name[6:]: o.Shape for o in doc.Objects if o.Name.startswith("Print_")}
refs = {o.Name[10:]: o.Shape for o in doc.Objects if o.Name.startswith("Reference_")}
radius = lib["SPLIT_BOSS_DIAMETER"] / 2
growth = radius + lib["RADIAL_GROWTH"]
top = base["PCB_TOP"]
seat = top - design["INSERT_RECESS"]
head_seat = top + lib["TOP_THICKNESS"] - design["HEAD_RECESS"]
engagement = seat - (head_seat - lib["CASE_SCREW_LENGTH"])
web = head_seat - top - design["PLATE_RELIEF"]
assert abs(engagement - 1.7) < 1e-6 and web >= 1.1 - 1e-6
assert abs(top - seat - .50) < 1e-6 and abs(design["PLATE_RELIEF"] - .20) < 1e-6
floor = seat - lib["M2_INSERT_PILOT_DEPTH"]
report = dict(
    CAD_sha256=hashlib.sha256(cad.read_bytes()).hexdigest(),
    radius_mm=radius,
    expanded_radius_mm=growth,
    upward_growth_mm=lib["UPWARD_GROWTH"],
    insert_recess_mm=design["INSERT_RECESS"],
    plate_relief_mm=design["PLATE_RELIEF"],
    head_recess_mm=design["HEAD_RECESS"],
    head_pocket_diameter_mm=2 * design["HEAD_POCKET_RADIUS"],
    nominal_engagement_mm=round(engagement, 3),
    plate_web_mm=round(web, 3),
    pilot_floor_mm=round(floor, 3),
    mounts={},
)
# Bounds include the full nominal screw head and pad as well as the expanded boss.
zmax = top + lib["TOP_THICKNESS"] + 0.3
centres = {}
latch = base["latch_parts"]()
for side, shift in [("left", V(-148.55, 0, 0)), ("right", V(20.05, 6, 0))]:
    data = lib["_board_data"](design["ROOT"] / "pcb" / lib["PCB_FILENAMES"][side])
    tray, plate, pcb = (
        parts[side + "_tray"],
        parts[side + "_plate"],
        refs[side + "_PCB_reference"],
    )
    holes = [dict(cad_x=x, cad_y=y) for x, y in design["centres"](lib, side, data)]
    centres[side] = []
    # Verify the actual C solids after rails, hinge arms and wiring have been added.
    lib["_check_mounts"](
        side,
        holes,
        tray.translated(-shift),
        plate.translated(-shift),
        pcb.translated(-shift),
        data,
        top,
        radius,
        insert_recess=design["INSERT_RECESS"],
        plate_relief=design["PLATE_RELIEF"],
        head_recess=design["HEAD_RECESS"],
        head_radius=design["HEAD_POCKET_RADIUS"],
    )
    # Exclude the shared integral foot under the left ramp, retain the
    # complete rising stop and the full contact surface.
    stop = base["closed_stop"](side == "left")
    if side == "left":
        stop = stop.common(base["box"](-28, -5, 4.301, 35, 90, 20))
    for i, hole in enumerate(holes):
        x, y = hole["cad_x"] + shift.x, hole["cad_y"] + shift.y
        centres[side].append((x, y))
        boss = Part.makeCylinder(growth, top - floor, V(x, y, floor))
        melt = Part.makeCylinder(
            lib["MELT_DIAMETER"] / 2, lib["UPWARD_GROWTH"], V(x, y, seat)
        )
        head = Part.makeCylinder(2, 0.3, V(x, y, head_seat))
        driver = Part.makeCylinder(2.2, 20, V(x, y, head_seat))
        # Hinge leaf roots are integral to the tray. Protect the pin, raised
        # stops, latch housing, power wiring and adjacent switch envelopes.
        targets = {
            "hinge_front": refs["Hinge_hardware_front"],
            "hinge_rear": refs["Hinge_hardware_rear"],
            "pcb": pcb,
            "keys": refs["Keys_" + side],
            "latch": latch[0 if side == "right" else 3],
            "end_stops": stop,
        }
        if side == "right":
            targets.update(
                wires=refs["Power_wire_internal_reserved"],
                battery=parts["battery_cap"],
                latch_cap=parts["latch_cap"],
                ball_cover=parts["trackball_cover"],
                xiao=refs["right_XIAO_reference"],
            )
        # The rim is closer than the ceiling. Check both the nearest
        # point and the available height inside the recess separately.
        probe = Part.makeCylinder(1.9, lib["UPWARD_GROWTH"], V(x, y, seat))
        axial_gap = probe.distToShape(plate)[0]
        assert abs(axial_gap - .45) < 1e-5
        assert head.common(plate).Volume < 1e-6
        gaps = dict(melt_to_plate=melt.distToShape(plate)[0],
                    melt_axial=round(axial_gap, 4))
        for label, solid in targets.items():
            gaps[label] = min(q.distToShape(solid)[0] for q in (boss, head))
            assert driver.distToShape(solid)[0] > 0, (side, i, label, "driver")
        assert min(gaps.values()) > 0, (side, i, gaps)
        assert driver.common(plate).Volume < 1e-6
        assert driver.common(tray).Volume < 1e-6
        # A strip of material remains below each blind pilot.
        bottom = Part.makeCylinder(1.6, floor, V(x, y, 0))
        assert bottom.cut(tray).Volume < 1e-6, (side, i, "pilot breaks through")
        report["mounts"][side + str(i)] = dict(xy_mm=[x, y], gaps_mm=gaps)

# Rotation about Y preserves the separation from the transverse cable.
cable = runpy.run_path(str(here / "cable.py"))
ys = [v[1] for a in range(0, 181, 5) for v in cable["mesh"](a)["vertices"]]
gap = min(
    max(min(ys) - y, y - max(ys)) - growth
    for coords in centres.values()
    for x, y in coords
)
assert gap > 0
report["ribbon_y_clearance_mm"] = gap

# Continuous bound in the opposing half's frame. Reflect X for the right
# side so either moving mount starts on the negative side. For each 1-degree
# interval project the four XZ corners at the midpoint. Expand the bounds
# by the maximum chord any corner can travel over the half interval.
axis = base["AXIS_Z"]
left = [s for n, s in parts.items() if n.startswith("left_")]
right = [s for n, s in parts.items() if not n.startswith("left_")]
for name, shape in refs.items():
    (
        left
        if name.startswith("left_") or name in ("Keys_left", "Closure_magnets_left")
        else right
    ).append(shape)
# Include the opposing expanded mounts in the same bounding box.
for side, items in [("left", left), ("right", right)]:
    items.extend(Part.makeCylinder(growth, zmax, V(x, y, 0)) for x, y in centres[side])
for side, opposite in [("left", right), ("right", left)]:
    bb = Part.makeCompound(opposite).BoundBox
    near = bb.XMin if side == "left" else -bb.XMax
    lower_bound = math.inf
    for x, y in centres[side]:
        corners = [
            (u, v)
            for u in (-abs(x) - growth, -abs(x) + growth)
            for v in (-axis, zmax - axis)
        ]
        extra = (
            2 * max(math.hypot(u, v) for u, v in corners) * math.sin(math.radians(0.25))
        )
        for degree in range(180):
            angle = math.radians(degree + 0.5)
            c, s = math.cos(angle), math.sin(angle)
            xmax = max(u * c + v * s for u, v in corners)
            zmin = axis + min(v * c - u * s for u, v in corners)
            gap = math.hypot(max(0, near - xmax), max(0, zmin - bb.ZMax)) - extra
            assert gap > 0, (side, x, y, degree, gap)
            lower_bound = min(lower_bound, gap)
    report[side + "_to_opposite_lower_bound_mm"] = lower_bound
(out / "mount-validation.json").write_text(json.dumps(report, indent=2) + "\n")
print("MOUNTS_OK", len(report["mounts"]))
