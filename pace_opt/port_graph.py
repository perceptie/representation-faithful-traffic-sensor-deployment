"""OSM geometry for aggregate topology audits. All lengths and offsets are metric."""

import shutil
import subprocess
import xml.etree.ElementTree as ET
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from itertools import accumulate
from math import cos, dist, floor, hypot, isfinite, radians
from pathlib import Path


@dataclass
class Road:
    u: int
    v: int
    coords: tuple
    directions: set
    cumulative: tuple

    @property
    def length(self):
        return self.cumulative[-1]

    def midpoint(self):
        offset = self.length / 2
        i = max(1, bisect_left(self.cumulative, offset))
        x, y = self.coords[i - 1]
        xx, yy = self.coords[i]
        fraction = (offset - self.cumulative[i - 1]) / (self.cumulative[i] - self.cumulative[i - 1])
        return x + fraction * (xx - x), y + fraction * (yy - y)


@dataclass
class RoadNetwork:
    nodes: tuple
    roads: tuple
    raw_arcs: int
    projection: str


def _project(points, center, projection):
    lon, lat = center
    if projection == "equirectangular":
        scale = 6371008.8 * radians(1)
        return {
            p: ((p[0] - lon) * scale * cos(radians(lat)), (p[1] - lat) * scale) for p in points
        }, projection
    if projection != "utm":
        raise ValueError("projection must be utm or equirectangular")
    zone = min(60, max(1, floor((lon + 180) / 6) + 1))
    exe = shutil.which("proj")
    if exe is None:
        raise RuntimeError("UTM replay requires the offline PROJ 'proj' executable")
    cmd = [exe, "-f", "%.12f", "+proj=utm", f"+zone={zone}", "+ellps=WGS84"]
    if lat < 0:
        cmd.append("+south")
    result = subprocess.run(
        cmd, input="".join(f"{x} {y}\n" for x, y in points), text=True, capture_output=True, check=True
    )
    coords = [tuple(map(float, line.split())) for line in result.stdout.splitlines()]
    if len(coords) != len(points) or not all(isfinite(x) and isfinite(y) for x, y in coords):
        raise ValueError("Invalid UTM output")
    return dict(zip(points, coords)), f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


def read_graphml(path, projection="utm"):
    """Match sorted original node IDs, source edge order, and reverse-geometry merging in D2."""
    root = ET.parse(Path(path)).getroot()
    keys = {e.get("id"): e.get("attr.name") for e in root.findall("{*}key")}

    def attrs(element):
        return {keys[d.get("key")]: d.text for d in element.findall("{*}data")}

    graph = root.find("{*}graph")
    if graph.get("edgedefault") != "directed" or attrs(graph).get("crs", "").lower() != "epsg:4326":
        raise ValueError("Expected directed EPSG:4326 OSM GraphML")
    raw = {n.get("id"): attrs(n) for n in graph.findall("{*}node")}
    ids = {key: i for i, key in enumerate(sorted(raw))}
    nodes = [(float(raw[key]["x"]), float(raw[key]["y"])) for key in ids]
    points = dict.fromkeys(nodes)
    edges = []
    for e in graph.findall("{*}edge"):
        u, v = ids[e.get("source")], ids[e.get("target")]
        wkt = attrs(e).get("geometry")
        if wkt:
            kind, body = wkt.strip().split("(", 1)
            if kind.strip().upper() != "LINESTRING" or not body.endswith(")"):
                raise ValueError("Expected two-dimensional WKT LINESTRING")
            coords = tuple(tuple(map(float, p.split())) for p in body[:-1].split(","))
            if len(coords) < 2 or any(len(p) != 2 for p in coords):
                raise ValueError("Invalid LINESTRING")
        else:
            coords = (nodes[u], nodes[v])
        points.update(dict.fromkeys(coords))
        edges.append((u, v, coords))
    center = tuple(sum(p[i] for p in nodes) / len(nodes) for i in (0, 1))
    metric, crs = _project(points, center, projection)
    xy = tuple(metric[p] for p in nodes)
    roads = {}
    for u, v, coords in edges:
        line = tuple(metric[p] for p in coords)
        if dist(line[-1], xy[u]) < dist(line[0], xy[u]):
            line = line[::-1]
        if max(dist(line[0], xy[u]), dist(line[-1], xy[v])) > 0.25:
            raise ValueError("Road endpoint mismatch exceeds 0.25 m")
        key = (min(u, v), max(u, v), min(line, line[::-1]))
        if key not in roads:
            cumulative = (0.0, *accumulate(dist(a, b) for a, b in zip(line, line[1:])))
            roads[key] = Road(u, v, line, set(), cumulative)
        road = roads[key]
        road.directions.add(1 if line == road.coords else -1)
    return RoadNetwork(xy, tuple(roads.values()), len(edges), crs)


@dataclass(frozen=True)
class Site:
    host: int
    ports: tuple  # (physical road index, distance from its stored start)


@dataclass
class Cohort:
    sites: tuple
    counts: dict
    geometric_sites: tuple


_NEIGHBOR_CELLS = tuple((i, j) for i in (-1, 0, 1) for j in (-1, 0, 1))


