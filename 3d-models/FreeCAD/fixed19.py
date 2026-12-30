"""Run from repository root using freecadcmd -c "exec(open('3d-models/FreeCAD/fixed19.py').read())"."""
from pathlib import Path
import math, json, runpy
import FreeCAD as A, Part, MeshPart

V = A.Vector
Z = V(0, 0, 1)
Y = V(0, 1, 0)

C = V(61.5, 5, 0)
h = 11.3
origin = V(0, 0, h)
R = 9.525
az = 5.25
ar = math.sqrt((R + 2) ** 2 - (h - az) ** 2)
split = 6.15
tilt = 22
rim_top = 19.0
throat = 7.15
clear_radius = 9.99
split_sensor_roof_lift = 0.50
sensor_hit_drop = 3.25
sensor_standoff = 1.98
cover_shoulder_height = 14.65


def box(x, y, z, a, b, c):
    return Part.makeBox(a - x, b - y, c - z, V(x, y, z))


def cyl(x, y, r, z, t):
    return Part.makeCylinder(r, t - z, V(x, y, z))


def rnd(x, y, z, a, b, c, r):
    p = box(x, y, z, a, b, c)
    return p.makeFillet(r, [e for e in p.Edges if e.BoundBox.ZLength > 0.1])


def rot(p, ang):
    p.rotate(V(), Z, ang)
    return p


def sensor(x, y, z, a, b, c):
    p = box(x, y, z, a, b, c)
    p.rotate(V(), Y, tilt)
    p.translate(origin)
    return p


def split_sensor_fit():
    """Locate the optical face from the validated low position on the ball."""
    pitch = math.asin(sensor_hit_drop / R)
    angle = math.degrees(pitch)
    standoff = R + sensor_standoff
    lens_center = origin + V(standoff * math.cos(pitch), 0, -standoff * math.sin(pitch))
    rotation = A.Rotation(Y, angle)
    shoulder = lens_center - rotation.multVec(V(11.5, 0, 0))

    def locate(x, y, z):
        return shoulder + rotation.multVec(V(x, y, z))

    def place(bounds):
        part = box(*bounds)
        part.rotate(V(), Y, angle)
        part.translate(shoulder)
        return part

    # Approximate the assembly in IMG_7309–7311. Keep the lens face
    # datum, with the PCB behind it and the FFC on the lens side.
    dimensions = {
        "SensorPCB": (15.2, -4.75, -3.9, 16.8, 9.75, 3.9),
        "Lens": (11.5, -4.75, -4.0, 15.2, 4.75, 4.0),
        "Connector": (13.65, 4.65, -2.85, 15.2, 9.4, 2.85),
        "LensMountA": (16.8, 1.5, -3.6, 17.35, 4.4, -1.0),
        "LensMountB": (16.8, -4.5, 0.5, 17.35, -2.2, 3.7),
    }
    connector_entry = (13.65, 9.2, -2.05, 15.0, 12.4, 2.05)
    cable_bounds = (12.5, 9.0, -2.6, 16.0, 13.5, 2.6)
    fitted = {name: place(bounds) for name, bounds in dimensions.items()}
    cable_entry = place(connector_entry)
    window = place((6, -3.4, -2.65, 11.8, 3.4, 2.65))
    cable_space = place(cable_bounds)

    def sweep(bounds, margin, upward):
        x0, y0, z0, x1, y1, z1 = bounds
        y = y0 - margin
        x0 -= margin
        x1 += margin
        z0 -= margin
        z1 += margin
        left = locate(x0, y, z0)
        right = locate(x1, y, z1)
        if upward:
            corner = locate(x1, y, z0)
            end = 20
        else:
            corner = locate(x0, y, z1)
            lift = V(0, 0, split_sensor_roof_lift)
            left, corner, right = left + lift, corner + lift, right + lift
            end = 0
        outline = [V(left.x, left.y, end), left, corner, right, V(right.x, right.y, end)]
        return Part.Face(Part.makePolygon(outline + [outline[0]])).extrude(
            V(0, y1 - y + margin, 0)
        )

    # Keep the PCB edge fit tighter than the component pockets and
    # leave the connector end free for the cable.
    margins = {name: 0.25 for name in dimensions}
    margins["SensorPCB"] = 0.15
    tray_cut = window.multiFuse([
        cable_space, *(sweep(bounds, margins[name], True) for name, bounds in dimensions.items())
    ]).removeSplitter()
    # Open the bottom of the optical window through the cover's mating
    # plane while keeping the window's side edges and the PCB seat.
    lower_face = min(window.Faces, key=lambda face: face.normalAt(0, 0).z)
    window_underside = lower_face.extrude(V(0, 0, -window.BoundBox.ZMax))
    cover_cut = window.multiFuse([
        window_underside, cable_space,
        *(sweep(bounds, margins[name], False) for name, bounds in dimensions.items())
    ]).removeSplitter()
    return fitted, cable_entry, tray_cut, cover_cut, window


def ball_guide_direction(yaw, pitch):
    azimuth, elevation = map(math.radians, (yaw, pitch))
    return V(
        math.cos(elevation) * math.cos(azimuth),
        math.cos(elevation) * math.sin(azimuth),
        math.sin(elevation),
    )


right_shim_axes = ((-17, 27), (26, 25))
right_shim_gap = 0.08
right_shim_seat_radius = 1.15


