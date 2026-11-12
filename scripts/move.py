"""Build a furniture preview or a collision-checked moving animation."""
import argparse
import heapq
import json
import math
from pathlib import Path

import render

UNIT_TO_METRES = {"mm": .001, "cm": .01, "m": 1}
AXES = {"width": "宽", "depth": "深", "length": "长", "height": "高"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def point(value, size=2):
    if not isinstance(value, (list, tuple)) or len(value) != size or any(
        type(number) not in (int, float) or not math.isfinite(number) for number in value
    ):
        raise ValueError(f"Expected {size} finite coordinates, got {value!r}")
    return tuple(map(float, value))


def load_floor(path):
    floor = read(path)
    if floor["coordinate_system"]["unit"] not in ("m", "px", "unknown"):
        raise ValueError("Floor plan unit must be m, px or unknown.")
    if not floor["walls"]:
        raise ValueError("Floor plan has no walls.")
    for group in ("walls", "doors", "areas", "obstacles"):
        seen = set()
        for item in floor.get(group, []):
            if not item["id"] or item["id"] in seen:
                raise ValueError(f"Missing or duplicate {group} ID: {item['id']}")
            seen.add(item["id"])
    for wall in floor["walls"]:
        if point(wall["start"]) == point(wall["end"]):
            raise ValueError(f"Zero-length wall: {wall['id']}")
        if wall.get("thickness_m", 0) != 0:
            raise ValueError("Use zero-thickness boundary lines. Trace the exposed faces if wall thickness matters.")
    metric = floor["coordinate_system"]["unit"] == "m"
    for door in floor["doors"]:
        a, b = point(door["opening_start"]), point(door["opening_end"])
        width = door["clear_width_m"]
        if a == b or (width is not None and not positive(width)):
            raise ValueError(f"Invalid opening or clear width: {door['id']}")
        if len(door["connects"]) != 2 or len(set(door["connects"])) != 2:
            raise ValueError(f"Door must connect two distinct areas: {door['id']}")
        if metric and width is not None:
            door["clear_start"], door["clear_end"] = clear_opening(door)
    for area in floor.get("areas", []):
        point(area["point"])
    for obstacle in floor.get("obstacles", []):
        if len({point(vertex) for vertex in obstacle["polygon"]}) < 3:
            raise ValueError(f"Obstacle needs at least three vertices: {obstacle['id']}")
    return floor


def clear_opening(door):
    start, end = door["opening_start"], door["opening_end"]
    length = math.dist(start, end)
    width = door["clear_width_m"]
    if width > length + .00001:
        raise ValueError(f"Clear width exceeds opening span: {door['id']}")
    direction = tuple((b - a) / length for a, b in zip(start, end))

    def along(distance):
        return [a + distance * delta for a, delta in zip(start, direction)]

    if "clear_start" in door or "clear_end" in door:
        offsets = []
        for value in (door.get("clear_start"), door.get("clear_end")):
            location = point(value)
            offset = sum((v - a) * delta for v, a, delta in zip(location, start, direction))
            if offset < -.00001 or offset > length + .00001 or math.dist(along(offset), location) > .00001:
                raise ValueError(f"Clear opening endpoint is off the door segment: {door['id']}")
            offsets.append(offset)
        offsets.sort()
        if not math.isclose(offsets[1] - offsets[0], width, abs_tol=.00001):
            raise ValueError(f"Clear opening endpoints disagree with clear width: {door['id']}")
        return tuple(along(offset) for offset in offsets)
    padding = max(0, (length - width) / 2)
    return along(padding), along(length - padding)


def check_dimensions(dimensions):
    if dimensions is None:
        return
    keys = set(dimensions)
    if not keys <= set(AXES) or len(keys) > 3 or {"length", "depth"} <= keys:
        raise ValueError(f"Invalid dimension axes: {dimensions!r}")
    if any(value is not None and not positive(value) for value in dimensions.values()):
        raise ValueError(f"Dimensions must be positive numbers or null: {dimensions!r}")


def load_items(paths):
    items = []
    for path in paths:
        document = read(path)
        unit = document["dimension_unit"]
        if unit not in UNIT_TO_METRES:
            raise ValueError(f"Unsupported dimension unit: {unit}")
        if not document["items"]:
            raise ValueError(f"No furniture items in {path}")
        seen = set()
        for item in document["items"]:
            sku = item["sku"]
            if not isinstance(sku, str) or not sku or sku in seen or not item["name"]:
                raise ValueError(f"Missing or duplicate SKU or name in {path}: {sku!r}")
            seen.add(sku)
            for key in ("product_dimensions", "package_dimensions"):
                check_dimensions(item.get(key))
            packages = item.get("packages", [])
            if packages and item.get("package_dimensions"):
                raise ValueError(f"{sku}: choose package_dimensions or packages, according to the source.")
            package_ids = set()
            for pack in packages:
                if not pack["id"] or pack["id"] in package_ids:
                    raise ValueError(f"{sku}: duplicate or missing package ID.")
                package_ids.add(pack["id"])
                check_dimensions(pack.get("dimensions"))
            items.append({
                **item,
                "unit": unit,
                "data_file": Path(path).name,
                "source": item.get("source", document.get("source", {})),
            })
    return items


def widest_path(floor, start, goal, include_unknown=False):
    adjacent = {}
    for door in floor["doors"]:
        if door.get("state_for_planning", "fully_open") != "fully_open":
            continue
        width = door["clear_width_m"]
        if width is None and not include_unknown:
            continue
        a, b = door["connects"]
        for first, second in [(a, b), (b, a)]:
            adjacent.setdefault(first, []).append((second, width or math.inf, door["id"]))
    best = {start: math.inf}
    queue = [(-math.inf, start, ())]
    while queue:
        negative, area, chain = heapq.heappop(queue)
        width = -negative
        if area == goal:
            return width, chain
        if width < best[area]:
            continue
        for neighbor, door_width, door_id in adjacent.get(area, []):
            candidate = min(width, door_width)
            if candidate > best.get(neighbor, 0):
                best[neighbor] = candidate
                heapq.heappush(queue, (-candidate, neighbor, (*chain, door_id)))
    return None


def dimensional_forms(item, allowed):
    if allowed in ("both", "product"):
        yield "product", [("product", item.get("product_dimensions"))]
    if allowed in ("both", "package"):
        packages = [(pack["id"], pack.get("dimensions")) for pack in item.get("packages", [])]
        yield "package", packages or [("package", item.get("package_dimensions"))]


def poses(dimensions, unit, upright, max_height):
    if dimensions is None or len(dimensions) != 3 or any(value is None for value in dimensions.values()):
        return
    factor = UNIT_TO_METRES[unit]
    for axis, value in dimensions.items():
        if upright and axis != "height":
            continue
        height = value * factor
        if max_height is not None and height > max_height:
            continue
        short, long = sorted(value * factor for key, value in dimensions.items() if key != axis)
        yield {"axis": axis, "length": long, "width": short, "vertical_height": height}


def advise(item, args, path, unavailable):
    if unavailable:
        return {"status": unavailable}
    width, chain = path
    choices = []
    incomplete = False
    for form, pieces in dimensional_forms(item, args.allow):
        selected = []
        for piece, dimensions in pieces:
            incomplete |= dimensions is None or len(dimensions) != 3 or None in dimensions.values()
            valid = [pose for pose in poses(dimensions, item["unit"], args.upright, args.max_height)
                     if width - pose["width"] > 2 * args.clearance + 1e-8]
            if valid:
                selected.append({"piece": piece, **min(valid, key=lambda pose: (pose["width"], pose["axis"] != "height"))})
        if len(selected) == len(pieces):
            choices.append({"form": form, "pieces": selected,
                            "spare": min(width - pose["width"] for pose in selected)})
    if not choices:
        return {"status": "尺寸待补齐，已知姿态未通过初筛" if incomplete else "当前约束下门宽或净高不足"}
    best = max(choices, key=lambda option: option["spare"])
    return {"status": "门宽初筛通过", "doors": chain, "bottleneck": width, **best}


def preview(args, floor):
    items = load_items(args.furniture)
    path = widest_path(floor, args.start_area, args.destination_area)
    unavailable = None
    if floor["coordinate_system"]["unit"] != "m":
        unavailable = "户型比例待校准"
    elif path is None:
        unknown_path = widest_path(floor, args.start_area, args.destination_area, include_unknown=True)
        unavailable = "路线门洞净宽待补齐" if unknown_path else "门洞数据中没有连通路线"
    advice = [advise(item, args, path, unavailable) for item in items]
    return render.preview(floor, items, advice, args)


def selected_doors(floor, args):
    best = widest_path(floor, args.start_area, args.destination_area)
    chain = args.doors if args.doors is not None else (best[1] if best else None)
    if chain is None:
        raise ValueError("No connected route with known door widths.")
    indexed = {door["id"]: door for door in floor["doors"]}
    selected = []
    area = args.start_area
    seen_areas = {area}
    for key in chain:
        door = indexed[key]
        if area not in door["connects"] or door.get("state_for_planning", "fully_open") != "fully_open":
            raise ValueError(f"Door is closed or not connected to {area}: {key}")
        if door["clear_width_m"] is None:
            raise ValueError(f"Door clear width is unknown: {key}")
        area = next(neighbor for neighbor in door["connects"] if neighbor != area)
        if area in seen_areas:
            raise ValueError("Choose a door chain without repeated areas.")
        seen_areas.add(area)
        selected.append(door)
    if area != args.destination_area or len(chain) != len(set(chain)):
        raise ValueError("Door chain must reach the destination without repeating doors.")
    return selected


def animate(args, floor):
    import geometry

    coordinate = floor["coordinate_system"]
    if (coordinate["unit"], coordinate["x_axis"], coordinate["y_axis"]) != ("m", "right", "down"):
        raise ValueError("Animation needs metre coordinates, x right and y down.")
    item, = [item for item in load_items(args.furniture) if item["sku"] == args.sku]
    _, pieces = next(dimensional_forms(item, args.form))
    piece_id = args.package_id or (pieces[0][0] if len(pieces) == 1 else None)
    if piece_id not in dict(pieces):
        raise ValueError("Select the specific box using --package-id.")
    dimensions = dict(pieces)[piece_id]
    cargo = next((pose for pose in poses(dimensions, item["unit"], args.upright, args.max_height)
                  if pose["axis"] == args.vertical_axis), None)
    if cargo is None:
        raise ValueError("The requested orientation lacks dimensions or conflicts with the constraints.")
    doors = selected_doors(floor, args)
    if any(door["clear_width_m"] - cargo["width"] <= 2 * args.clearance + 1e-8 for door in doors):
        raise ValueError("The selected orientation has insufficient doorway width or clearance.")

    model = geometry.Model(floor, doors, cargo, args.start_area)
    if args.waypoints:
        waypoints = [point(pose, 3) for pose in read(args.waypoints)]
    elif args.start is not None and args.goal is not None:
        waypoints = model.search(point(args.start, 3), point(args.goal, 3), args.step, args.clearance)
    else:
        raise ValueError("Supply --waypoints or both --start and --goal.")
    clearance = model.verify(waypoints, args.start_area, args.destination_area, args.clearance)
    return render.animation(floor, item, cargo, args, doors, waypoints, clearance)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "animate"):
        command = commands.add_parser(name)
        command.add_argument("--floorplan", required=True)
        command.add_argument("--furniture", required=True, nargs="+" if name == "preview" else 1)
        command.add_argument("--start-area", default="outside")
        command.add_argument("--destination-area", required=True)
        command.add_argument("--clearance", type=float, default=0, help="Minimum wall clearance in m")
        command.add_argument("--max-height", type=float, help="Usable height in m")
        command.add_argument("--upright", action="store_true", help="Keep the source height axis vertical")
        command.add_argument("--output", required=True)
        if name == "preview":
            command.add_argument("--allow", choices=("both", "product", "package"), default="both")
        else:
            command.add_argument("--sku", required=True)
            command.add_argument("--form", choices=("product", "package"), required=True)
            command.add_argument("--package-id")
            command.add_argument("--vertical-axis", choices=AXES, required=True)
            command.add_argument("--doors", nargs="*", help="Ordered door IDs")
            command.add_argument("--start", nargs=3, type=float, metavar=("X", "Y", "DEG"))
            command.add_argument("--goal", nargs=3, type=float, metavar=("X", "Y", "DEG"))
            command.add_argument("--step", type=float, default=.045, help="Translation grid spacing in m")
            command.add_argument("--waypoints", help="JSON array of [x, y, degrees] poses")
    args = parser.parse_args()
    try:
        if not math.isfinite(args.clearance) or args.clearance < 0:
            raise ValueError("--clearance must be finite and nonnegative.")
        if args.max_height is not None and not positive(args.max_height):
            raise ValueError("--max-height must be positive.")
        floor = load_floor(args.floorplan)
        known = {area["id"] for area in floor.get("areas", [])}
        known.update(area for door in floor["doors"] for area in door["connects"])
        missing = {args.start_area, args.destination_area} - known
        if missing:
            raise ValueError(f"Unknown route areas: {sorted(missing)}")
        result = preview(args, floor) if args.command == "preview" else animate(args, floor)
        output = Path(args.output)
        output.write_text(result, encoding="utf-8")
        print(f"Wrote {output}")
    except (KeyError, ValueError, TypeError, ImportError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
