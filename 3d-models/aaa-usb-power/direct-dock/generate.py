"""Generate and check the direct-plug AAA enclosure in FreeCAD (mm)."""
from itertools import combinations
import json
import os
from pathlib import Path
import runpy

import FreeCAD as App
import Mesh
import MeshPart
import Part

HERE = Path(__file__).resolve().parent
OUT = HERE / "generated"
ROOT = HERE.parents[1]
VIEW = Path(os.environ["KOMORO_AAA_DOCK_MESHES"])
V = App.Vector
X, Y, Z = V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)
EPS = 1e-5
LENGTH, DEPTH, HEIGHT = 96, 24, 20
SEAM = 18
PLUG_X, PLUG_Z, BODY_Y = 14.1, 9.1, 79.2
HOLDER_CLIP_POINTS = [(43, 4), (77, 4)]
LID_POINTS = [(4.9, 18.9), (91, 20.3)]
CLAMP_POINTS = [(6.6, 5), (21.6, 5)]
ELECTRONICS_POINTS = [(4.9, 10.4), (32.6, 9.1)]
# See the XIAO STEP measurements in FreeCAD/generate-keyboard-case.py.
USB_MOUTH_FROM_FOOTPRINT = 12.3
LOW_HEAD_PROJECTION = 0.3
FOLDING_FOOT_HEIGHT = 2.0
CONTOUR_GAP = 0.65
CONTOUR_PITCH = 0.5
LATERAL_ALLOWANCE = 0.45
MAX_FRONT_EXTENSION = 6.0


def box(x, y, z, a, b, c):
    return Part.makeBox(a - x, b - y, c - z, V(x, y, z))


def rounded(x, y, z, a, b, c, radius):
    shape = box(x, y, z, a, b, c)
    return shape.makeFillet(radius, [edge for edge in shape.Edges if edge.BoundBox.ZLength > EPS])


def cyl(radius, length, point, axis=Z):
    return Part.makeCylinder(radius, length, V(*point), axis)


def fuse(first, others):
    return first.multiFuse(list(others)).removeSplitter()


def mesh(shape, path, printable=False):
    if printable:
        bounds = shape.BoundBox
        shape = shape.translated(V(-bounds.XMin, -bounds.YMin, -bounds.ZMin))
    result = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.055, AngularDeflection=0.18, Relative=False)
    result.write(str(path))
    if printable:
        reopened = Mesh.Mesh(str(path))
        assert reopened.isSolid() and reopened.countComponents() == 1, path


def clear(first, second, label):
    volume = first.common(second).Volume
    assert volume < EPS, (label, volume)


def drill(z, height, points, radius):
    return Part.makeCompound([cyl(radius, height, (x, y, z)) for x, y in points])


def front_profile(keyboards):
    """Find a common upper bound for the rear edges under each X interval."""
    triangles = []
    for keyboard in keyboards.values():
        xiao = keyboard["XIAO"].BoundBox
        dx = (xiao.XMin + xiao.XMax) / 2 - PLUG_X
        for name in ("RightBase", "RightTop", "Keys", "PowerCover", "RearLid"):
            if name not in keyboard:
                continue
            vertices, facets = keyboard[name].tessellate(0.06)
            for facet in facets:
                points = [(vertices[i].x-dx, vertices[i].y) for i in facet]
                xx, yy = zip(*points)
                if max(yy) >= BODY_Y-MAX_FRONT_EXTENSION-1 and max(xx) > -1 and min(xx) < LENGTH+1:
                    triangles.append((min(xx), max(xx), points))

    def rear_limit(lo, hi):
        limit = BODY_Y-MAX_FRONT_EXTENSION
        for xmin, xmax, points in triangles:
            if xmax < lo or xmin > hi:
                continue
            for x, y in points:
                if lo <= x <= hi:
                    limit = max(limit, y)
            for (x0,y0),(x1,y1) in zip(points, points[1:] + points[:1]):
                for boundary in (lo, hi):
                    if min(x0,x1) < boundary < max(x0,x1):
                        limit = max(limit, y0+(y1-y0)*(boundary-x0)/(x1-x0))
        return limit

    profile = []
    for i in range(round(LENGTH/CONTOUR_PITCH)+1):
        x = i*CONTOUR_PITCH
        reach = CONTOUR_PITCH + LATERAL_ALLOWANCE
        edge_y = rear_limit(x-reach, x+reach) - BODY_Y + CONTOUR_GAP
        # Round the two ends back into the existing case corners.
        end_blend = max(0, 1-min(x,LENGTH-x)/4)
        y = edge_y * (1-end_blend) + 4.1 * end_blend
        profile.append((x,round(max(edge_y,y),3)))
    # Remove redundant vertices along straight segments before extrusion.
    simplified = [profile[0]]
    for i in range(1,len(profile)-1):
        a, b, c = simplified[-1], profile[i], profile[i+1]
        if abs((b[1]-a[1])*(c[0]-b[0])-(c[1]-b[1])*(b[0]-a[0])) > 1e-7:
            simplified.append(b)
    return simplified + [profile[-1]]