def split_right_shims(thickness):
    """Model a thin adhesive shim on each circular adjustment seat."""
    shims = []
    for angles in right_shim_axes:
        direction = ball_guide_direction(*angles)
        start = origin + direction * (R + right_shim_gap - thickness)
        shims.append(Part.makeCylinder(1.05, thickness, start, direction))
    return shims


def split_ball_guides():
    """Make two shim seats and keep the other three rounded contacts."""
    approach = cyl(0, 0, R + 0.10, split, h)
    backing = Part.makeSphere(10.40, origin)
    guides = []
    # The two flat 2.3 mm faces carry replaceable adhesive shims.
    for angles in right_shim_axes:
        direction = ball_guide_direction(*angles)
        start = origin + direction * (R + right_shim_gap)
        radius = 1.80
        center = start + direction * math.sqrt(radius**2 - right_shim_seat_radius**2)
        behind_face = Part.makeCylinder(3.5, 4, start, direction)
        pad = Part.makeSphere(radius, center).common(behind_face)
        guides.append(pad.common(Part.makeSphere(10.60, origin)).removeSplitter())
    # One upper stop and two opposing left stops.
    for yaw, pitch, gap, radius in (
        (16, 44, 0.14, 1.60),
        (149, -6.5, 0.095, 1.85),
        (211, -6.5, 0.095, 1.85),
    ):
        direction = ball_guide_direction(yaw, pitch)
        center = origin + direction * (R + gap + radius)
        bump = Part.makeSphere(radius, center).common(backing).cut(approach)
        if pitch < 0:
            # Keep the left bumps below the guide tops so they print into
            # the wall instead of extending above it as a thin edge.
            top = 10.85
            bump = bump.common(box(-20, -20, split, 20, 20, top)).removeSplitter()
            top_edges = [edge for edge in bump.Edges if edge.BoundBox.ZMin > top - 0.0001]
            bump = bump.makeFillet(0.12, top_edges)
        guides.append(bump.removeSplitter())
    return guides


def split_keeper_crest():
    """Back the upper bump with a rounded local rise in the keeper wall."""
    top = rim_top + 0.76
    blank = rnd(6.25, -2.40, 17.70, 8.65, 2.40, top, 0.50)
    top_edges = [edge for edge in blank.Edges if edge.BoundBox.ZMin > top - 0.0001]
    rounded = rot(blank.makeFillet(0.72, top_edges), 16)
    return rounded.cut(Part.makeSphere(clear_radius, origin)).removeSplitter()


def split_holder_stops():
    """Limit lift at both cheeks of each existing bearing holder."""
    return [
        rot(box(ar + 0.8, y0, 6.75, ar + 1.58, y1, 7.35), a)
        for a in (60, 180, 300)
        for y0, y1 in ((-2.0, -1.4), (1.4, 2.8))
    ]


def travel_to_cover(cover, direction):
    lo, hi = 0.0, 1.0
    for _ in range(20):
        mid = (lo + hi) / 2
        center = Part.Vertex(origin + direction * mid)
        if center.distToShape(cover)[0] < R:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def axle(r, w):
    return Part.makeCylinder(r, 2 * w, V(ar, -w, az), Y)


def bearing_holder():
    """U carrier. Screw travels from -Y through clearance, race and pilot."""

    def bore(r, start, end):
        return Part.makeCylinder(r, end - start, V(ar, start, az), Y)

    # A small land at each end restrains the inner ring, leaving the
    # outside of each cheek clear of the rotating outer race.
    holder = rnd(ar - 1.25, -2.15, 1.65, ar + 1.25, 3.05, 6.65, 0.32)
    holder = holder.cut(box(ar - 2, -1.29, 2.94, ar + 2, 1.29, 7))
    holder = holder.fuse(bore(0.97, -1.30, -1.10)).fuse(bore(0.97, 1.10, 1.30))
    holder = holder.cut(bore(0.81, -3, 0)).cut(bore(0.575, 0, 4)).removeSplitter()
    head = bore(1.4, -3.15, -2.15)
    head = head.makeFillet(0.28, [e for e in head.Edges if e.BoundBox.YMax < -3.14])
    for dx, dz in [(0.75, 0.14), (0.14, 0.75)]:
        head = head.cut(box(ar - dx, -3.2, az - dz, ar + dx, -2.83, az + dz))
    screw = head.fuse(bore(0.70, -2.15, 2.85))
    race = axle(2, 1).cut(axle(0.75, 1.2))
    return holder, screw, race


def shift(p, v):
    q = p.copy()
    q.translate(v)
    return q


def verify_capture(tray, cover, out, travel):
    """Fixed material points enclose the ball center. Every hull face must
    fit in a disk smaller than the ball, so no center path can cross it."""
    from itertools import combinations

    points = [V(0, 0, 1.0)]
    assert tray.isInside(points[0], 1e-6, False)
    for r, z, angles in [
        (7.22, 18.38, [-24, 0, 30, 56]),
        (10.04, 11.05, [129, 158, 202, 231]),
        (10.08, 8.6, [45, 75, 105, 135, 165, 195, 225, 255, 285, 315]),
    ]:
        for a in angles:
            point = V(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), z)
            assert cover.isInside(point, 1e-6, False), (r, z, a)
            points.append(point)
    radii = []
    for a, b, c in combinations(points, 3):
        normal = (b - a).cross(c - a)
        if normal.Length < 1e-8:
            continue
        distances = [normal.dot(p - a) for p in points]
        if min(distances) < -1e-7 and max(distances) > 1e-7:
            continue
        assert normal.dot(origin - a) * sum(distances) > 0
        x, y, w = sorted(((a - b).Length, (a - c).Length, (b - c).Length))
        radii.append(
            w / 2 if w * w >= x * x + y * y else x * y * w / (2 * normal.Length)
        )
    print("Capture radius", max(radii), flush=True)
    assert max(radii) < R
    (out / "capture.json").write_text(
        json.dumps(
            dict(
                ball_radius_mm=R,
                max_face_disk_radius_mm=max(radii),
                radial_margin_mm=R - max(radii),
                material_points=len(points),
                supporting_triangles=len(radii),
                travel_to_cover_mm=travel,
            ),
            indent=2,
        )
        + "\n"
    )


