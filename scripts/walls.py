"""Plan-view wall and jamb footprints in floor-plan coordinates."""
import math


def footprint(a, b, thickness):
    if not thickness:
        return [a, b]
    scale = thickness / (2 * math.dist(a, b))
    nx, ny = (a[1] - b[1]) * scale, (b[0] - a[0]) * scale
    return [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny),
            (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)]


def wall_shapes(floor):
    metric = floor["coordinate_system"]["unit"] == "m"
    for wall in floor["walls"]:
        yield footprint(wall["start"], wall["end"], wall.get("thickness_m") if metric else None)
    for door in floor["doors"]:
        if metric and door["clear_width_m"] is not None:
            for a, b in ((door["opening_start"], door["clear_start"]),
                         (door["clear_end"], door["opening_end"])):
                if math.dist(a, b) > 1e-8:
                    yield footprint(a, b, door.get("wall_thickness_m"))