def front_prism(profile, z0, z1):
    outline = [V(x,y,z0) for x,y in [*profile,(LENGTH,7),(0,7),profile[0]]]
    return Part.Face(Part.makePolygon(outline)).extrude(V(0,0,z1-z0))


def enclosure(profile):
    outer = fuse(rounded(0, 0, 0, LENGTH, DEPTH, SEAM, 4), [front_prism(profile,0,SEAM)])
    cavity = rounded(2, 2, 2, LENGTH - 2, DEPTH - 2, SEAM + 1, 2)
    body = outer.cut(cavity).cut(box(8.65,-8,6.12,19.55,2.1,SEAM+0.1))
    body = fuse(body, [
        box(8.95,1.8,1.8,19.25,7.65,6.15),
        box(41,8,1.8,78,9.2,4.5), box(41,18.75,1.8,78,19.95,4.5),
        box(37,6.3,1.8,81,7.25,6.75), box(37,20.75,1.8,81,21.7,6.75),
        box(82.2,3.4,1.8,85.6,6.4,13.5), box(91.7,3.4,1.8,93.8,6.4,13.5),
        box(34.6,7.6,1.8,35.1,8.9,7.5), box(86.65,7.6,1.8,87.3,8.9,7.5),
        *[cyl(3.05, 16.2, (x,y,1.8)) for x,y in LID_POINTS],
        *[cyl(2.1, 11.55, (x,y,1.8)) for x,y in CLAMP_POINTS],
        *[cyl(2.8, 14.8, (x,y,1.8)) for x,y in HOLDER_CLIP_POINTS],
        *[cyl(2.05, 9.4, (x,y,1.8)) for x,y in ELECTRONICS_POINTS],
    ])
    body = body.cut(drill(13.4,4.7,LID_POINTS,0.85)).cut(drill(9.1,4.35,CLAMP_POINTS,0.85))
    body = body.cut(drill(12.7,4.1,HOLDER_CLIP_POINTS,0.85))
    body = body.cut(drill(7.7,3.7,ELECTRONICS_POINTS,0.85)).removeSplitter()
    cover = fuse(rounded(0,0,SEAM,LENGTH,DEPTH,HEIGHT,4), [front_prism(profile,SEAM,HEIGHT)])
    register = rounded(2.25,2.25,16.9,93.75,21.75,18.1,1.75).cut(
        rounded(3.4,3.4,16.7,92.6,20.6,18.2,0.6))
    register = register.cut(drill(16.7,2,LID_POINTS,3.35))
    register = register.cut(drill(16.7,1.3,HOLDER_CLIP_POINTS,2.7))
    register = register.cut(box(84.15,2.85,16.75,93.65,7.35,17.3))
    register = register.cut(box(35.1,20.5,16.75,86.7,20.85,17.25))
    # Close the plug slot at the front, leaving space for the upper clamp.
    apron = front_prism(profile,12.1,18.15).common(box(8.9,-8,12.1,19.3,1.8,18.15))
    cover = fuse(cover, [register,apron,
        box(85.2,2.85,17.25,90.1,3.7,18.1), box(85.2,6.0,17.25,90.1,6.85,18.1)])
    cover = cover.cut(box(85.4,3.3,17,92.8,6,20.1))
    cover = cover.cut(drill(16.7,3.5,LID_POINTS,1.15)).cut(drill(19.6,0.6,LID_POINTS,2.15))
    clamp = box(3.9,2.1,11.95,24.3,7.6,15.45)
    # The outer ears seat on the posts; the bridge leaves 0.25 mm for a pad.
    feet = [cyl(2.35,0.65,(x,y,13.35)) for x,y in CLAMP_POINTS]
    clamp = clamp.cut(box(3.8,2,11.9,8.9,7.7,13.35)).cut(box(19.3,2,11.9,24.4,7.7,13.35))
    clamp = fuse(clamp,feet)
    clamp = clamp.cut(drill(12.9,3,CLAMP_POINTS,1.15)).cut(drill(14.85,0.8,CLAMP_POINTS,2.05))
    return body, cover.removeSplitter(), clamp.removeSplitter()