def soften_edges(shape, sloped=False):
    # Local points on the middle of exposed edges, independent of edge numbering.
    # Round the crest and the ends separately from the load-bearing throat.
    groups = [
        (
            0.36,
            [
                (8.3887, -1.653, 19),
                (7.6081, 3.9012, 19),
                (8.787, -4.6721, 17.1308),
                (4.976, 8.6186, 17.1308),
            ],
        ),
        (0.22, [(4.6428, 8.0416, 14.9848), (8.1987, -4.3593, 14.9848)]),
        # Round the two ball guides.
        (
            0.30,
            [
                (-9.4457, -3.2524, 10.05),
                (-5.73, -8.1833, 10.05),
                (-5.73, 8.1833, 10.05),
                (-9.4457, 3.2524, 10.05),
            ],
        ),
        (
            0.22,
            [
                (-9.0693, -4.189, 11.25),
                (-6.7516, -7.3631, 11.25),
                (-6.7516, 7.3631, 11.25),
                (-9.0693, 4.189, 11.25),
            ],
        ),
        # Shoulder over the sensor, then the exposed screw tabs and left rim.
        *([] if sloped else [
            (0.60, [(18.9, 1.6, 11.75)]),
            (0.35, [(24.5, 1.15, 7.35)]),
        ]),
        (0.13, [(-12.5768, 8.8958, 7.35), (-12.5768, -8.8958, 7.35)]),
        (0.14, [(-11.85, 0, 8.85)]),
        (0.16, [(-8.7825, -5.611, 11.35), (-8.7825, 5.611, 11.35)]),
    ]
    for radius, points in groups:
        edges = []
        for point in points:
            vertex = Part.Vertex(V(*point))
            matches = [e for e in shape.Edges if e.distToShape(vertex)[0] < 0.001]
            assert len(matches) == 1, point
            edges.append(matches[0])
        shape = shape.makeFillet(radius, edges)
        assert shape.isValid(), points
    return shape


def bearing_cutters():
    pocket = rnd(ar - 1.39, -2.3, 1.65, ar + 1.39, 3.20, 9, 0.32)
    pocket = pocket.fuse(box(ar - 1.56, -3.37, 3.63, ar + 1.56, -2.1, 9))
    slot = pocket.fuse(box(ar - 2.35, -1.27, az - 2.32, ar + 2.33, 1.27, 9))
    return pocket, slot


def bearing_relief(pocket):
    relief = pocket.common(box(ar - 3, -4, 5, ar + 3, 4, 6.88))
    return relief.fuse(box(ar - 2.35, -1.27, 5, ar + 2.33, 1.27, az + 2.32))


def backing_pad(z0, z1):
    return rnd(9.2, -4.65, z0, ar + 2.33 + 1.25, 4.45, z1, 1.60)


def reinforce_split_cover(cover):
    """Continue the split tray walls above the seam, outside the ball guides."""
    pad = backing_pad(split, 8.85)
    pad = pad.makeFillet(.35, [e for e in pad.Edges if e.BoundBox.ZMin > 8.84])
    pocket, _ = bearing_cutters()
    pad = pad.cut(cyl(0, 0, 11.65, 6, 9)).cut(bearing_relief(pocket))
    for a in (60, 180, 300):
        wall = rot(pad.copy(), a)
        if a == 60:
            # Clear the sensor and the top plate behind the upper bearing.
            wall = wall.cut(box(9.1, 0, 6, 20, 20, 9))
            wall = wall.cut(box(-1, 12.30, 6, 20, 20, 9))
        if a == 180:
            for y in (-7.25, 7.25):
                wall = wall.cut(cyl(-10.25, y, 3.10, split + 1.20, 9))
        cover = cover.fuse(wall)
    return cover.removeSplitter()


def reinforce_split(tray):
    """Back the three open bearing slots from the outside, in ball coordinates."""
    _, slot = bearing_cutters()
    # A 1.25 mm outer wall beyond the race clearance. Extend down to
    # the print bed, keeping the inside of the original ring untouched.
    pad = backing_pad(0, split)
    pad = pad.cut(cyl(0, 0, 11.85, -1, 7)).cut(slot)
    for a in (60, 180, 300):
        wall = rot(pad.copy(), a)
        if a == 60:
            # Leave the sensor channel and the rear plate seat clear.
            wall = wall.cut(box(9.1, 0, -1, 20, 20, 7))
            wall = wall.cut(box(-1, 11.95, 6.1, 20, 20, 7))
        tray = tray.fuse(wall)
    return tray.removeSplitter()


