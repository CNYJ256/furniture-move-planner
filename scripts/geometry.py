"""Configuration-space search and continuous clearance verification, in metres."""
import heapq
import itertools
import math

import numpy as np
from shapely import contains_xy
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize_full, unary_union

EPSILON = 1e-8


def angle_delta(start, end):
    return (end - start + 90) % 180 - 90


class Model:
    def __init__(self, floor, doors, cargo, start_area):
        self.half_length = cargo["length"] / 2
        self.half_width = cargo["width"] / 2
        self.radius = math.hypot(self.half_length, self.half_width)
        a, b = self.half_length, self.half_width
        self.corners = np.array([[-a, -b], [a, -b], [a, b], [-a, b]])
        self.doors = doors
        walls = [LineString([wall["start"], wall["end"]]) for wall in floor["walls"]]
        openings = [LineString([door["opening_start"], door["opening_end"]]) for door in floor["doors"]]
        faces, _, _, invalid = polygonize_full(unary_union(walls + openings))
        if invalid.geoms or not faces.geoms:
            raise ValueError("Wall and opening lines need closed, valid room boundaries.")
        self.faces = list(faces.geoms)
        self.areas = {}
        for area in floor.get("areas", []):
            if area["id"] == "outside":
                continue
            matches = [face for face in self.faces if face.contains(Point(area["point"]))]
            if len(matches) != 1:
                raise ValueError(f"Area anchor is outside its room: {area['id']}")
            self.areas[area["id"]] = matches[0]
        self.interior = unary_union(self.faces)
        self.area_chain = [start_area]
        for door in doors:
            first = self.area_chain[-1]
            second = next(area for area in door["connects"] if area != first)
            opening = LineString([door["opening_start"], door["opening_end"]])
            adjacent = [face for face in self.faces if opening.difference(face.boundary.buffer(1e-7)).is_empty]
            expected = []
            for area in (first, second):
                if area == "outside":
                    continue
                if area not in self.areas:
                    raise ValueError(f"Add an internal areas[] point for {area!r} to verify door adjacency.")
                expected.append(self.areas[area])
            if len(adjacent) != len(expected) or any(face not in adjacent for face in expected):
                raise ValueError(f"Door {door['id']} does not separate the stated areas.")
            self.area_chain.append(second)

        allowed = {door["id"] for door in doors}
        barriers = list(walls)
        for door, opening in zip(floor["doors"], openings):
            if door["id"] not in allowed:
                barriers.append(opening)
                continue
            a, b = list(opening.coords)
            for start, end in ((a, door["clear_start"]), (door["clear_end"], b)):
                if math.dist(start, end) > EPSILON:
                    barriers.append(LineString([start, end]))

        self.obstacles = [Polygon(obstacle["polygon"]) for obstacle in floor.get("obstacles", [])]
        if any(not obstacle.is_valid or obstacle.area <= 0 for obstacle in self.obstacles):
            raise ValueError("Each obstacle must be a valid polygon with nonzero area.")
        self.segments = [list(line.coords) for line in barriers]
        for obstacle in self.obstacles:
            ring = list(obstacle.exterior.coords)
            self.segments.extend(zip(ring, ring[1:]))
        self.barriers = unary_union(barriers + self.obstacles)

    def box(self, pose):
        x, y, degrees = pose
        angle = math.radians(degrees)
        c, s = math.cos(angle), math.sin(angle)
        return Polygon(self.corners @ [[c, s], [-s, c]] + [x, y])

    def segment_bound(self, start, end, minimum, resolution=.005):
        delta = np.subtract(end, start)
        motion = math.hypot(*delta[:2]) + self.radius * abs(math.radians(delta[2]))
        intervals = max(1, math.ceil(motion / resolution))
        sampled = math.inf
        for i in range(intervals + 1):
            distance = self.box(np.add(start, delta * (i / intervals))).distance(self.barriers)
            if distance <= minimum:
                return None
            sampled = min(sampled, distance)
        # Distance to a barrier is 1-Lipschitz in maximum point displacement.
        bound = sampled - motion / (2 * intervals)
        return bound if bound > minimum else None

    def check_area(self, pose, area):
        box = self.box(pose)
        if area == "outside":
            if not box.disjoint(self.interior):
                raise ValueError("The starting or ending cargo must be entirely outside.")
        elif area not in self.areas:
            raise ValueError(f"Add an internal areas[] point for {area!r} to check the complete box.")
        elif not self.areas[area].contains(box):
            raise ValueError(f"The starting or ending cargo is not entirely inside {area!r}.")

    def crossing_order(self, poses):
        events = []
        for door in self.doors:
            a, b = np.array([door["clear_start"], door["clear_end"]])
            dx, dy = b - a
            previous = None
            for index, (x, y, _) in enumerate(poses):
                signed = dx * (y - a[1]) - dy * (x - a[0])
                if abs(signed) < EPSILON:
                    continue
                if previous and previous[1] * signed < 0:
                    last_index, _ = previous
                    for step in range(last_index, index):
                        left, right = poses[step][:2], poses[step + 1][:2]
                        if left == right:
                            continue
                        travel = LineString([left, right])
                        crossing = travel.intersection(LineString([a, b]))
                        if not crossing.is_empty:
                            offset = travel.project(crossing) / travel.length if crossing.geom_type == "Point" else 0
                            events.append((step + offset, door["id"]))
                            break
                previous = index, signed
        return [door for _, door in sorted(events)]

    def verify(self, poses, start_area, goal_area, minimum):
        if len(poses) < 2 or all(pose == poses[0] for pose in poses):
            raise ValueError("The route needs two or more distinct poses.")
        self.check_area(poses[0], start_area)
        self.check_area(poses[-1], goal_area)
        order = self.crossing_order(poses)
        expected = [door["id"] for door in self.doors]
        if order != expected:
            raise ValueError(f"Door crossing order {order} does not match {expected}.")
        bounds = []
        for index, (start, end) in enumerate(zip(poses, poses[1:]), 1):
            bound = self.segment_bound(start, end, minimum)
            if bound is None:
                bound = self.segment_bound(start, end, minimum, .0008)
            if bound is None:
                raise ValueError(f"Segment {index} intersects a barrier or lacks the requested clearance.")
            bounds.append(bound)
        return min(bounds)

    def grid(self, start, goal, step, clearance):
        angle_count = 60
        segments = np.asarray(self.segments)
        extremes = np.vstack([segments.reshape(-1, 2), start[:2], goal[:2]])
        origin = extremes.min(axis=0) - .30
        limits = extremes.max(axis=0) + .30
        nx, ny = np.ceil((limits - origin) / step).astype(int) + 1
        if nx * ny * angle_count > 15_000_000:
            raise ValueError("Search grid is too large. Increase --step or supply verified waypoints.")
        xs = origin[0] + np.arange(nx) * step
        ys = origin[1] + np.arange(ny) * step
        degrees = np.linspace(0, 180, angle_count, endpoint=False)
        radians = np.radians(degrees)
        c, s = np.cos(radians), np.sin(radians)
        blocked = np.zeros((nx, ny, angle_count), dtype=bool)
        hu, hv = self.half_length + clearance, self.half_width + clearance
        reach = math.hypot(hu, hv)

        for p, q in segments:
            mid_x, mid_y = (p + q) / 2
            ex, ey = (q - p) / 2
            xi = slice(*np.searchsorted(xs, [mid_x - abs(ex) - reach, mid_x + abs(ex) + reach]))
            yi = slice(*np.searchsorted(ys, [mid_y - abs(ey) - reach, mid_y + abs(ey) + reach]))
            dx, dy = (xs[xi] - mid_x)[:, None, None], (ys[yi] - mid_y)[None, :, None]
            # The rectangle axes and segment normal are the separating axes.
            nx_axis, ny_axis = -ey, ex
            blocked[xi, yi] |= (
                (abs(dx*c + dy*s) <= hu + abs(ex*c + ey*s))
                & (abs(-dx*s + dy*c) <= hv + abs(-ex*s + ey*c))
                & (abs(dx*nx_axis + dy*ny_axis)
                   <= hu*abs(nx_axis*c + ny_axis*s) + hv*abs(-nx_axis*s + ny_axis*c))
            )
        for obstacle in self.obstacles:
            blocked |= contains_xy(obstacle, xs[:, None], ys[None, :])[:, :, None]
        return blocked, xs, ys, degrees

    def search(self, start, goal, step, minimum):
        if not math.isfinite(step) or not .01 <= step <= .20:
            raise ValueError("--step must be between .01 and .20 metres.")
        if self.segment_bound(start, goal, minimum) is not None:
            return [start, goal]

        # Extra clearance on the lattice reduces near-contact interpolation failures.
        for padding in (.025, .045, .010):
            result = self.search_grid(start, goal, step, minimum, padding)
            if result is not None:
                return result
        raise ValueError("Search did not find a validated route at this resolution. Try other poses or waypoints.")

    def search_grid(self, start, goal, step, minimum, padding):
        blocked, xs, ys, degrees = self.grid(start, goal, step, minimum + padding)
        nx, ny, na = blocked.shape
        progress = np.full((nx, ny), -1, dtype=np.int16)
        for index, area in enumerate(self.area_chain):
            if area == "outside":
                inside = ~contains_xy(self.interior, xs[:, None], ys[None, :])
            else:
                inside = contains_xy(self.areas[area], xs[:, None], ys[None, :])
            progress[inside] = index
        # Keep centres on a net doorway eligible at a lattice line shared by two rooms.
        for index, door in enumerate(self.doors):
            start_edge, end_edge = np.asarray([door["clear_start"], door["clear_end"]])
            dx, dy = end_edge - start_edge
            qx, qy = xs[:, None] - start_edge[0], ys[None, :] - start_edge[1]
            dot = qx * dx + qy * dy
            on_portal = (abs(qx * dy - qy * dx) < EPSILON) & (dot >= -EPSILON) & (dot <= dx*dx + dy*dy + EPSILON)
            progress[on_portal] = index
        blocked |= (progress < 0)[:, :, None]
        targets = [tuple((a + b) / 2 for a, b in zip(door["clear_start"], door["clear_end"]))
                   for door in self.doors] + [goal[:2]]
        headings = [math.degrees(math.atan2(
            door["clear_end"][1] - door["clear_start"][1],
            door["clear_end"][0] - door["clear_start"][0],
        )) + 90 for door in self.doors] + [goal[2]]
        remaining = [sum(math.dist(a, b) for a, b in zip(targets[index:], targets[index+1:]))
                     for index in range(len(targets))]
        angle_step = 180 / na
        rotate_cost = self.radius * math.radians(angle_step)

        def grid_pose(state):
            i, j, k = state
            return (float(xs[i]), float(ys[j]), float(degrees[k]))

        def unwrap(pose, reference):
            return (*pose[:2], reference + angle_delta(reference, pose[2]))

        def attach(pose, area_index):
            i = round((pose[0] - xs[0]) / step)
            j = round((pose[1] - ys[0]) / step)
            k = round(pose[2] / angle_step) % na
            offsets = sorted(itertools.product(range(-2, 3), repeat=3),
                             key=lambda d: sum(abs(value) for value in d))
            for di, dj, dk in offsets:
                node = i + di, j + dj, (k + dk) % na
                if not (0 <= node[0] < nx and 0 <= node[1] < ny) or blocked[node] or progress[node[:2]] != area_index:
                    continue
                if self.segment_bound(pose, unwrap(grid_pose(node), pose[2]), minimum) is not None:
                    return node
            return None

        first, last = attach(start, 0), attach(goal, len(self.area_chain) - 1)
        if first is None or last is None:
            return None

        def estimate(state):
            i, j, k = state

            area = progress[i, j]
            distance = math.dist((xs[i], ys[j]), targets[area]) + remaining[area]
            return distance + self.radius * abs(math.radians(angle_delta(degrees[k], headings[area])))

        transitions = [(i, j, k, step * math.hypot(i, j) + rotate_cost * abs(k))
                       for i, j, k in itertools.product((-1, 0, 1), repeat=3) if i or j or k]
        queue = [(estimate(first), 0., first)]
        costs = {first: 0.}
        parents = {}
        visited = 0
        while queue:
            _, cost, state = heapq.heappop(queue)
            if state == last:
                break
            if cost != costs[state]:
                continue
            visited += 1
            if visited > 180_000:
                return None
            i, j, k = state
            for di, dj, dk, delta_cost in transitions:
                candidate = i + di, j + dj, (k + dk) % na
                if not (0 <= candidate[0] < nx and 0 <= candidate[1] < ny) or blocked[candidate]:
                    continue
                if not 0 <= progress[candidate[:2]] - progress[state[:2]] <= 1:
                    continue
                price = cost + delta_cost
                if price < costs.get(candidate, math.inf):
                    costs[candidate] = price
                    parents[candidate] = state
                    heapq.heappush(queue, (price + 3 * estimate(candidate), price, candidate))
        else:
            return None

        states = [last]
        while states[-1] != first:
            states.append(parents[states[-1]])
        poses = [start]
        for state in reversed(states):
            poses.append(unwrap(grid_pose(state), poses[-1][2]))
        poses.append(unwrap(goal, poses[-1][2]))

        preferred = self.simplify(poses, minimum + padding / 2)
        return preferred if preferred is not None else self.simplify(poses, minimum)

    def simplify(self, poses, minimum):
        simplified = [poses[0]]
        index = 0
        while index < len(poses) - 1:
            for end in range(min(index + 55, len(poses) - 1), index, -1):
                if self.segment_bound(poses[index], poses[end], minimum, .014) is not None:
                    break
            else:
                return None
            simplified.append(poses[end])
            index = end
        return simplified