def battery_access(lid):
    """Leave the cell opening exposed while the lid shrouds the circuitry."""
    opening = fuse(rounded(36.6,8.2,16.5,85.2,20,20.1,1.5), [
        rounded(55.6,5.6,16.5,64.4,9.8,20.1,1.5),
    ])
    return lid.cut(opening).removeSplitter()


def retainers():
    clips = []
    for x,y in HOLDER_CLIP_POINTS:
        base = cyl(2.5,1.3,(x,y,16.6)).cut(box(x-3,1,16.5,x+3,2.18,18))
        arm = fuse(base, [
            box(x-1.75,4.4,17.15,x+1.75,8.55,17.9),
        ]).cut(drill(16.5,1.55,[(x,y)],1.1))
        arm = arm.cut(drill(17.54,0.5,[(x,y)],2.11))
        clips.append(arm.removeSplitter())

    board = fuse(box(4.9,9.3,11.2,32.6,11.55,12.6), [
        *[cyl(2.2,1.4,(x,y,11.2)) for x,y in ELECTRONICS_POINTS],
        box(9.2,10.5,9.35,11.2,16.3,12.6),
        box(24.0,10.5,7.0,26.0,14.6,12.6),
        box(27.9,4.65,6.9,30.0,10.8,12.6),
    ]).cut(drill(11.05,1.65,ELECTRONICS_POINTS,1.15))
    return {"HolderClipA":clips[0],"HolderClipB":clips[1],"ElectronicsClamp":board.removeSplitter()}


def references(plug_start):
    plug_end = plug_start + 15
    outer = box(35.4,7.5,5,86.4,20.5,17)
    parts = {
        "Holder": outer.cut(box(36.8,8.3,5.8,85,19.7,17.2)),
        "Cell": cyl(5.25,44.5,(38.65,14,11.4),X),
        "Terminals": Part.makeCompound([box(35.8,9,2.2,40.8,18,5), box(82.3,9,2.2,87.5,18,5)]),
        "PTC": box(20.8,11.6,3,35,19.8,6.6),
        "Boost": box(8.5,13.4,3,20.3,21.15,9),
        "Diode": fuse(cyl(1.3,3.7,(28.15,4.8,4.5),X), [
            cyl(0.32,4.6,(24.5,4.8,4.5),X), cyl(0.32,3.4,(31.1,4.8,4.5),X)]),
        "Switch": box(84.5,3.15,13.5,93.3,7.05,17),
        "Actuator": box(86.6,3.8,17,90.3,5.55,21),
        "PlugBody": rounded(PLUG_X-5.2,plug_start,PLUG_Z-2.6,PLUG_X+5.2,plug_end,PLUG_Z+2.6,1.0),
        "PlugTip": rounded(PLUG_X-4.1,plug_start-5.9,PLUG_Z-1.2,PLUG_X+4.1,plug_start,PLUG_Z+1.2,0.5),
        "PlugTail": cyl(1.5,5.65,(PLUG_X,plug_end,PLUG_Z),Y),
    }
    return parts, outer