def fixed_mount(tray, *, insert_recess=0.30, cover_relief=0.0, sloped=False,
                legacy_sensor=True, shoulder_height=11.75, slope_offset=0.0):
    """Apply the common mount in the frame of the ball's XY projection."""
    # Close the slide and its underside rebate, and widen the cable exit.
    tray = tray.fuse(box(-19.1, -8.3, 0, 27.3, -3.7, 1.5)).removeSplitter()
    tray = tray.cut(box(11.9, 11.3, 1.5, 18.5, 15, 6.5))
    holes = [(-10.25, -7.25), (-10.25, 7.25), (21.2, 0)]

    boss_radius = 3.2

    def outline(z, t, ear_radius):
        p = cyl(0, 0, 11.85, z, t).fuse(rnd(8.4, -8.4, z, 24.5, 10.7, t, 2.7))
        for x, y in holes[:2]:
            p = p.fuse(cyl(x, y, ear_radius, z, t))
        return p.removeSplitter()

    # Circular apron projects slightly beyond the old straight edge.
    base = outline(0, split, boss_radius)
    cover = outline(split, 8.85, 2.85)
    tower = rnd(9.3, -7.5, 8.8, 24.5, 10.7, shoulder_height, 2.5)
    tower = tower.makeFillet(
        1.1, [e for e in tower.Edges if e.BoundBox.ZMin > shoulder_height - 0.05]
    )
    cover = cover.fuse(tower).removeSplitter()
    base = base.cut(Part.makeSphere(10.04, origin))
    # Only the sector on the right has an overhang. Leave the other
    # three cardinal directions open down to the bearing retainer.
    def sector(start, end, top, radius):
        wedge = rot(
            Part.makeCylinder(11.6, top - 8.6, V(0, 0, 8.6), Z, end - start), start
        )
        wedge = wedge.makeFillet(
            radius,
            [
                e
                for e in wedge.Edges
                if e.BoundBox.ZLength > 1
                and e.BoundBox.XMax**2 + e.BoundBox.YMax**2 > 100
            ],
        )
        return (
            wedge.makeFillet(
                radius, [e for e in wedge.Edges if e.BoundBox.ZMin > top - 0.01]
            )
            if top > 15
            else wedge
        )

    rim = sector(-28, 60, rim_top, 0.85)
    # Round the inner lip on a complete tool before clipping to the sector.
    tool = cyl(0, 0, 12, 8.5, rim_top).cut(cyl(0, 0, throat, 8, 22))
    tool = tool.makeFillet(
        0.30,
        [
            e
            for e in tool.Edges
            if e.BoundBox.ZMin > rim_top - 0.01
            and abs(e.Length - 2 * math.pi * throat) < 0.001
        ],
    )
    rim = rim.common(tool).removeSplitter()
    # Taper only the outside of the keeper. The original spherical contact
    # surface, throat and rounded inside edge remain on the first tool.
    crest_radius = 8.55
    slope = 0.75
    bevel = Part.makeCone(
        crest_radius + slope * (rim_top - 8),
        crest_radius - slope,
        rim_top - 7,
        V(0, 0, 8),
        Z,
    )
    rim = rim.common(bevel).removeSplitter()
    for (x, y), start in zip(holes[:2], (199, 125)):
        guide = sector(start, start + 36, h - 0.05, 0.55)
        boss = cyl(x, y, 2.8, 8.6, h + 0.05)
        boss = boss.makeFillet(
            0.3, [e for e in boss.Edges if e.BoundBox.ZMin > h - 0.01]
        )
        cover = cover.fuse(guide).fuse(boss)
    cover = cover.fuse(rim).removeSplitter()
    cavity = cyl(0, 0, clear_radius, 5, h).fuse(Part.makeSphere(clear_radius, origin))
    cover = cover.cut(cavity).removeSplitter()
    # A shallow floor relief below the ball.
    tray = tray.cut(cyl(0, 0, 4, 1.18, 2))
    base = base.cut(cyl(0, 0, 4, 1.18, 2))
    tray = tray.fuse(base).removeSplitter()
    bearing = []
    holders = []
    fasteners = []
    holder, fastener, race = bearing_holder()
    holder.check(True)
    # Flat floor sets the bearing axis. A shallow extension on just one
    # end accepts the screw head and keys each carrier to the pocket.
    pocket, slot = bearing_cutters()
    relief = bearing_relief(pocket)
    for a in (60, 180, 300):
        tray = tray.cut(rot(slot.copy(), a))
        cover = cover.cut(rot(relief.copy(), a))
        holders.append(rot(holder.copy(), a))
        fasteners.append(rot(fastener.copy(), a))
        bearing.append(rot(race.copy(), a))
    # The lens end is toward -Y, connector toward +Y. Keep narrow grooves
    # only at the two PCB edges. Relief in between accepts both packages.
    y0, y1 = -4.65, 8.75
    channel = sensor(11.2, y0 - 0.22, -3.27, 17.25, y1 + 0.22, 3.27)
    edge = sensor(13.7, y0 - 0.22, -3.9, 15.1, y1 + 0.22, 3.9)
    window = sensor(6, -3.8, -2.7, 12, 3.8, 2.7)
    cable = box(11.0, 7.9, 2.0, 18.0, 11.4, 9.95)
    if legacy_sensor:
        # Vertical insertion: sweep the leftmost corners upward in the tray
        # and the rightmost corners downward in the lid, retaining the inclined seats.
        angle = math.radians(tilt)
        for r0, r1, half in [(11.2, 17.25, 3.27), (13.7, 15.1, 3.9)]:
            dx = r0 * math.cos(angle) - half * math.sin(angle)
            dz = h - r0 * math.sin(angle) - half * math.cos(angle)
            ux = r1 * math.cos(angle) + half * math.sin(angle)
            uz = h - r1 * math.sin(angle) + half * math.cos(angle)
            tray = tray.cut(box(dx, y0 - 0.22, dz, dx + 1.4, y1 + 0.22, split + 0.1))
            cover = cover.cut(box(ux - 1.4, y0 - 0.22, split - 0.1, ux, y1 + 0.22, uz))
        for p in [channel, edge, window, cable]:
            tray = tray.cut(p)
            cover = cover.cut(p)
    if sloped:
        # Plane across the full right shoulder, down to a rounded outer lip.
        # Clip before drilling so the screw retains a horizontal bearing face.
        slope_start = 18.9 - (shoulder_height - 11.75) * 5.6 / 3.8 + slope_offset
        keeper_limit = min(16, slope_start - 1.8)
        profile = [V(x, -12, z) for x, z in [
            (-20, -1), (24.5, -1), (24.5, 7.95), (slope_start, shoulder_height),
            (keeper_limit, shoulder_height), (keeper_limit, 22), (-20, 22), (-20, -1)]]
        limit = Part.Face(Part.makePolygon(profile)).extrude(V(0, 26, 0))
        for point, radius in [(profile[3], 1.6), (profile[2], .6)]:
            edge, = [e for e in limit.Edges if e.BoundBox.YLength > 25
                     and e.distToShape(Part.Vertex(point))[0] < 1e-6]
            limit = limit.makeFillet(radius, [edge])
        cover = cover.common(limit).removeSplitter()
    # Same FX-0235EB low-profile M2 screw at all three cover seats.
    screws = []
    seat = split + 1.20
    tip = seat - 3.50
    head_top = seat + 0.30
    # SL-M2-3.0. Keep the raised seating rim outside the melt relief.
    pilot_r, insert_r, relief_r = 1.6, 1.8, 2.5
    insert_top = split - insert_recess
    pilot_floor = insert_top - 4.0
    assert 1.8 - 1e-8 <= insert_top - tip < 3
    assert seat - split - cover_relief >= 1.0 - 1e-8
    assert pilot_floor >= 1.6
    inserts = []
    for x, y in holes:
        tray = tray.cut(cyl(x, y, pilot_r, pilot_floor, 7))
        tray = tray.cut(cyl(x, y, relief_r, insert_top, 7))
        # Nominal knurl envelope intentionally intersects the unpressed pilot.
        inserts.append(
            cyl(x, y, insert_r, insert_top - 3, insert_top).cut(
                cyl(x, y, 1, pilot_floor, split)
            )
        )
        cover = cover.cut(cyl(x, y, 1.15, 5, 22)).cut(cyl(x, y, 2.2, seat, 22))
        # Leave the right counterbore enclosed on the sloping split cover.
        # Keep the folding cover open for its original low profile.
        if x < 0:
            outer = cyl(x, y, 3.10, seat, 14).cut(cyl(0, 0, 11.65, 6, 15))
            cover = cover.cut(outer)
        elif not sloped:
            cover = cover.cut(box(18.90, -10, seat, 26, 12, 14))
        head = cyl(x, y, 2, seat, head_top)
        for ang in (0, 90):
            recess = box(-1.05, -0.20, head_top - 0.16, 1.05, 0.20, head_top + 0.1)
            head = head.cut(shift(rot(recess, ang), V(x, y, 0)))
        screws.append(head.fuse(cyl(x, y, 1, tip, seat)))
    tray = tray.removeSplitter()
    cover = soften_edges(cover.removeSplitter(), sloped)
    if cover_relief:
        # Keep the outer seating land and the full head bearing diameter.
        for x, y in holes:
            cover = cover.cut(cyl(x, y, relief_r, split - 0.1, split + cover_relief))
        cover = cover.removeSplitter()
    cover.check(True)
    ball = Part.makeSphere(R, origin)
    board = sensor(14, y0, -3.7, 14.8, y1, 3.7)
    lens = sensor(11.5, y0 + 0.35, -3.05, 14, 4.15, 3.05)
    socket = sensor(11.95, 4.5, -2.95, 14, 8.65, 2.95)
    chip = sensor(14.8, -3.8, -2.95, 16.95, 3.6, 2.95)
    sensorpack = Part.makeCompound([board, lens, socket, chip])
    races = Part.makeCompound(bearing)
    shafts = Part.makeCompound(fasteners)
    carriers = Part.makeCompound(holders)
    parts = {
        "Tray": tray,
        "Cover": cover,
        "Ball": ball,
        "Bearings": races,
        "BearingScrews": shafts,
        "Holders": carriers,
        "SensorPCB": board,
        "Lens": lens,
        "Connector": socket,
        "Chip": chip,
        "Screws": Part.makeCompound(screws),
        "Inserts": Part.makeCompound(inserts),
    }
    return parts, (holder, fastener, race, holes, boss_radius, seat, tip, pilot_r,
                   insert_r, relief_r, insert_top, pilot_floor, slot, channel, edge,
                   window, cable, sensorpack, bearing)


