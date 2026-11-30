"""Render self-contained HTML from extracted data and verified poses."""
import html
import json
import math
from pathlib import Path
from walls import wall_shapes

ASSETS = Path(__file__).resolve().parents[1] / "assets"
AXES = {"width": "宽", "depth": "深", "length": "长", "height": "高"}
UNITS = {"mm": .001, "cm": .01, "m": 1}
FALLBACK_NAMES = {"outside": "入户门外", "living_room": "客餐厅", "master_bedroom": "主卧"}


def esc(value):
    return html.escape(str(value), quote=True)


def names(floor):
    return {**FALLBACK_NAMES, **{area["id"]: area["name"] for area in floor.get("areas", [])}}


def extent(floor, extra_points=()):
    points = [point for shape in wall_shapes(floor) for point in shape]
    points += [door[key] for door in floor["doors"] for key in ("opening_start", "opening_end")]
    points += [point for obstacle in floor.get("obstacles", []) for point in obstacle["polygon"]]
    points.extend(extra_points)
    left, top = [min(axis) for axis in zip(*points)]
    right, bottom = [max(axis) for axis in zip(*points)]
    pad = .06 * max(right - left, bottom - top)
    return left - pad, top - pad, right - left + 2 * pad, bottom - top + 2 * pad


def line(first, last, style):
    a, b = first
    c, d = last
    return f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" class="{style}"/>'


def polygon(points, style):
    return f'<polygon points="{" ".join(f"{x:.6g},{y:.6g}" for x, y in points)}" class="{style}"/>'


def wall_markup(floor):
    return "".join(line(*shape, "wall") if len(shape) == 2 else polygon(shape, "solid-wall")
                   for shape in wall_shapes(floor))


def floor_markup(floor):
    x, y, w, h = extent(floor)
    geometry = [polygon(item["polygon"], "obstacle") for item in floor.get("obstacles", [])]
    geometry.append(wall_markup(floor))
    rows = []
    areas = names(floor)
    kinds = {"hinged": ("hinged", "平开门"), "sliding": ("sliding", "推拉门"),
             "open_passage": ("passage", "通口")}
    for door in floor["doors"]:
        style, kind = kinds.get(door.get("type"), ("hinged", "门洞"))
        geometry.append(line(door.get("clear_start", door["opening_start"]),
                             door.get("clear_end", door["opening_end"]), f"opening {style}"))
        sides = " ↔ ".join(areas.get(area, area) for area in door["connects"])
        width = door["clear_width_m"]
        width_label = f"{width:g} m" if width is not None else "待核实"
        rows.append(f'<li><span class="key">{esc(door["id"])}</span><span>{esc(sides)}'
                    f'<small>{kind}</small></span><strong>{width_label}</strong></li>')
    for area in floor.get("areas", []):
        px, py = area["point"]
        geometry.append(f'<text x="{px}" y="{py}" class="room">{esc(area["name"])}</text>')
    label_size = max(w, h) * .023
    diagram = (f'<svg viewBox="{x:g} {y:g} {w:g} {h:g}" role="img" aria-label="墙体与门洞"'
               f' style="font-size:{label_size:g}px">{"".join(geometry)}</svg>')
    return diagram, "".join(rows)


def dimension_block(title, dimensions, unit, size, style):
    dimensions = dimensions or {}
    rows = "".join(f"<div><dt>{AXES[axis]}</dt><dd>{value:g} {unit}</dd></div>"
                   if value is not None else f"<div><dt>{AXES[axis]}</dt><dd>待核实</dd></div>"
                   for axis, value in dimensions.items())
    drawing = ""
    if len(dimensions) == 3 and all(value is not None for value in dimensions.values()):
        length, depth, height = (dimensions.get("length", dimensions["width"]),
                                 dimensions.get("depth", dimensions["width"]),
                                 dimensions["height"])
        scale = 49 / size
        l, d, h = length * scale, depth * scale, height * scale
        c = math.sqrt(3) / 2
        center_x = 65 - c * (l - d) / 2
        center_y = 53 - (l + d) / 4 + h / 2

        def project(x, y, z):
            return center_x + c * (x - y), center_y + .5 * (x + y) - z

        bottom = [project(x, y, 0) for x, y in [(0, 0), (l, 0), (l, d), (0, d)]]
        top = [project(x, y, h) for x, y in [(0, 0), (l, 0), (l, d), (0, d)]]
        faces = [
            polygon([top[3], top[2], bottom[2], bottom[3]], "front"),
            polygon([top[1], top[2], bottom[2], bottom[1]], "side"),
            polygon(top, "top"),
        ]
        drawing = '<svg viewBox="0 0 130 106" aria-hidden="true">' + "".join(faces) + "</svg>"
    return (f'<div class="dimension {style}"><h4>{esc(title)}</h4>{drawing}'
            + (f"<dl>{rows}</dl>" if rows else '<p class="muted">尺寸待核实</p>') + "</div>")


