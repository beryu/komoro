"""Printable seats, wire reliefs and lid clamps for the C power bay."""
import FreeCAD as App
import Part
V = App.Vector


def box(x, y, z, width, length, height):
    return Part.makeBox(width, length, height, V(x, y, z))


def holder_tape():
    """A pair of insets keeps the installed holder at the original height."""
    return Part.makeCompound([
        box(10.2, 21.5, 4.35, 2.9, 12, .15),
        box(10.2, 49.7, 4.35, 2.9, 12, .15),
    ])


def raised_pad(x, y, bottom, width, length, lid_z=14.8):
    """Rigid finger cast into the lid, with clearance for a soft pad."""
    return box(x, y, bottom, width, length, lid_z - bottom + .2)


def join(shape, pieces):
    return shape.fuse(list(pieces)).removeSplitter()


def recess(shape, pieces):
    for cut in pieces:
        shape = shape.cut(cut)
    return shape.removeSplitter()


def apply(parts):
    """Return the four revised C power-bay shapes in assembly coordinates."""
    # The two entry pockets are open from above; retain the FFSD roof underneath.
    # The pockets meet the original 3.45 mm channel floor.
    front_relief = box(-.23, 30.33, 3.40, 4.45, 5.38, 3.58)
    rear_relief = box(-.23, 58.32, 3.40, 4.45, 5.56, 3.58)
    front_terminal_slot = box(-1.25, 12.92, 7.68, 12.1, 1.42, 1.51)
    # Dogleg at the hinge avoids the stationary left-tray lip.
    front_terminal_turn = box(-1.38, 13.13, 7.68, 4.36, 2.09, 1.51)
    rear_terminal_slot = box(-1.28, 67.52, 7.23, 2.57, 1.38, 1.31)
    tray = recess(parts['right_tray'], (front_relief, rear_relief, front_terminal_slot, front_terminal_turn, rear_terminal_slot))

    battery = recess(parts['battery_cap'], (
        box(.22, 58.34, 3.0, 3.79, 5.54, 3.29),
        box(1.0, 12.88, 3.0, 9.86, 2.63, 6.17),
        box(9.12, 66.17, 3.0, 1.76, 2.34, 6.22),
    ))

    # Limit holder uplift to 0.20 mm with four ribs on the battery lid; the
    # ribs bear on the holder side walls and clear the cylindrical cell.
    holder_limiters = tuple(box(x, y, 12.7, .80, 5.0, 1.94)
                            for x in (3.60, 15.60) for y in (21.0, 53.0))
    battery = join(battery, holder_limiters)

    # Low floor supports. U1 and J1 can be lifted once the
    # front lid is removed. SW1 has a shelf and shoulders along its slide axis.
    u1_stops = (
        box(-12.86, 30.25, 4.10, .50, 2.35, 2.65),
        box(-2.04, 28.16, 4.10, .56, 1.58, 2.22),
        box(-11.4, 27.35, 3.49, 2.0, .54, 3.17),
        box(-11.4, 35.72, 3.49, 2.0, .57, 3.17),
        box(-12.2, 28.05, 4.18, 10.0, 7.5, .52),
    )
    j1_stops = (
        box(-11.42, 21.35, 3.49, 3.88, .55, 2.91),
        box(-11.42, 26.50, 3.49, 3.88, .58, 2.91),
        box(-11.6, 22.075, 3.49, 4.8, 4.25, 1.21),
        box(-12.32, 24.99, 3.49, .55, 1.15, 2.35),
    )
    switch_supports = (
        box(-14.63, 59.3, 7.32, 4.49, 9.18, 1.68),
        box(-14.62, 58.42, 8.24, 3.73, .91, 3.56),
        box(-14.62, 68.47, 8.24, 3.73, .88, 3.56),
    )
    # The board, holder and PTC also have their existing lateral pockets.
    # A two-sided saddle cradles the cylindrical diode without pinching its band.
    diode_seat = box(-13.47, 53.41, 3.5, 2.86, 1.68, 2.09).cut(
        Part.makeCylinder(1.30, 1.9, V(-12.05, 53.31, 5.8), V(0, 1, 0)))
    ptc_seat = box(-8.9, 54.5, 3.49, 6.6, 4.25, 1.01)
    ptc_stops = (box(-10.13, 55.72, 3.49, .42, 2.10, 2.2),
                 box(-1.48, 55.72, 3.49, .58, 2.10, 2.2))
    tray = join(tray, (*u1_stops, *j1_stops, *switch_supports, diode_seat, ptc_seat, *ptc_stops))
    # Positive travel stops on the non-terminal edge of SW1 are on the lid.
    # All vertical pressures pass through insulating pads on bodies, PCB margins,
    # or the plastic connector housing instead of leads, terminals or components.
    front_feet = {
        'U1': raised_pad(-12.15, 30.40, 6.68, .91, 2.55),
        'J1': raised_pad(-10.88, 22.35, 8.18, 2.3, 1.93),
    }
    rear_feet = {
        'F1': raised_pad(-6.9, 54.6, 7.98, 2.25, 2.25),
        'D1': raised_pad(-12.82, 52.84, 7.42, 1.54, 1.12),
        'SW1': raised_pad(-13.65, 60.0, 12.88, 2.82, 7.75),
    }
    switch_side_stops = (
        raised_pad(-9.93, 59.64, 11.64, 1.13, 1.55),
        raised_pad(-9.93, 66.93, 12.05, 1.13, 1.10),
    )
    front = join(parts['power_lid'], front_feet.values())
    rear = join(parts['power_rear_lid'], (*rear_feet.values(), *switch_side_stops))
    tray = recess(tray, holder_tape().Solids)
    return {'right_tray': tray, 'battery_cap': battery, 'power_lid': front, 'power_rear_lid': rear}