def configured_fixed_mount(tray):
    """Apply the same cover and sensor seat to either right tray in ball coordinates."""
    parts, hardware = fixed_mount(
        tray, insert_recess=0.50, cover_relief=0.20, sloped=True,
        legacy_sensor=False, shoulder_height=cover_shoulder_height, slope_offset=0.75,
    )
    fitted_sensor, cable_entry, tray_cut, cover_cut, optical_window = split_sensor_fit()
    parts["Tray"] = reinforce_split(parts["Tray"]).cut(tray_cut).removeSplitter()
    del parts["Chip"]
    parts.update(fitted_sensor)
    crest = split_keeper_crest()
    common_cover = parts["Cover"].fuse(crest).cut(cover_cut).removeSplitter()
    unstopped_cover = (reinforce_split_cover(parts["Cover"]).fuse(crest)
                       .cut(cover_cut).removeSplitter())
    guides = split_ball_guides()
    holder_stops = split_holder_stops()
    for part in guides + holder_stops:
        assert unstopped_cover.common(part).Volume > 0.1
    parts["Cover"] = unstopped_cover.multiFuse(guides + holder_stops).removeSplitter()
    fit = (fitted_sensor, cable_entry, tray_cut, cover_cut, optical_window,
           common_cover, unstopped_cover, guides)
    return parts, hardware, fit