def generate_sites(road_network, radius_m=20.0, min_ports=None, min_endpoint_clearance_m=None,
                   *, mode=None, resolve_collisions=None):
    """Build full-road or historical multi-port cohorts using a metric segment index.

    Clearance applies to the midpoint's distance to every original road vertex,
    consistent with the archive. The radius boundary is open for road capture.
    Geometric sites are retained separately for pre-collision historical replay.
    """
    if mode is None:
        mode = "full_road" if min_ports == 1 else "multiport_archive"
    if mode not in ("full_road", "multiport_archive"):
        raise ValueError("Unknown candidate mode")
    full = mode == "full_road"
    if min_ports is None:
        min_ports = 1 if full else 2
    if min_endpoint_clearance_m is None:
        min_endpoint_clearance_m = 0.0 if full else 20.0
    if resolve_collisions is None:
        resolve_collisions = "drop_nonhost" if full else "drop_hosts"
    if resolve_collisions not in ("drop_nonhost", "drop_hosts"):
        raise ValueError("Unknown offset collision policy")
    if full and (min_ports != 1 or min_endpoint_clearance_m != 0 or resolve_collisions != "drop_nonhost"):
        raise ValueError("Full-road mode requires one port, zero clearance and protected host midpoints")
    if (
        not isfinite(radius_m)
        or radius_m <= 0
        or min_ports < 1
        or not isfinite(min_endpoint_clearance_m)
        or min_endpoint_clearance_m < 0
    ):
        raise ValueError("Invalid footprint parameters")
    cell = max(radius_m, min_endpoint_clearance_m, 1.0)
    node_index = defaultdict(list)
    segment_index = defaultdict(list)
    for x, y in road_network.nodes:
        node_index[floor(x / cell), floor(y / cell)].append((x, y))
    segments = []
    for rid, road in enumerate(road_network.roads):
        ix, iy = floor(road.coords[0][0] / cell), floor(road.coords[0][1] / cell)
        for i, ((x, y), (xx, yy)) in enumerate(zip(road.coords, road.coords[1:])):
            dx, dy = xx - x, yy - y
            length = hypot(dx, dy)
            if not length:
                continue
            sid = len(segments)
            segments.append((rid, x, y, dx, dy, length, road.cumulative[i]))
            jx, jy = floor(xx / cell), floor(yy / cell)
            left, right = (ix, jx) if ix <= jx else (jx, ix)
            bottom, top = (iy, jy) if iy <= jy else (jy, iy)
            for col in range(left, right + 1):
                for row in range(bottom, top + 1):
                    segment_index[col, row].append(sid)
            ix, iy = jx, jy
    counts = defaultdict(int)
    candidates = []
    offsets = defaultdict(list)
    squared = radius_m**2
    clearance_sq = min_endpoint_clearance_m**2
    for host, road in enumerate(road_network.roads):
        if road.u == road.v or road.length < 1e-6:
            counts["loop_or_zero_length"] += 1
            continue
        x, y = road.midpoint()
        ix, iy = floor(x / cell), floor(y / cell)
        # The grid pitch is at least both search radii.
        neighbors = [(ix + di, iy + dj) for di, dj in _NEIGHBOR_CELLS]
        if (not full or min_endpoint_clearance_m > 0) and any(
            (x - xx) ** 2 + (y - yy) ** 2 <= clearance_sq
            for key in neighbors
            for xx, yy in node_index.get(key, ())
        ):
            counts["near_existing_node"] += 1
            continue
        near = set()
        for key in neighbors:
            near.update(segment_index.get(key, ()))
        projected = {}
        for sid in near:
            rid, xx, yy, dx, dy, length, base = segments[sid]
            rx, ry = x - xx, y - yy
            f = (rx * dx + ry * dy) / (length * length)
            if f < 0:
                f = 0.0
            elif f > 1:
                f = 1.0
            rx -= f * dx
            ry -= f * dy
            d2 = rx * rx + ry * ry
            if d2 < squared:
                candidate = (d2, base + f * length)
                if rid not in projected or candidate < projected[rid]:
                    projected[rid] = candidate
        if full:
            projected[host] = (0.0, road.length / 2)
        ports = tuple(
            sorted(
                (rid, s)
                for rid, (_, s) in projected.items()
                if (full and rid == host) or 1e-6 < s < road_network.roads[rid].length - 1e-6
            )
        )
        if len(ports) < min_ports:
            counts["too_few_ports"] += 1
            continue
        for rid, s in ports:
            offsets[rid].append((s, len(candidates)))
        candidates.append(Site(host, ports))
    if resolve_collisions == "drop_nonhost":
        removed = defaultdict(set)
        for rid, entries in offsets.items():
            # Host first, then ascending candidate ID. A bucket of width epsilon
            # can contain at most one accepted port (compare actual distances).
            buckets = defaultdict(list)
            for s, a in sorted(entries, key=lambda e: (candidates[e[1]].host != rid, e[1])):
                cell_id = floor(s / 1e-6)
                if any(abs(s - t) <= 1e-6 for j in (cell_id-1, cell_id, cell_id+1)
                       for t in buckets.get(j, ())):
                    removed[a].add(rid)
                else:
                    buckets[cell_id].append(s)
        sites = tuple(Site(site.host, tuple(p for p in site.ports if p[0] not in removed.get(a, ())))
                      for a, site in enumerate(candidates))
        counts["dropped_nonhost_ports"] = sum(map(len, removed.values()))
        counts["too_few_after_resolution"] = sum(len(s.ports) < min_ports for s in sites)
        return Cohort(tuple(s for s in sites if len(s.ports) >= min_ports), dict(counts), tuple(candidates))
    rejected = set()
    for entries in offsets.values():
        entries.sort()
        for (s, a), (t, b) in zip(entries, entries[1:]):
            if t - s <= 1e-6:
                rejected.update((a, b))
    counts["offset_conflicting_hosts"] = len(rejected)
    return Cohort(
        tuple(s for i, s in enumerate(candidates) if i not in rejected), dict(counts), tuple(candidates)
    )