def checks(structural, components, holder):
    body, lid = (structural[name] for name in ("Body","Lid"))
    assert all(shape.isValid() and len(shape.Solids)==1 for shape in structural.values())
    for (name,a),(other,b) in combinations(structural.items(),2):
        clear(a,b,(name,other))
    envelopes = dict(components,Holder=holder,Diode=box(24.4,3.3,3,34.7,6.35,6.6))
    del envelopes["Cell"]
    combined = Part.makeCompound(list(structural.values()))
    fit = {}
    for name,part in envelopes.items():
        clear(part,combined,name)
        fit[name] = round(combined.distToShape(part)[0],4)
    for (name,a),(other,b) in combinations(envelopes.items(),2):
        clear(a,b,(name,other))
    cell = components["Cell"]
    clear(cell,components["Holder"],"cell seated")
    clear(cell,combined,"cell seated in assembled enclosure")
    clear(body,box(35.4,7.5,5,86.4,20.5,36),"holder removal with lid off")
    clear(lid,box(85.55,3.7,17,91.35,5.65,21),"switch sweep")
    # The complete service envelope includes the displacement needed to
    # unload a typical spring before lifting the cell.
    battery_lift = box(37.85,8.75,16.65,83.95,19.25,31.5)
    clear(combined,battery_lift,"cell lift through open access slot")
    under_lid = Part.makeCompound([part for name,part in structural.items() if name != "Lid"]
                                   + list(envelopes.values()))
    for dz in (0.25,1,3,8,15):
        clear(under_lid,lid.translated(V(0,0,dz)),"lid opening path")
    return {"case_mm":[LENGTH,DEPTH,HEIGHT], "closest_nominal_clearance_mm":fit,
            "battery_opening_nominal_mm":[48.6,11.8],
            "battery_service_vertical_path_overlap_mm3":0,
            "internal_overlap_mm3":0, "checked_lid_lifts_mm":[0.25,1,3,8,15]}


def open_shapes():
    split = App.openDocument(str(ROOT / "FreeCAD/generated/torabo-tsuki-om-keyboard-case.FCStd"))
    folding = App.openDocument(str(ROOT / "folding-unibody/short-cable/generated/folding-unibody-rev-a.FCStd"))
    fixed = App.openDocument(str(ROOT / "FreeCAD/generated/fixed19/Komoro-Fixed19.FCStd"))
    attrs = {
        "RightBase":"Print_right_tray","RightTop":"Print_right_plate","LeftBase":"Print_left_tray",
        "CableCover":"Print_right_cable_cover","RightPCB":"Reference_right_PCB_reference",
        "LeftTop":"Print_left_plate","Keys":"Reference_Keys_right","LeftKeys":"Reference_Keys_left",
        "PowerCover":"Print_battery_cap","FrontLid":"Print_power_lid","RearLid":"Print_power_rear_lid",
        "BallCover":"Print_trackball_cover","Ball":"Reference_Trackball_visual_only","XIAO":"Reference_right_XIAO_reference",
    }
    fold = {name:folding.getObject(attr).Shape.copy() for name,attr in attrs.items()}
    split_shapes = {
        "RightBase":split.right_BottomTray.Shape.copy(), "RightTop":split.right_TopPlate.Shape.copy(),
        "LeftBase":split.left_BottomTray.Shape.translated(V(-144,0,0)),
        "LeftTop":split.left_TopPlate.Shape.translated(V(-144,0,0)),
        "BallCover":fixed.Cover.Shape.copy(),"Ball":fixed.Ball.Shape.copy(),
        "XIAO":split.right_XIAO_reference.Shape.copy(),"RightPCB":split.right_PCB_reference.Shape.copy(),
    }
    for side,name in (("left","LeftKeys"),("right","Keys")):
        original = split.getObject(f"{side}_PCB_reference").Shape.BoundBox
        new = folding.getObject(f"Reference_{side}_PCB_reference").Shape.BoundBox
        split_shapes[name] = fold[name].translated(V(
            original.XMin-new.XMin-(144 if side=="left" else 0),original.YMin-new.YMin,0))
    return {"Split":split_shapes,"Folding":fold}