def build(src, out, right_tray_stl):
    """Use the freshly constructed split base, never a previous fixed tray."""

    def local(obj):
        return shift(obj.Shape, -C)

    tray = local(src.right_BottomTray)
    # The sliding tray needs its 3.45 mm FFC slot. Restore the stepped
    # wall here, before cutting the fixed sensor's wider, aligned exit.
    tray = tray.fuse(box(24.65, 11.95, 1.5, 28.1, 13.75, 6.1))
    tray = tray.fuse(box(27.25, 11.65, 1.5, 28.1, 11.95, 6.1)).removeSplitter()
    plate = local(src.right_TopPlate)
    pcb = local(src.right_PCB_reference)
    out.mkdir(exist_ok=True)
    parts, hardware, fit = configured_fixed_mount(tray)
    (holder, fastener, race, holes, boss_radius, seat, tip, pilot_r,
     insert_r, relief_r, insert_top, pilot_floor, slot, _channel, _edge,
     _window, cable, _sensorpack, bearing) = hardware
    fitted_sensor, cable_entry, tray_cut, cover_cut, optical_window, common_cover, unstopped_cover, guides = fit
    sensorpack = Part.makeCompound(list(fitted_sensor.values()))
    parts.update(TopPlate=plate, KeyboardPCB=pcb)
    tray, cover, ball, races, shafts, carriers = (
        parts[n] for n in ("Tray", "Cover", "Ball", "Bearings", "BearingScrews", "Holders")
    )
    doc = A.newDocument("KomoroFixed19")
    coupon = tray.common(box(-14, -14, 0, 25, 11.95, 7)).removeSplitter()
    assert coupon.isValid() and len(coupon.Solids) == 1

    def export_mesh(p, path):
        m = MeshPart.meshFromShape(
            Shape=p, LinearDeflection=0.025, AngularDeflection=0.11, Relative=False
        )
        assert m.isSolid() and p.isValid() and len(p.Solids) == 1, str(path)
        m.write(str(path))

    export_mesh(shift(holder, V(-ar, 0, -1.65)), out / "BearingHolder.stl")
    for label, item in [("Holder", holder), ("Screw", fastener), ("Race", race)]:
        export_mesh(
            shift(item, V(-ar, 0, -1.65)), Path("/tmp/komoro19-single" + label + ".stl")
        )
    export_mesh(coupon, out / "FitSample.stl")
    for name, p in [("Tray", tray), ("Cover", cover)]:
        export_mesh(
            p.common(box(-16, 0.01, -1, 26, 25, 22)).removeSplitter(),
            Path("/tmp/komoro19-section" + name + ".stl"),
        )
    checks = {}
    for name, p in parts.items():
        assert p.isValid() and all(s.Volume > 0 for s in p.Solids), name
        if name in ("Tray", "Cover"):
            assert len(p.Solids) == 1, (name, len(p.Solids))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shift(p, C)
        mesh = MeshPart.meshFromShape(
            Shape=p, LinearDeflection=0.025, AngularDeflection=0.11, Relative=False
        )
        if name in ("Tray", "Cover"):
            print(name, mesh.isSolid(), mesh.CountFacets, flush=True)
            assert mesh.isSolid()
            mesh.translate(C.x, C.y, 0)
            mesh.write(str(right_tray_stl if name == "Tray" else out / "Cover.stl"))
            mesh.translate(-C.x, -C.y, 0)
        mesh.write("/tmp/komoro19-" + name + ".stl")

    def check(name, p, q):
        vol = p.common(q).Volume
        checks[name] = round(vol, 7)
        if abs(vol) > 1e-5:
            print("INTERFERENCE", name, vol, flush=True)

    for name, p in [("Tray", tray), ("Cover", cover)]:
        for label, q in [
            ("ball", ball),
            ("module", sensorpack),
            ("bearing", races),
            ("bearing_screws", shafts),
            ("holders", carriers),
            ("plate", plate),
            ("pcb", pcb),
        ]:
            check(name + "_" + label, p, q)
    added = unstopped_cover.cut(common_cover)
    checks["cover_removed"] = common_cover.cut(cover).Volume
    check("cover_inside_ball_guides", added, cyl(0, 0, 11.65, 6, 20))
    check("cover_above_base", added, box(-20, -20, 8.85, 30, 20, 20))
    relief = bearing_relief(bearing_cutters()[0])
    for a in (60, 180, 300):
        check(f"cover_bearing_relief_{a}", unstopped_cover, rot(relief.copy(), a))
        # A continuous 1.2 mm strip over the entire outer race opening.
        x = ar + 2.33
        # At the rear the last 0.05 mm steps down at the plate seat.
        strip = rot(box(x, -1.27, 0, x + 1.2, 1.27, 6.10), a)
        crest = rot(box(x, -1.27, 6.10, x + .90, 1.27, split), a)
        checks[f"missing_bearing_crest_{a}"] = crest.cut(tray).Volume
        for y0, y1 in [(-3.37, -1.27), (1.27, 3.20)]:
            cheek = rot(box(ar + 1.56, y0, 3.63, ar + 2.36, y1, 6.10), a)
            checks[f"missing_cheek_{a}_{y0}"] = cheek.cut(tray).Volume
            upper = rot(box(ar + 1.56, y0, split, ar + 2.36, y1, 6.88), a)
            checks[f"missing_cover_cheek_{a}_{y0}"] = upper.cut(cover).Volume
        upper = rot(box(x, -1.27, split, x + 1.2, 1.27, az + 2.32), a)
        checks[f"missing_cover_wall_{a}"] = upper.cut(cover).Volume
        checks[f"missing_bearing_wall_{a}"] = strip.cut(tray).Volume
        check(f"bearing_slot_{a}", tray, rot(slot.copy(), a))
    check("sensor_exit", tray, box(11.9, 11.3, 1.5, 18.5, 15, 6.5))
    check("tray_ffc_entry", tray, cable_entry)
    check("cover_ffc_entry", cover, cable_entry)
    check("cover_sensor_insertion", cover, cover_cut)
    check("tray_optical_window", tray, optical_window)
    check("cover_optical_window", cover, optical_window)
    # A freely moving board could be shifted through an edge of the seat.
    # Check both sides of each axis with the cover fully seated.
    assembled = tray.fuse(cover)
    for axis in (V(1, 0, 0), V(0, 1, 0), Z):
        for direction in (-1, 1):
            limit = 0.45
            if axis == Z and direction == 1:
                limit += split_sensor_roof_lift
            displaced = shift(fitted_sensor["SensorPCB"], axis * (direction * limit))
            assert assembled.common(displaced).Volume > 1e-5, (axis, direction)
    checks["missing_legacy_wall"] = box(24.65, 11.95, 1.5, 28.1, 13.75, 6.1).cut(tray).Volume
    check("joint", tray, cover)
    check("cover_screws", cover, parts["Screws"])
    check("screw_ball", ball, parts["Screws"])
    check("screw_module", sensorpack, parts["Screws"])
    check("insert_screws", parts["Inserts"], parts["Screws"])
    # Bounding scenarios, not a material simulation. Include the full
    # bearing pockets, optical channel and cable passage in the keep-outs.
    radial, upward = 0.40, 0.25
    gaps = {}
    keepouts = dict(
        ball=ball,
        holders=carriers,
        bearing_screws=shafts,
        bearings=races,
        module=sensorpack,
        plate=plate,
        pcb=pcb,
        cable=cable,
        sensor_groove=tray_cut.common(box(-20, -20, 0, 30, 20, split)),
        bearing_pockets=Part.makeCompound(
            [rot(slot.copy(), a) for a in (60, 180, 300)]
        ),
    )
    assert abs(insert_top - tip - 1.8) < 1e-6
    assert abs(pilot_floor - 1.65) < 1e-6
    for i, (x, y) in enumerate(holes):
        # Verify the full annular seat, pilot depth and approach from above.
        annulus = cyl(x, y, 2, split + .20, seat).cut(cyl(x, y, 1.15, split, seat))
        check(f"underside_relief_{i}", cover, cyl(x, y, relief_r, split, split + .20))
        checks[f"pilot_floor_{i}"] = cyl(x, y, pilot_r, 0, pilot_floor).cut(tray).Volume
        rim = cyl(x, y, boss_radius, insert_top, split).cut(cyl(x, y, relief_r, insert_top, split))
        checks[f"missing_rim_{i}"] = rim.cut(tray).Volume
        checks[f"missing_seat_{i}"] = round(annulus.cut(cover).Volume, 7)
        pilot = cyl(x, y, pilot_r, pilot_floor, split)
        check(f"pilot_clear_{i}", tray, pilot)
        wall = cyl(x, y, boss_radius, pilot_floor, insert_top).cut(pilot)
        checks[f"missing_wall_{i}"] = round(wall.cut(tray).Volume, 7)
        melt = cyl(x, y, relief_r, insert_top, insert_top + upward)
        check(f"relief_clear_{i}", tray, melt)
        expanded = cyl(x, y, boss_radius + radial, pilot_floor, split)
        check(f"expanded_cover_{i}", expanded, cover)
        gaps[i] = dict(cover=round(melt.distToShape(cover)[0], 5))
        probe = cyl(x, y, 1.9, insert_top, insert_top + upward)
        gaps[i]["axial"] = round(probe.distToShape(cover)[0], 5)
        assert gaps[i]["axial"] == .45
        for label, solid in keepouts.items():
            check(f"expanded_{label}_{i}", expanded, solid)
            gaps[i][label] = round(expanded.distToShape(solid)[0], 5)
        assert min(gaps[i].values()) > 0, gaps[i]
        entry = cyl(x, y, 2.1, seat, 24)
        for label, solid in [("cover", cover), ("ball", ball), ("sensor", sensorpack)]:
            check(f"head_access_{label}_{i}", solid, entry)
    (out / "insert-clearance.json").write_text(
        json.dumps(
            dict(
                centers_xy_mm=holes,
                envelope_radius_mm=boss_radius + radial,
                radial_growth_mm=radial,
                upward_growth_mm=upward,
                clearance_mm=gaps,
            ),
            indent=2,
        )
        + "\n"
    )
    check("module_ball", ball, sensorpack)
    check("module_bearings", sensorpack, races)
    check("module_bearing_screws", sensorpack, shafts)
    check("module_holders", sensorpack, carriers)
    check("screws_vs_races", shafts, races)
    check("holders_vs_races", carriers, races)
    check("ball_vs_holders", ball, carriers)
    check("holder_ball_margin", Part.makeSphere(R + 0.20, origin), carriers)
    check("bearing_screw_ball_margin", Part.makeSphere(R + 0.2, origin), shafts)
    check("ball_vs_bearing_screws", ball, shafts)
    check("cover_screws_vs_holders", parts["Screws"], carriers)
    check("cover_screws_vs_bearing_screws", parts["Screws"], shafts)
    # Ignore only the threaded portion of the M1.4 pilot intersection.
    check("screw_entry", fastener.common(box(ar - 2, -4, 3, ar + 2, 1.09, 7)), holder)
    check("screw_pilot", Part.makeCylinder(0.574, 2.2, V(ar, 1, az), Y), holder)
    check("tool_access", Part.makeCylinder(1.5, 20, V(ar, -23.15, az), Y), holder)
    check("bearing_into_holder", box(ar - 2, -1, az - 2, ar + 2, 1, 12), holder)
    check("outer_race_rotation", axle(2.10, 1.14).cut(axle(1.0, 1.2)), holder)
    check("tray_ball_margin", tray, Part.makeSphere(R + 0.4, origin))
    check("cover_ball_margin", unstopped_cover, Part.makeSphere(R + 0.4, origin))
    check("cover_guide_ball_margin", cover, Part.makeSphere(R + 0.075, origin))
    check("cover_guide_optical_window", Part.makeCompound(guides), optical_window)
    for i, carrier in enumerate(carriers.Solids):
        check(f"holder_lift_{i}", cover, shift(carrier, V(0, 0, 0.08)))
        assert cover.common(shift(carrier, V(0, 0, 0.12))).Volume > 1e-5, i
    for a in (60, 180, 300):
        check(
            "bearing_drop_" + str(a),
            tray,
            rot(box(ar - 2, -1, az - 2, ar + 2, 1, 12), a),
        )
        check(
            "holder_drop_" + str(a),
            tray,
            rot(box(ar - 1.25, -2.15, 1.65, ar + 1.25, 3.05, 15), a),
        )
        check(
            "head_drop_" + str(a),
            tray,
            rot(box(ar - 1.40, -3.15, 3.85, ar + 1.4, -2.15, 15), a),
        )
        check(
            "module_vs_holder_path_" + str(a),
            sensorpack,
            rot(box(ar - 1.4, -3.15, 1.65, ar + 1.4, 3.05, 16), a),
        )
    check("lid_over_ball", cover, cyl(0, 0, R + 0.10, 5, h))
    directions = dict(right=V(1, 0, 0), left=V(-1, 0, 0), upward=Z, up_right=V(1, 0, 1).normalize())
    travel = {name: round(travel_to_cover(cover, direction), 5)
              for name, direction in directions.items()}
    assert 0.08 < travel["right"] < 0.11
    assert 0.12 < travel["left"] < 0.16
    assert 0.16 < travel["upward"] < 0.22
    assert 0.08 < travel["up_right"] < 0.12
    check("inverted_free_travel", cover, shift(ball, V(0, 0, 0.16)))
    assert cover.common(shift(ball, V(0, 0, 0.23))).Volume > 0
    shims = split_right_shims(0.04)
    shimmed = cover.multiFuse(shims).removeSplitter()
    assert len(shimmed.Solids) == 1
    check("shimmed_ball_margin", shimmed, Part.makeSphere(R + 0.035, origin))
    check("shimmed_optical_window", shimmed, optical_window)
    travel["right_with_0_04_mm_shims"] = round(travel_to_cover(shimmed, directions["right"]), 5)
    assert 0.04 < travel["right_with_0_04_mm_shims"] < 0.06
    verify_capture(tray, cover, out, travel)
    for i in range(1, 21):
        check("module_drop_" + str(i), tray, shift(sensorpack, V(0, 0, i * 0.25)))
        check("lid_drop_" + str(i), cover, shift(sensorpack, V(0, 0, -i * 0.5)))
    for i, b in enumerate(bearing):
        assert ball.distToShape(b)[0] < 1e-5
        check("contact_" + str(i), ball, b)
    doc.recompute()
    doc.saveAs(str(out / "Komoro-Fixed19.FCStd"))
    (out / "checks.json").write_text(json.dumps(checks, indent=2) + "\n")
    assert max(map(abs, checks.values())) < 1e-5
    print("PASS", flush=True)
    return doc.Tray.Shape.copy()


if __name__ == "__main__":
    # Keep the standalone command in sync with the standard split export.
    runpy.run_path("3d-models/FreeCAD/generate-keyboard-case.py")["main"]()