def furniture_card(item, advice):
    product, package, unit = item.get("product_dimensions"), item.get("package_dimensions"), item["unit"]
    packages = item.get("packages", [])
    all_dims = [product, package] + [pack.get("dimensions") for pack in packages]
    largest = max((value for dims in all_dims if dims for value in dims.values() if value is not None), default=1)
    diagrams = [dimension_block("产品", product, unit, largest, "product")]
    if packages:
        diagrams += [dimension_block("包装 " + str(pack["id"]), pack.get("dimensions"), unit, largest, "package")
                     for pack in packages]
    else:
        diagrams.append(dimension_block("包装", package, unit, largest, "package"))

    message = ""
    if "form" in advice:
        form = "包装" if advice["form"] == "package" else "产品"
        parts = []
        for piece in advice["pieces"]:
            orientation = "原高朝上" if piece["axis"] == "height" else f"{AXES[piece['axis']]}轴朝上"
            label = str(piece["piece"]) + " · " if len(advice["pieces"]) > 1 else ""
            parts.append(f"{label}{orientation}，占地 {piece['length']:g} × {piece['width']:g} m"
                         f"，搬运高度 {piece['vertical_height']:g} m")
        chain = " → ".join(advice["doors"])
        opening = f"门洞 {chain}，最窄 {advice['bottleneck']:g} m" if chain else "同一空间"
        spare = f"，门宽余量合计 {advice['spare'] * 100:g} cm" if chain else ""
        message = f"<p>建议核查{form}方案。{esc('；'.join(parts))}。</p><p>{esc(opening + spare)}。</p>"
    origin = item["source"].get("file", item["data_file"])
    label = " · ".join(filter(None, [item.get("brand"), item["sku"], str(origin)]))
    return (f'<article class="furniture"><div class="item-title"><h3>{esc(item["name"])}</h3>'
            f'<p class="muted">{esc(label)}</p></div><div class="dimensions">{"".join(diagrams)}</div>'
            f'<div class="advice"><strong>{esc(advice["status"])}</strong>{message}</div></article>')


def preview(floor, items, advice, args):
    drawing, rows = floor_markup(floor)
    area_names = names(floor)
    start = area_names.get(args.start_area, args.start_area)
    end = area_names.get(args.destination_area, args.destination_area)
    notes = " ".join(floor.get("validation_notes", []))
    viable = [(result["spare"], item) for item, result in zip(items, advice) if "form" in result]
    recommendation = ""
    if viable:
        item = max(viable, key=lambda entry: entry[0])[1]
        basis = "按最窄门洞余量" if args.start_area != args.destination_area else "按已知外廓尺寸"
        recommendation = (f'<p class="recommendation">{basis}，可优先核查 '
                          f'<strong>{esc(item["name"])} · {esc(item["sku"])} · {esc(item["data_file"])}</strong>。</p>')
    cards = "".join(furniture_card(item, result) for item, result in zip(items, advice))
    return (ASSETS / "preview.html").read_text(encoding="utf-8").replace(
        "@@DRAWING@@", drawing).replace("@@ROWS@@", rows or '<li>无门洞记录</li>').replace(
        "@@ROUTE@@", esc(f"{start} → {end}")).replace("@@NOTES@@", esc(notes)).replace(
        "@@RECOMMENDATION@@", recommendation).replace("@@ITEMS@@", cards)


def animation(floor, item, cargo, args, doors, waypoints, clearance):
    area_names = names(floor)
    start = area_names.get(args.start_area, args.start_area)
    end = area_names.get(args.destination_area, args.destination_area)
    seconds = 0
    frames = []
    stages = []
    for index, (x, y, angle) in enumerate(waypoints):
        frames.append({"x": x, "y": y, "degrees": angle, "seconds": round(seconds, 4)})
        if index == len(waypoints) - 1:
            stages.append({"from": index, "label": "到达" + end, "detail": "整件家具已到达目标位置。"})
            break
        nx, ny, na = waypoints[index + 1]
        distance = math.hypot(nx - x, ny - y)
        rotation = abs(na - angle)
        label = "边移边转" if rotation > .1 and distance > .001 else "原地转向" if rotation > .1 else "平移"
        detail = f"移动 {distance:.2f} m，平面角度 {angle:.0f}° → {na:.0f}°。"
        stages.append({"from": index, "label": label, "detail": detail})
        seconds += max(.35, distance / .72 + rotation / 65)
    radius = math.hypot(cargo["length"], cargo["width"]) / 2
    extremes = [(x + sign * radius, y + sign * radius) for x, y, _ in waypoints for sign in (-1, 1)]
    route = {
        "floorplan": floor, "doors": doors, "footprint_m": cargo, "keyframes": frames, "stages": stages,
        "extent": extent(floor, extremes), "summary": f"{start} → {end} · {item['name']} · {item['sku']}",
        "form_label": "包装" if args.form == "package" else "产品",
        "axis_label": "原高朝上" if cargo["axis"] == "height" else AXES[cargo["axis"]] + "轴朝上",
        "area_names": area_names, "clearance_cm": math.floor(clearance * 1000) / 10,
    }
    payload = json.dumps(route, ensure_ascii=False, indent=2).replace("<", "\\u003c")
    return (ASSETS / "animation.html").read_text(encoding="utf-8").replace(
        "@@WALLS@@", wall_markup(floor)).replace("@@NOTES@@", esc(" ".join(floor.get("validation_notes", [])))).replace(
        "@@ROUTE_DATA@@", payload)
