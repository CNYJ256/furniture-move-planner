"""Rebuild this case using the furniture-move-planner scripts."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from shapely.affinity import rotate, translate
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

CASE = Path(__file__).resolve().parent


def build(skill_dir):
    sys.path.insert(0, str(skill_dir / "scripts"))
    import geometry
    import move
    from pages import write_pages
    from walls import wall_shapes

    layout = move.read(CASE / "layout.json")
    floor = move.load_floor(CASE / "floorplan.json")
    start_area = layout["start_area"]
    clearance = layout["clearance_m"]
    placed, stages, catalogue = [], [], {}
    for item in layout["items"]:
        ref = (item["spec"], item["sku"])
        if ref not in catalogue:
            catalogue[ref] = next(product for product in move.load_items([CASE / item["spec"]])
                                  if product["sku"] == item["sku"])
        product = catalogue[ref]
        dims = product["product_dimensions"]
        unit = move.UNIT_TO_METRES[product["unit"]]
        width = dims["width"] * unit
        depth = dims.get("depth", dims.get("length")) * unit
        cargo = next(p for p in move.poses(product[item["form"] + "_dimensions"], product["unit"],
                                           False, layout.get("max_height_m")) if p["axis"] == item["vertical_axis"])
        room = item["room"]
        doors = move.selected_doors(floor, SimpleNamespace(start_area=start_area, destination_area=room,
                                                           doors=item.get("doors")))
        model = geometry.Model(dict(floor, obstacles=[*floor.get("obstacles", []), *placed]), doors, cargo, start_area)
        if "waypoints" in item:
            poses = item["waypoints"]
        else:
            poses = model.search(item["start"], item["goal"], .04, clearance)
        margin = model.verify(poses, start_area, room, clearance)
        x, y, angle = item["position"]
        finished = translate(rotate(box(-width/2, -depth/2, width/2, depth/2), angle, origin=(0, 0)), x, y)
        if not model.areas[room].covers(finished) or not finished.disjoint(model.barriers):
            raise ValueError(f"{item['name']} 的成品位置越界或与已有物体相交")
        if item["form"] == "product" and model.box(poses[-1]).symmetric_difference(finished).area > 1e-5:
            raise ValueError(f"{item['name']} 的成品搬运终点应与摆放外廓一致")
        polygon = list(finished.exterior.coords)[:-1]
        stages.append(dict(id=item["id"], name=item["name"], kind=item["kind"], sku=product["sku"],
                           spec=item["spec"], model=product["name"], position=item["position"], room=room,
                           form=item["form"], width=width, depth=depth, pose=cargo, polygon=polygon,
                           doors=[door["id"] for door in doors], frames=poses, minimum_clearance_m=margin,
                           previous_items=[p["id"] for p in placed], reason=item["reason"]))
        placed.append(dict(id=item["id"], polygon=polygon))

    focus = model.areas[layout["focus_room"]]
    walls = [Polygon(shape) for shape in wall_shapes(floor) if len(shape) > 2]
    usable = focus.difference(unary_union(walls))
    furniture = unary_union([Polygon(s["polygon"]) for s in stages if s["room"] == layout["focus_room"]])
    obstacles = unary_union([Polygon(o["polygon"]) for o in floor.get("obstacles", [])])
    if "door_reserve" in layout and not furniture.disjoint(box(*layout["door_reserve"])):
        raise ValueError("最终摆放侵入预留的门扇开启区")
    if "walking" in layout:
        walk = layout["walking"]
        space = usable.difference(furniture.union(obstacles)).buffer(-walk["width_m"] / 2)
        if not any(all(part.covers(Point(q)) for q in [walk["entry"], *walk["points"]])
                   for part in getattr(space, "geoms", [space])):
            raise ValueError("指定净宽的通道未连接全部使用点")
    plan = dict(units="m", route_angle="搬运外廓长轴沿 x 为 0°，顺时针为正",
                product_angle="产品宽轴沿 x 为 0°，顺时针为正", focus_area_m2=round(usable.area, 2),
                focus_furniture_m2=round(furniture.area, 2), dimensions=layout.get("dimensions", []),
                assumptions=layout["assumptions"], stages=stages)
    (CASE / "placement.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    write_pages(CASE, skill_dir / "assets", layout, plan, floor, model.areas, catalogue)
    print(f"{len(stages)} 件家具 · {CASE / 'preview.html'} · {CASE / 'move.html'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path, default=CASE.parents[1],
                        help="复制案例到工作区后，指定 furniture-move-planner 目录")
    build(parser.parse_args().skill_dir.resolve())