def usb_datums(keyboards):
    case_design = runpy.run_path(str(ROOT / "FreeCAD/generate-keyboard-case.py"), run_name="library")
    offset_x, offset_y = case_design["XIAO_ASSEMBLY_CENTER_OFFSET"]
    return {
        version: V(
            keyboard["XIAO"].BoundBox.Center.x + offset_y,
            keyboard["XIAO"].BoundBox.Center.y - offset_x + USB_MOUTH_FROM_FOOTPRINT,
            keyboard["RightPCB"].BoundBox.ZMax + case_design["XIAO_USB_CENTER_HEIGHT"],
        )
        for version, keyboard in keyboards.items()
    }


def desktop_reference(keyboard, position):
    """Use the main tray underside as the mounting datum in both versions."""
    base_z = keyboard["RightBase"].BoundBox.ZMin
    below_base_z = base_z
    foot_height = 0.0
    if "CableCover" in keyboard:
        below_base_z = keyboard["CableCover"].BoundBox.ZMin - LOW_HEAD_PROJECTION
        foot_height = FOLDING_FOOT_HEIGHT
        # Reference feet are for the desktop render and fit check only.
        for name, points, bottom in (
            ("KeyboardFeet", [(55,20),(114,20),(55,65),(114,65)], base_z),
            ("PowerFeet", [(position.x+x,position.y+y) for x in (10,86) for y in (8,19)], position.z),
        ):
            keyboard[name] = Part.makeCompound([cyl(3,foot_height,(x,y,bottom-foot_height))
                                                 for x,y in points])
            assert all(abs(foot.BoundBox.ZMax - bottom) < 1e-6 for foot in keyboard[name].Solids)

    desk_z = base_z - foot_height
    assert below_base_z >= desk_z - 1e-6
    assert abs(position.z - base_z) < 1e-6
    return desk_z, foot_height, below_base_z


def check_external(parts, keyboards, datums, plug_start):
    report, placements = {}, {}
    moving_labels = ("LeftBase","LeftTop","LeftKeys")
    for version, keyboard in keyboards.items():
        port = datums[version]
        position = V(port.x-PLUG_X,BODY_Y,0)
        assert abs(port.z-(position.z+PLUG_Z)) < 1e-6, (version,"direct-solder USB-C height")
        assert abs(port.y-(position.y+plug_start)) < 1e-6, (version,"USB-C mating plane")
        desk_z, foot_height, lowest = desktop_reference(keyboard, position)
        hardware = Part.makeCompound([shape for name,shape in keyboard.items()
                                      if name not in ("XIAO","PowerFeet")])
        rendered = [name for name in keyboard if name not in ("XIAO","RightPCB")]
        placements[version] = dict(offset=list(position), names=rendered, desk_z=desk_z)
        outer_names = ("Body","Lid","Clamp","PlugBody","Actuator")
        installed = {name:parts[name].translated(position) for name in outer_names}
        if foot_height:
            installed["PowerFeet"] = keyboard["PowerFeet"]
            # Check all of each pad's top surface sits under its own flat case.
            for name, base in (("PowerFeet",installed["Body"]),("KeyboardFeet",keyboard["RightBase"])):
                probe = keyboard[name].translated(V(0,0,0.1))
                assert abs(base.common(probe).Volume - probe.Volume*0.1/foot_height)<1e-5, name
        for name,shape in installed.items():
            clear(shape,hardware,(version,name))
        plug = parts["PlugTip"].translated(position)
        clear(plug,hardware,(version,"USB-C metal plug"))
        for amount in (0.5,2,4,8,12):
            for name,shape in {**installed,"PlugTip":plug}.items():
                clear(shape.translated(V(0,amount,0)),hardware,(version,"unplug",amount,name))
        housing_gap = min(hardware.distToShape(installed[name])[0] for name in ("Body","Lid"))
        assert housing_gap >= 0.45, (version,"printed housing clearance",housing_gap)
        moulding_gap = hardware.distToShape(installed["PlugBody"])[0]
        assert moulding_gap >= 0.35, (version,"plug moulding clearance",moulding_gap)
        assert abs(installed["Body"].BoundBox.ZMin - position.z)<1e-6
        report[version] = {
            "right_pcb_top_z_mm":round(keyboard["RightPCB"].BoundBox.ZMax,3),
            "xiao_usb_c_mouth_xyz_mm":[round(value,3) for value in port],
            "tray_and_power_case_bottom_z_mm":position.z,
            "desk_z_mm":round(desk_z,3),
            "matched_reference_feet_effective_height_mm":foot_height,
            "keyboard_lowest_rigid_z_mm":round(lowest,3),
            "xiao_port_and_plug_axis_from_desk_mm":round(port.z-desk_z,3),
            "port_axis_height_difference_mm":round(port.z-(position.z+PLUG_Z),6),
            "housing_to_keyboard_mm":round(housing_gap,4),
            "plug_moulding_to_keyboard_mm":round(moulding_gap,4),
            "unplug_offsets_mm":[0.5,2,4,8,12],
        }
        for name in rendered:
            mesh(keyboard[name], VIEW / f"{version}-{name}.stl")
        if version=="Folding":
            axis_z = runpy.run_path(str(ROOT / "folding-unibody/generate.py"),run_name="library")["AXIS_Z"]
            folding_angles = sorted(set(range(0,181,5)) | set(range(175,181)))
            swept = {**installed, "PlugTip":plug}
            for name in moving_labels:
                moving = keyboard[name]
                for angle in folding_angles:
                    rotated = moving.copy()
                    rotated.rotate(V(0,0,axis_z),Y,angle)
                    for other, shape in swept.items():
                        if rotated.BoundBox.intersect(shape.BoundBox):
                            clear(rotated,shape,(other,name,angle))
                    if angle==180:
                        mesh(rotated,VIEW/f"Closed-{name}.stl")
            report[version]["folded_angles_checked_deg"] = folding_angles
            placements["Closed"] = placements[version]
    return report, placements


