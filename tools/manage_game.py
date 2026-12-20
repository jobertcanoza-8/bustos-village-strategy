#!/usr/bin/env python3
"""Prepare map data, rebuild the browser game, and optionally serve it locally."""

import argparse
import json
import math
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BOUNDARIES = ROOT / "data" / "bustos_barangays.geojson"
ROAD_DATA = ROOT / "data" / "bustos_roads.geojson"
ROAD_CLASSES = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary",
    "primary_link", "secondary", "secondary_link", "tertiary",
    "tertiary_link", "unclassified", "residential", "living_street",
    "service", "track",
}


def all_boundary_coordinates(boundaries):
    for feature in boundaries["features"]:
        geometry = feature["geometry"]
        polygons = (
            geometry["coordinates"]
            if geometry["type"] == "MultiPolygon"
            else [geometry["coordinates"]]
        )
        for polygon in polygons:
            for ring in polygon:
                yield from ring


def simplify(points, tolerance_m=1.5):
    if len(points) < 3:
        return points

    latitude = math.radians(sum(point[1] for point in points) / len(points))
    longitude_scale = 111_320 * math.cos(latitude)
    projected = [
        (longitude * longitude_scale, latitude * 111_320)
        for longitude, latitude in points
    ]
    retained = {0, len(points) - 1}
    pending = [(0, len(points) - 1)]
    while pending:
        start, end = pending.pop()
        ax, ay = projected[start]
        bx, by = projected[end]
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        farthest_distance = 0
        farthest_index = None
        for index in range(start + 1, end):
            px, py = projected[index]
            fraction = (
                max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / length_squared))
                if length_squared
                else 0
            )
            distance = math.hypot(px - (ax + fraction * dx), py - (ay + fraction * dy))
            if distance > farthest_distance:
                farthest_distance, farthest_index = distance, index
        if farthest_index is not None and farthest_distance > tolerance_m:
            retained.add(farthest_index)
            pending.extend(((start, farthest_index), (farthest_index, end)))
    return [points[index] for index in sorted(retained)]


def download_roads():
    boundaries = json.loads(BOUNDARIES.read_text(encoding="utf-8"))
    coordinates = list(all_boundary_coordinates(boundaries))
    west = min(point[0] for point in coordinates)
    south = min(point[1] for point in coordinates)
    east = max(point[0] for point in coordinates)
    north = max(point[1] for point in coordinates)
    query = urlencode({"bbox": f"{west},{south},{east},{north}"})
    request = Request(
        f"https://api.openstreetmap.org/api/0.6/map?{query}",
        headers={"User-Agent": "BustosVillageStrategy/1.0"},
    )
    print("Downloading OSM streets for the Bustos map extent...")
    with urlopen(request, timeout=90) as response:
        osm_xml = response.read()

    root = ET.fromstring(osm_xml)
    nodes = {
        node.attrib["id"]: (float(node.attrib["lon"]), float(node.attrib["lat"]))
        for node in root.findall("node")
    }
    features = []
    for way in root.findall("way"):
        tags = {tag.attrib["k"]: tag.attrib["v"] for tag in way.findall("tag")}
        highway = tags.get("highway")
        if highway not in ROAD_CLASSES:
            continue
        points = [
            nodes[reference.attrib["ref"]]
            for reference in way.findall("nd")
            if reference.attrib["ref"] in nodes
        ]
        points = simplify(points)
        if len(points) < 2:
            continue
        properties = {"osm_id": int(way.attrib["id"]), "highway": highway}
        properties.update(
            {key: tags[key] for key in ("name", "surface", "lanes", "oneway") if key in tags}
        )
        features.append(
            {
                "type": "Feature",
                "properties": properties,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [round(longitude, 6), round(latitude, 6)]
                        for longitude, latitude in points
                    ],
                },
            }
        )
    if not features:
        raise RuntimeError("The OSM response contained no usable road geometry.")

    collection = {
        "type": "FeatureCollection",
        "name": "Bustos OpenStreetMap roads",
        "source": f"OpenStreetMap API map extract, downloaded {date.today().isoformat()}",
        "features": features,
    }
    contents = json.dumps(collection, separators=(",", ":"), ensure_ascii=False) + "\n"
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=ROAD_DATA.parent,
            prefix="bustos-roads-",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(contents)
        temporary_path.replace(ROAD_DATA)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
    print(f"Downloaded {len(features):,} road features to {ROAD_DATA.relative_to(ROOT)}.")


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Local web server host.")
    parser.add_argument("--port", type=int, default=8000, help="Local web server port.")
    parser.add_argument(
        "--refresh-roads",
        action="store_true",
        help="Download a fresh OpenStreetMap road extract before building.",
    )
    parser.add_argument(
        "--no-server",
        action="store_true",
        help="Download missing data and rebuild index.html without serving it.",
    )
    return parser.parse_args()


def main():
    args = parse_arguments()
    if not BOUNDARIES.is_file():
        raise FileNotFoundError(f"Required barangay boundary data is missing: {BOUNDARIES}")
    if args.refresh_roads or not ROAD_DATA.is_file():
        download_roads()

    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_bustos_map.py")],
        cwd=ROOT,
        check=True,
    )
    if args.no_server:
        return

    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"Game ready at http://{args.host}:{server.server_port}/")
        print("Press Ctrl+C to stop the server.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nGame server stopped.")


if __name__ == "__main__":
    main()
