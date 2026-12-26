"""Independent folding-cover dimensions for comparing saved and baseline CAD."""
import FreeCAD as App
import Part

centres = [(71.30, 3.75), (71.30, 18.25), (102.75, 11.0)]

def cylinder(x, y, radius, z0, z1):
    return Part.makeCylinder(radius, z1-z0, App.Vector(x, y, z0))

def expected_part(name, shape):
    if name == 'Inserts':
        return shape.translated(App.Vector(0, 0, -0.20))
    for x, y in centres:
        if name == 'Tray':
            shape = shape.cut(cylinder(x, y, 1.6, 1.65, 6.15))
            shape = shape.cut(cylinder(x, y, 2.5, 5.65, 6.15))
        if name == 'Cover':
            shape = shape.cut(cylinder(x, y, 2.5, 6.15, 6.35))
    return shape

def check_mounts(shapes, old_cover):
    tray, cover = shapes['Tray'], shapes['Cover']
    results = []
    for x, y in centres:
        def disc(r, low, high):
            return cylinder(x, y, r, low, high)
        def ring(inner, outer, low, high):
            return disc(outer, low, high).cut(disc(inner, low, high))
        # Full radial section, pilot floor, outer rim, cover contact and head seat.
        for body, material in [
            (tray, disc(3.2, 0, 1.65)),
            (tray, ring(1.6, 3.2, 1.65, 5.65)),
            (tray, ring(2.5, 3.2, 5.65, 6.15)),
            # The two left lands already terminate at the ball cavity.
            (cover, ring(2.5, 2.85, 6.15, 6.35).cut(
                cylinder(81.55, 11, 9.99, 6.1, 6.4))),
            (cover, ring(1.15, 2, 6.35, 7.35)),
        ]:
            assert material.cut(body).Volume < 1e-5, (x, y, material.BoundBox)
        # Compare the entire previously supported face, excluding the
        # existing tray recess. The insert and head bear on separate planes.
        land = ring(2.5, 3.2, 6.15, 6.16)
        prior = land.common(old_cover)
        if x < 81.55:
            # The split-only backing now reaches into the two left lands.
            # Reconstruct the folding footprint from its ring and screw ear.
            footprint = cylinder(81.55, 11, 11.85, 6, 7).fuse(disc(2.85, 6, 7))
            prior = prior.common(footprint)
        assert prior.cut(cover).Volume < 1e-6
        assert prior.translated(App.Vector(0, 0, -.01)).cut(tray).Volume < 1e-6
        assert prior.Volume / .01 > 5.4
        assert disc(2.5, 5.65, 6.35).common(tray).Volume < 1e-5
        assert disc(2.5, 5.65, 6.35).common(cover).Volume < 1e-5
        assert disc(1.6, 1.65, 5.65).common(tray).Volume < 1e-5
        screw, = [s for s in shapes['Screws'].Solids if s.BoundBox.XMin < x < s.BoundBox.XMax and s.BoundBox.YMin < y < s.BoundBox.YMax]
        insert, = [s for s in shapes['Inserts'].Solids if s.BoundBox.XMin < x < s.BoundBox.XMax and s.BoundBox.YMin < y < s.BoundBox.YMax]
        tip, top = screw.BoundBox.ZMin, insert.BoundBox.ZMax
        engagement = top - tip
        assert abs(engagement - 1.80) < 1e-5 and tip > insert.BoundBox.ZMin
        assert abs(7.35 - tip - 3.50) < 1e-5
        # Measure axial space within the pocket, away from its vertical edge.
        assert disc(2.5, top, top+.25).common(cover).Volume < 1e-5
        gap = disc(1.9, top, top+.25).distToShape(cover)[0]
        assert abs(gap - .45) < 1e-5
        results.append(dict(xy_mm=[x,y], nominal_engagement_mm=round(engagement,3),
                            supported_area_mm2=round(prior.Volume/.01,3), pilot_floor_mm=1.65, radial_wall_mm=1.40, cover_seat_mm=1.00,
                            axial_gap_after_0_25_mm_growth=round(gap,3)))
    return results