def main():
    OUT.mkdir(exist_ok=True)
    VIEW.mkdir(parents=True,exist_ok=True)
    keyboards = open_shapes()
    datums = usb_datums(keyboards)
    plug_start = datums["Split"].y-BODY_Y
    profile = front_profile(keyboards)
    body,lid,clamp = enclosure(profile)
    structural = dict(Body=body,Lid=battery_access(lid),Clamp=clamp,**retainers())
    components,holder = references(plug_start)
    screw_heads = Part.makeCompound([
        drill(14.85,0.3,CLAMP_POINTS,1.95),
        drill(17.54,0.3,HOLDER_CLIP_POINTS,1.95),
        drill(12.6,0.3,ELECTRONICS_POINTS,1.95),
    ])
    parts = dict(structural, InternalScrews=screw_heads, **components)
    report = checks(structural,components,holder)
    report["case_mm"] = [round(value,3) for value in
                         (body.BoundBox.XLength,body.BoundBox.YLength,HEIGHT)]
    report["front_contour"] = {"nominal_offset_mm":CONTOUR_GAP, "profile_xy_mm":profile}
    report["keyboard_fit"], placements = check_external(parts,keyboards,datums,plug_start)
    doc = App.newDocument("KomoroAAADirect")
    for name,shape in parts.items():
        obj = doc.addObject("Part::Feature",name)
        obj.Shape = shape
        mesh(shape,VIEW/f"{name}.stl")
    doc.recompute()
    doc.saveAs(str(OUT / "komoro-aaa-direct.FCStd"))
    for name, shape in structural.items():
        shape = shape.copy()
        if name in ("Lid","HolderClipA","HolderClipB","ElectronicsClamp"):
            shape.rotate(V(),X,180)
        if name != "HolderClipB":
            filename = {"ElectronicsClamp":"electronics-clamp","HolderClipA":"holder-clip"}.get(name,name.lower())
            mesh(shape,OUT/f"{filename}.stl",printable=True)
    (VIEW / "scenes.json").write_text(json.dumps(placements))
    (OUT / "validation.json").write_text(json.dumps(report,indent=2)+"\n")
    print("DIRECT_OK",report,flush=True)


if __name__ == "__main__":
    main()
