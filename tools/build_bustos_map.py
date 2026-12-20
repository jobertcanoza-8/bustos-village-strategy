import html
import json
import math
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "bustos_barangays.geojson"
ROAD_SOURCE = ROOT / "data" / "bustos_roads.geojson"
OUTPUT = ROOT / "index.html"
AUTHALIC_RADIUS_M = 6_371_007.1809
VIEW_WIDTH = 1100
VIEW_HEIGHT = 760
PADDING = 36
SATELLITE_ZOOM = 15

COLORS = [
    "#d8e9dc", "#e8e2c7", "#d8e6ec", "#ead9d6", "#e1dcec",
    "#dfe7cc", "#ecdeda", "#d5e6e1", "#e6dfc7", "#dfd8e6",
    "#dce9cf", "#e9dfd0", "#d3e2e8", "#e7dce0",
]

# Illustrative prototype values only; not verified property-market quotes.
GAME_PRICE_PHP_PER_SQM = {
    "Poblacion": 6000,
    "Malamig": 4000,
    "Bonga Mayor": 3000,
    "Bonga Menor": 2500,
    "San Pedro": 2500,
    "Catacte": 2000,
    "Tibagan": 2000,
    "Tanawan": 1500,
    "Talampas": 1500,
    "Cambaog": 1500,
    "Buisan": 1500,
    "Liciada": 1500,
    "Camachilihan": 1200,
    "Malawak": 1200,
}


def polygons_for(geometry):
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"Unsupported geometry type: {geometry['type']}")


def all_rings(geometry):
    return [ring for polygon in polygons_for(geometry) for ring in polygon]


def project_factory(features):
    coordinates = [
        point
        for feature in features
        for ring in all_rings(feature["geometry"])
        for point in ring
    ]
    latitude0 = math.radians(sum(point[1] for point in coordinates) / len(coordinates))
    longitude0 = math.radians(sum(point[0] for point in coordinates) / len(coordinates))

    def project(longitude, latitude):
        phi = math.radians(latitude)
        delta_lambda = math.radians(longitude) - longitude0
        denominator = (
            1
            + math.sin(latitude0) * math.sin(phi)
            + math.cos(latitude0) * math.cos(phi) * math.cos(delta_lambda)
        )
        factor = math.sqrt(2 / denominator)
        return (
            AUTHALIC_RADIUS_M
            * factor
            * math.cos(phi)
            * math.sin(delta_lambda),
            AUTHALIC_RADIUS_M
            * factor
            * (
                math.cos(latitude0) * math.sin(phi)
                - math.sin(latitude0) * math.cos(phi) * math.cos(delta_lambda)
            ),
        )

    return project


def polygon_area_m2(polygon, project):
    def ring_area(ring):
        points = [project(*coordinate) for coordinate in ring]
        area_twice = sum(
            points[index][0] * points[(index + 1) % len(points)][1]
            - points[(index + 1) % len(points)][0] * points[index][1]
            for index in range(len(points))
        )
        return abs(area_twice) / 2

    return max(0, ring_area(polygon[0]) - sum(ring_area(ring) for ring in polygon[1:]))


def feature_area_m2(geometry, project):
    return sum(
        polygon_area_m2(polygon, project)
        for polygon in polygons_for(geometry)
    )


def web_mercator_pixel(longitude, latitude, zoom=SATELLITE_ZOOM):
    latitude = max(-85.05112878, min(85.05112878, latitude))
    world_size = 256 * 2**zoom
    sine = math.sin(math.radians(latitude))
    return (
        (longitude + 180) / 360 * world_size,
        (0.5 - math.log((1 + sine) / (1 - sine)) / (4 * math.pi)) * world_size,
    )


def screen_projector(features):
    coordinates = [
        point
        for feature in features
        for ring in all_rings(feature["geometry"])
        for point in ring
    ]
    pixels = [web_mercator_pixel(*point) for point in coordinates]
    x_values = [point[0] for point in pixels]
    y_values = [point[1] for point in pixels]
    min_x, max_x = min(x_values), max(x_values)
    min_y, max_y = min(y_values), max(y_values)
    scale = min(
        (VIEW_WIDTH - 2 * PADDING) / (max_x - min_x),
        (VIEW_HEIGHT - 2 * PADDING) / (max_y - min_y),
    )
    offset_x = (VIEW_WIDTH - (max_x - min_x) * scale) / 2
    offset_y = (VIEW_HEIGHT - (max_y - min_y) * scale) / 2

    def project_pixel(x, y):
        return (
            offset_x + (x - min_x) * scale,
            offset_y + (y - min_y) * scale,
        )

    def project(longitude, latitude):
        return project_pixel(*web_mercator_pixel(longitude, latitude))

    return project, project_pixel


def svg_path(geometry, project):
    paths = []
    for ring in all_rings(geometry):
        points = [project(*coordinate) for coordinate in ring]
        if points:
            paths.append(
                "M "
                + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points)
                + " Z"
            )
    return " ".join(paths)


def ring_centroid(ring):
    area_twice = center_x = center_y = 0.0
    for first, second in zip(ring, ring[1:] + ring[:1]):
        cross = first[0] * second[1] - second[0] * first[1]
        area_twice += cross
        center_x += (first[0] + second[0]) * cross
        center_y += (first[1] + second[1]) * cross
    if abs(area_twice) < 1e-12:
        return (
            sum(point[0] for point in ring) / len(ring),
            sum(point[1] for point in ring) / len(ring),
        )
    return center_x / (3 * area_twice), center_y / (3 * area_twice)


def point_in_ring(point, ring):
    x, y = point
    inside = False
    previous = len(ring) - 1
    for index, (current_x, current_y) in enumerate(ring):
        previous_x, previous_y = ring[previous]
        if (current_y > y) != (previous_y > y):
            crossing_x = (
                (previous_x - current_x) * (y - current_y)
                / (previous_y - current_y)
                + current_x
            )
            if x < crossing_x:
                inside = not inside
        previous = index
    return inside


def point_in_geometry(point, geometry):
    for polygon in polygons_for(geometry):
        if point_in_ring(point, polygon[0]) and not any(
            point_in_ring(point, ring) for ring in polygon[1:]
        ):
            return True
    return False


def road_network_markup(road_features, project):
    road_markup = []
    for feature in road_features:
        geometry = feature["geometry"]
        if geometry["type"] != "LineString":
            continue
        coordinates = geometry["coordinates"]
        if len(coordinates) < 2:
            continue
        points = [project(*coordinate) for coordinate in coordinates]
        path_data = (
            "M "
            + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        )
        properties = feature["properties"]
        highway = properties.get("highway", "residential")
        safe_highway = html.escape(highway, quote=True)
        road_id = f"osm-road-{properties['osm_id']}"
        road_name = properties.get("name") or highway.replace("_", " ").title()
        title = html.escape(f"{road_name} · OpenStreetMap {highway}")
        road_markup.append(
            f'<path class="road-casing road-{safe_highway}" d="{path_data}"/>'
            f'<path class="road road-{safe_highway}" id="{road_id}" '
            f'data-highway="{safe_highway}" d="{path_data}">'
            f"<title>{title}</title></path>"
        )
    return "".join(road_markup)


def projected_road_segments(road_features, project):
    segments = []
    for feature in road_features:
        geometry = feature["geometry"]
        if geometry["type"] != "LineString":
            continue
        points = [project(*coordinate) for coordinate in geometry["coordinates"]]
        road_id = feature["properties"]["osm_id"]
        segments.extend(
            (first, second, road_id)
            for first, second in zip(points, points[1:])
        )
    return segments


def lot_road_access(geometry, project, road_segments):
    projected_rings = [
        [project(*coordinate) for coordinate in ring]
        for ring in all_rings(geometry)
    ]
    xs = [point[0] for ring in projected_rings for point in ring]
    ys = [point[1] for ring in projected_rings for point in ring]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cell_width = (max_x - min_x) / 10
    cell_height = (max_y - min_y) / 10
    margin = max(cell_width, cell_height) * 2
    candidates = [
        segment
        for segment in road_segments
        if max(segment[0][0], segment[1][0]) >= min_x - margin
        and min(segment[0][0], segment[1][0]) <= max_x + margin
        and max(segment[0][1], segment[1][1]) >= min_y - margin
        and min(segment[0][1], segment[1][1]) <= max_y + margin
    ]
    if not candidates:
        candidates = road_segments
    if not candidates:
        raise ValueError("No mapped road geometry is available for plot access.")

    frontage_radius_squared = (min(cell_width, cell_height) * 0.45) ** 2
    accesses = []
    for row in range(10):
        for column in range(10):
            x = min_x + (column + 0.5) * cell_width
            y = min_y + (row + 0.5) * cell_height
            nearest_distance = math.inf
            nearest_point = None
            nearby_roads = set()
            for first, second, road_id in candidates:
                dx, dy = second[0] - first[0], second[1] - first[1]
                length_squared = dx * dx + dy * dy
                fraction = (
                    max(0, min(1, ((x - first[0]) * dx + (y - first[1]) * dy) / length_squared))
                    if length_squared
                    else 0
                )
                road_x = first[0] + fraction * dx
                road_y = first[1] + fraction * dy
                distance_squared = (x - road_x) ** 2 + (y - road_y) ** 2
                if distance_squared < nearest_distance:
                    nearest_distance = distance_squared
                    nearest_point = (road_x, road_y)
                if distance_squared <= frontage_radius_squared:
                    nearby_roads.add(road_id)
            if nearest_point is None:
                raise ValueError("Could not find mapped road access for a game plot.")
            accesses.append(
                {
                    "roadX": round(nearest_point[0], 2),
                    "roadY": round(nearest_point[1], 2),
                    "frontages": max(1, len(nearby_roads)),
                }
            )
    return accesses


def npc_plot_numbers(feature, project):
    projected_polygons = [
        [
            [project(*coordinate) for coordinate in ring]
            for ring in polygon
        ]
        for polygon in polygons_for(feature["geometry"])
    ]
    projected_geometry = {
        "type": feature["geometry"]["type"],
        "coordinates": (
            projected_polygons[0]
            if feature["geometry"]["type"] == "Polygon"
            else projected_polygons
        ),
    }
    points = [point for ring in all_rings(projected_geometry) for point in ring]
    min_x, max_x = min(point[0] for point in points), max(point[0] for point in points)
    min_y, max_y = min(point[1] for point in points), max(point[1] for point in points)
    excluded = {55, 56, 65, 66} if feature["properties"]["name"] == "Bonga Mayor" else set()
    candidates = []
    for row in range(10):
        for column in range(10):
            lot = row * 10 + column + 1
            center = (
                min_x + (column + 0.5) * (max_x - min_x) / 10,
                min_y + (row + 0.5) * (max_y - min_y) / 10,
            )
            if lot not in excluded and point_in_geometry(center, projected_geometry):
                candidates.append(lot)
    rng = random.Random(feature["properties"]["osm_id"])
    return sorted(rng.sample(candidates, min(5, len(candidates))))


def label_coordinate(feature):
    geometry = feature["geometry"]
    ring = (
        geometry["coordinates"][0]
        if geometry["type"] == "Polygon"
        else geometry["coordinates"][0][0]
    )
    center = ring_centroid(ring)
    if point_in_ring(center, ring):
        return center
    longitudes = [point[0] for point in ring]
    latitudes = [point[1] for point in ring]
    candidates = []
    for y_step in range(1, 21):
        for x_step in range(1, 21):
            candidate = (
                min(longitudes)
                + (max(longitudes) - min(longitudes)) * x_step / 21,
                min(latitudes)
                + (max(latitudes) - min(latitudes)) * y_step / 21,
            )
            if point_in_ring(candidate, ring):
                distance = (
                    (candidate[0] - center[0]) ** 2
                    + (candidate[1] - center[1]) ** 2
                )
                candidates.append((distance, candidate))
    return min(candidates)[1] if candidates else center


def build():
    geojson = json.loads(SOURCE.read_text())
    roads_geojson = json.loads(ROAD_SOURCE.read_text())
    features = geojson["features"]
    road_features = roads_geojson["features"]
    project_area = project_factory(features)
    project_screen, project_pixel = screen_projector(features)
    road_segments = projected_road_segments(road_features, project_screen)

    svg_elements = []
    label_elements = []
    sidebar_buttons = []
    territory_data = []
    coordinates = [
        point
        for feature in features
        for ring in all_rings(feature["geometry"])
        for point in ring
    ]
    tile_xs = [web_mercator_pixel(*point)[0] // 256 for point in coordinates]
    tile_ys = [web_mercator_pixel(*point)[1] // 256 for point in coordinates]
    satellite_tiles = []
    for tile_y in range(int(min(tile_ys)), int(max(tile_ys)) + 1):
        for tile_x in range(int(min(tile_xs)), int(max(tile_xs)) + 1):
            x1, y1 = project_pixel(tile_x * 256, tile_y * 256)
            x2, y2 = project_pixel((tile_x + 1) * 256, (tile_y + 1) * 256)
            satellite_tiles.append(
                f'<image class="satellite-tile" '
                f'href="https://server.arcgisonline.com/ArcGIS/rest/services/'
                f'World_Imagery/MapServer/tile/{SATELLITE_ZOOM}/{tile_y}/{tile_x}" '
                f'x="{x1:.2f}" y="{y1:.2f}" width="{x2-x1:.2f}" '
                f'height="{y2-y1:.2f}" preserveAspectRatio="none"/>'
            )

    for index, feature in enumerate(features):
        name = feature["properties"]["name"]
        escaped_name = html.escape(name, quote=True)
        area_sqm = round(feature_area_m2(feature["geometry"], project_area))
        price = GAME_PRICE_PHP_PER_SQM.get(name, 1500)
        path_data = svg_path(feature["geometry"], project_screen)
        svg_elements.append(
            f'<path class="territory" data-name="{escaped_name}" '
            f'fill="{COLORS[index % len(COLORS)]}" '
            f'd="{path_data}">'
            f"<title>{escaped_name}</title></path>"
        )
        label_x, label_y = project_screen(*label_coordinate(feature))
        label_elements.append(
            f'<text class="label" x="{label_x:.2f}" y="{label_y:.2f}" '
            f'aria-hidden="true">{escaped_name}</text>'
        )
        sidebar_buttons.append(
            f'<button class="barangay" data-name="{escaped_name}">'
            f"{escaped_name}</button>"
        )
        territory_data.append(
            {
                "name": name,
                "areaSqm": area_sqm,
                "pricePerSqm": price,
                "npcPlots": npc_plot_numbers(feature, project_screen),
                "lotRoadAccess": lot_road_access(
                    feature["geometry"], project_screen, road_segments
                ),
            }
        )

    data_script = json.dumps(territory_data, ensure_ascii=False)
    satellite_script = "".join(satellite_tiles)
    road_script = road_network_markup(road_features, project_screen)
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bustos Village Strategy</title>
<style>
:root{{color-scheme:light;--ink:#17243a;--muted:#65748b;--accent:#db3152;--paper:#f6f7f3;--line:#d8dfdf}}
*{{box-sizing:border-box}}html,body{{width:100%;height:100%;margin:0;overflow:hidden}}body{{background:var(--paper);font:15px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);display:grid;grid-template-rows:auto minmax(0,1fr) auto}}
header{{display:flex;justify-content:space-between;align-items:center;gap:14px;padding:10px clamp(14px,2vw,28px);background:#fff;border-bottom:1px solid var(--line);min-height:68px}}h1{{font-size:clamp(20px,2.4vw,28px);margin:0 0 2px}}header p{{margin:0;color:var(--muted);font-size:13px}}.brand{{min-width:0}}.mobile-switch{{display:none;gap:5px}}.mobile-switch button{{border:1px solid var(--line);border-radius:8px;background:#fff;padding:6px 9px;color:var(--ink)}}.mobile-switch button.active{{background:var(--ink);color:#fff}}
main{{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:12px;padding:12px clamp(10px,1.5vw,20px);min-height:0;max-width:1700px;width:100%;margin:auto}}
.map-card,.panel{{background:white;border:1px solid var(--line);border-radius:16px;box-shadow:0 4px 18px #17243a0a}}
.map-card{{min-height:0;height:100%;display:flex;flex-direction:column;overflow:hidden;padding:9px;background:#1a2e2c}}.map-toolbar{{display:flex;gap:6px;align-items:center;flex-wrap:wrap;width:100%;padding:2px 2px 8px;color:#fff}}.map-toolbar button{{border:1px solid #ffffff55;background:#182b2bcc;color:#fff;border-radius:8px;padding:6px 9px;font-weight:650;font-size:13px}}.map-toolbar button.active{{background:#db3152;border-color:#db3152}}.map-note{{margin-left:auto;font-size:11px;color:#e3e8e3}}
svg{{display:block;width:100%;height:100%;flex:1;min-height:0;background:#334739;border-radius:10px;touch-action:none;cursor:grab}}svg.dragging{{cursor:grabbing}}
.satellite-tile{{pointer-events:none}}.territory{{stroke:#fff;stroke-width:1.55;vector-effect:non-scaling-stroke;cursor:pointer;transition:fill .15s,filter .15s;fill-opacity:.16}}.territory:hover{{filter:brightness(1.14);stroke-width:2.6}}.territory.selected{{fill:#ed405a;fill-opacity:.32;stroke:#fff;stroke-width:3}}
.label{{font:600 13px system-ui,sans-serif;text-anchor:middle;dominant-baseline:middle;fill:#fff;paint-order:stroke;stroke:#13231d;stroke-width:4px;stroke-linejoin:round;pointer-events:none}}
.lot{{fill:#d7e8bb22;stroke:#f2f7e9aa;stroke-width:.7;vector-effect:non-scaling-stroke;cursor:pointer}}.lot:hover,.lot.selected{{fill:#f4bdc877;stroke:#fff;stroke-width:1.8}}.lot.owned{{fill:#44d58a77;stroke:#c8ffe0;stroke-width:1.5}}.lot.owned.selected{{fill:#27c875aa;stroke:#fff;stroke-width:2}}.lot.npc-occupied{{fill:#f3a75c44;stroke:#ffc98a;stroke-width:1.1;cursor:pointer}}.npc-access{{fill:none;stroke:#e6c982;stroke-width:2;stroke-dasharray:3 2;opacity:.92;pointer-events:none;vector-effect:non-scaling-stroke}}.npc-village-icon{{pointer-events:none;filter:drop-shadow(0 1px 2px #17243a99)}}.npc-village-ground{{fill:#4b9b69;stroke:#fff4cf;stroke-width:1;vector-effect:non-scaling-stroke}}.npc-village-house{{fill:#f4d28c;stroke:#503a29;stroke-width:1;vector-effect:non-scaling-stroke}}.npc-village-roof{{fill:#a84e38;stroke:#503a29;stroke-width:.8;vector-effect:non-scaling-stroke}}.player-villager{{fill:#8ee6ff;stroke:#102833;stroke-width:1.2;vector-effect:non-scaling-stroke}}.villager-label{{font:600 10px system-ui,sans-serif;fill:#fff;paint-order:stroke;stroke:#18291f;stroke-width:3px;pointer-events:none}}
.road-casing,.road{{fill:none;stroke-linecap:round;stroke-linejoin:round;pointer-events:none;vector-effect:non-scaling-stroke}}.road-casing{{stroke:#26302d;stroke-width:var(--casing-width,3px);opacity:.82}}.road{{stroke:#ead8a8;stroke-width:var(--road-width,1px);opacity:.92}}.road-primary,.road-trunk{{--casing-width:7px;--road-width:3px}}.road-secondary{{--casing-width:5.5px;--road-width:2px}}.road-tertiary{{--casing-width:4px;--road-width:1.5px}}.road-residential,.road-unclassified,.road-living_street{{--casing-width:2.8px;--road-width:1px}}.road-service,.road-track{{--casing-width:1.8px;--road-width:.7px;opacity:.72}}
.lot-interior .ground{{fill:#91aa68}}.lot-interior .horizon{{fill:#829b6b}}.lot-interior .plot-boundary{{fill:#b7ce86;stroke:#f4f3d9;stroke-width:3}}.lot-interior .lot-fence{{fill:none;stroke:#805a39;stroke-width:4;stroke-dasharray:8 5}}.lot-interior .lot-road{{fill:#454943}}.lot-interior .road-edge{{fill:#dbd0aa}}.lot-interior .road-label{{font:700 13px system-ui,sans-serif;fill:#fff;letter-spacing:1px}}.lot-interior .lot-label{{font:700 15px system-ui,sans-serif;fill:#17243a}}.lot-interior .scene-tree{{fill:#36754d;stroke:#204c37;stroke-width:2}}.lot-interior .scene-building{{stroke:#44362a;stroke-width:2}}.lot-interior .scene-window{{fill:#d7f0ff}}.lot-interior .scene-villager{{fill:#e9a23b;stroke:#3d3426;stroke-width:2}}.lot-interior .scale-bar{{stroke:#17243a;stroke-width:3}}
.panel{{padding:12px;min-height:0;display:flex;flex-direction:column;overflow:hidden}}.panel-summary{{flex:none;padding:0 2px 8px;border-bottom:1px solid var(--line)}}.summary-label,.eyebrow{{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:750;margin:3px 0 5px}}.clock{{display:block;color:var(--muted);font-size:12px;margin-bottom:3px}}.panel-tabs{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:4px;padding:8px 0 2px;flex:none}}.panel-tab{{border:1px solid var(--line);background:#fff;border-radius:7px;padding:7px 3px;color:var(--ink);font-size:12px;font-weight:650}}.panel-tab.active{{background:var(--ink);border-color:var(--ink);color:white}}.panel-page{{display:none;min-height:0;overflow:auto;padding:3px 2px 8px;scrollbar-width:thin}}.panel-page.active{{display:block}}.starter-guide{{background:#e8f4eb;border-color:#c3dfca;color:#284f34}}
h2{{font-size:21px;margin:2px 0 6px}}.muted{{color:var(--muted)}}.money{{font-weight:750;font-size:19px}}.stats{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}}.stat{{padding:10px;border-radius:10px;background:#f5f7f7}}.stat small{{display:block;color:var(--muted)}}.stat strong{{font-size:15px}}
input,select{{font:inherit;border:1px solid #cbd4db;border-radius:9px;padding:9px;width:100%;background:#fff;color:var(--ink)}}button{{font:inherit;cursor:pointer}}.action{{border:0;border-radius:9px;background:var(--ink);color:#fff;padding:10px 12px;font-weight:650;width:100%;margin-top:7px}}.action.secondary{{background:#e8edf1;color:var(--ink)}}.inline{{display:grid;grid-template-columns:1fr auto;gap:7px;align-items:end}}.bank{{padding:10px 0;border-top:1px solid var(--line)}}.bank-title{{display:flex;justify-content:space-between;font-weight:700;margin-bottom:5px}}.bank-title small{{font-weight:500;color:var(--muted)}}.barangay-list{{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px}}.barangay{{border:1px solid var(--line);background:#fff;border-radius:8px;padding:7px;text-align:left;color:var(--ink)}}.barangay:hover,.barangay.selected{{border-color:var(--accent);background:#fff2f4}}
 .notice{{padding:10px;background:#fff7e2;border:1px solid #f1dfab;border-radius:10px;color:#604c1d;font-size:12px;margin:10px 0}}.notice.dark{{background:#fff8e6eF;border-color:#f1dfab;color:#604c1d;margin:0 2px 7px}}.status{{font-size:12px;min-height:17px;margin:4px 0;color:#3b6654;flex:none}}.section{{padding-top:10px;border-top:1px solid var(--line);margin-top:10px}}.loan-row{{font-size:12px;color:var(--muted);padding:4px 0}}.building-card{{border:1px solid var(--line);border-radius:10px;padding:7px;margin:6px 0}}.building-card strong{{display:block}}.building-card small{{color:var(--muted);font-size:11px}}.resource-row{{display:flex;justify-content:space-between;margin:5px 0;font-size:13px}}.progress{{height:8px;background:#e8edf1;border-radius:10px;overflow:hidden;margin:6px 0}}.progress span{{height:100%;display:block;background:#db3152}}.action:disabled{{opacity:.55;cursor:not-allowed}}footer{{padding:4px 12px;color:var(--muted);font-size:10px;line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
@media(max-width:980px){{main{{grid-template-columns:minmax(0,1fr) 330px;gap:8px;padding:8px}}.panel{{padding:9px}}.stats{{gap:6px;margin:7px 0}}.stat{{padding:7px}}.action{{padding:8px 9px}}.map-note{{width:100%;margin-left:0}}}}
@media(max-height:760px){{header{{min-height:56px;padding-top:6px;padding-bottom:6px}}main{{padding-top:7px;padding-bottom:7px}}.panel{{padding:8px}}.panel-summary{{padding-bottom:5px}}.panel-tabs{{padding-top:5px}}.panel-page{{padding-top:1px}}.notice{{padding:7px;margin:6px 0}}.building-card{{padding:5px;margin:4px 0}}.action{{margin-top:5px;padding:7px 9px}}.stats{{margin:6px 0}}}}
@media(max-width:760px){{header{{min-height:58px;padding:6px 10px}}header p{{display:none}}.mobile-switch{{display:flex;flex:none}}main{{display:block;position:relative;padding:6px}}.map-card,.panel{{position:absolute;inset:6px;width:auto;height:auto}}.panel{{display:none}}body.show-panel .map-card{{display:none}}body.show-panel .panel{{display:flex}}.map-toolbar{{gap:4px;padding-bottom:5px}}.map-toolbar button{{padding:5px 6px;font-size:11px}}.map-note{{font-size:10px}}footer{{font-size:9px}}}}
</style></head>
<body><header><div class="brand"><h1>Bustos, Bulacan · Village Strategy</h1><p>Build your village while neighboring NPC settlements grow in real time.</p></div>
  <div class="mobile-switch" role="tablist" aria-label="Map or game sections">
    <button class="active" type="button" data-mobile-screen="map" aria-selected="true">Map</button>
    <button type="button" data-mobile-screen="panel" aria-selected="false">Game sections</button>
  </div>
</header>
<main>
<section class="map-card" aria-label="Interactive barangay map">
  <div class="map-toolbar">
    <button id="satelliteMode" class="active" type="button" aria-pressed="true">Satellite</button>
    <button id="territoryMode" type="button" aria-pressed="false">Region map</button>
    <button id="lotMode" type="button" aria-pressed="true">Village view</button>
    <button id="backToVillage" type="button" style="display:none">Back to village</button>
    <button id="roadsMode" class="active" type="button" aria-pressed="true">Roads on</button>
    <button id="zoomIn" type="button" aria-label="Zoom in">+</button>
    <button id="zoomOut" type="button" aria-label="Zoom out">−</button>
    <button id="resetView" type="button">Reset view</button>
    <span class="map-note">NPC village icons · every plot links to a mapped road · single-road plots are larger</span>
  </div>
  <div class="notice dark" id="gameGuide">Select a plot to inspect it. NPC villages grow independently. Every game plot has an access link to the nearest mapped road.</div>
  <svg id="gameMap" viewBox="0 0 {VIEW_WIDTH} {VIEW_HEIGHT}" role="img" aria-label="Living village strategy map">
    <g id="satelliteLayer">{satellite_script}</g>
    <g id="territoryLayer">{''.join(svg_elements)}</g>
    <g id="labelLayer">{''.join(label_elements)}</g>
    <defs>
      <clipPath id="barangayClip" clipPathUnits="userSpaceOnUse"><path id="clipPath"/></clipPath>
      <clipPath id="mapBoundsClip"><rect x="0" y="0" width="{VIEW_WIDTH}" height="{VIEW_HEIGHT}"/></clipPath>
    </defs>
    <g id="roadLayer" clip-path="url(#mapBoundsClip)">{road_script}</g>
    <g id="lotAccessLayer"></g>
    <g id="lotLayer" clip-path="url(#barangayClip)"></g>
    <g id="npcVillageLayer"></g><g id="buildingLayer"></g>
    <g id="lotInteriorLayer" class="lot-interior" style="display:none"></g>
  </svg>
</section>
<aside class="panel">
  <div class="panel-summary">
    <div class="summary-label">Village treasury · local time</div>
    <time id="gameClock" class="clock">Loading local date and time…</time>
    <div class="money" id="cash">₱1,500,000</div>
    <div class="muted" id="debt">Loans: ₱0</div>
  </div>
  <nav class="panel-tabs" role="tablist" aria-label="Game sections">
    <button class="panel-tab active" type="button" role="tab" data-panel-target="village" aria-selected="true">Village</button>
    <button class="panel-tab" type="button" role="tab" data-panel-target="land" aria-selected="false">Land</button>
    <button class="panel-tab" type="button" role="tab" data-panel-target="build" aria-selected="false">Build</button>
    <button class="panel-tab" type="button" role="tab" data-panel-target="finance" aria-selected="false">Finance</button>
    <button class="panel-tab" type="button" role="tab" data-panel-target="barangays" aria-selected="false">Barangays</button>
  </nav>
  <div class="status" id="status" role="status" aria-live="polite"></div>
  <section class="panel-page active" role="tabpanel" data-panel-page="village">
    <div class="stats">
      <div class="stat"><small>Village level</small><strong id="level">Level 1</strong></div>
      <div class="stat"><small>Credit available</small><strong id="credit">₱1,500,000</strong></div>
      <div class="stat"><small>Villagers</small><strong id="population">0</strong></div>
      <div class="stat"><small>Experience</small><strong id="experience">0 XP</strong></div>
    </div>
    <div class="progress" aria-label="Experience to next level"><span id="xpProgress" style="width:0%"></span></div>
    <div class="resource-row"><span>🪵 Wood</span><strong id="wood">100</strong><span>🌾 Food</span><strong id="food">100</strong></div>
    <div class="notice">Production and interest update automatically. NPC villages earn resources and upgrade at local midnight.</div>
    <div class="notice starter-guide" id="starterTip">START HERE · Your starter house and farm are ready. Select an owned plot in the Build section, choose a building, then build.</div>
  </section>
  <section class="panel-page" role="tabpanel" data-panel-page="land" hidden>
    <div class="eyebrow">Selected barangay</div><h2 id="selectedName">Select a territory</h2>
    <div class="stats"><div class="stat"><small>Total boundary area</small><strong id="totalArea">—</strong></div><div class="stat"><small>Your land</small><strong id="ownedArea">0 sqm</strong></div></div>
    <div class="inline"><label class="muted" for="price">Game price / sqm</label><input id="price" type="number" min="1" step="100" aria-label="Game price per square metre in pesos"></div>
    <div class="inline" style="margin-top:8px"><label class="muted" for="buySqm">Game land area (sqm)</label><input id="buySqm" type="number" min="1" step="50" value="250" aria-label="Game land area to purchase in square metres"></div>
    <button class="action" id="buyLand" type="button">Buy next plot</button>
    <div class="notice" id="npcSummary"></div>
  </section>
  <section class="panel-page" role="tabpanel" data-panel-page="build" hidden>
    <div class="eyebrow">Build on owned land</div>
    <div class="muted" id="lotSelection">Choose a barangay and a game plot on the map.</div>
    <div class="building-card"><strong>🏠 House · +4 villagers</strong><small>₱100,000 · 30 wood · 100 sqm</small><button class="action build" data-building="house" type="button">Build house</button></div>
    <div class="building-card"><strong>🌾 Farm · food +15/day</strong><small>₱180,000 · 20 wood · 250 sqm</small><button class="action build" data-building="farm" type="button">Build farm</button></div>
    <div class="building-card"><strong>🛒 Market · income +₱12,000/day</strong><small>₱260,000 · 35 wood · 150 sqm</small><button class="action build" data-building="market" type="button">Build market</button></div>
    <div class="building-card"><strong>🪓 Lumber yard · wood +20/day</strong><small>₱150,000 · 25 wood · 200 sqm</small><button class="action build" data-building="lumber" type="button">Build lumber yard</button></div>
  </section>
  <section class="panel-page" role="tabpanel" data-panel-page="finance" hidden>
    <div class="eyebrow">Banks · today's promo</div>
    <label class="muted" for="bankSelect">Choose a bank</label>
    <select id="bankSelect" aria-label="Bank for a new loan">
      <option value="0">BPI</option><option value="1">BDO</option><option value="2">Metrobank</option><option value="3">LandBank</option><option value="4">PNB</option>
    </select>
    <div class="loan-row" id="bankOffer"></div>
    <div class="inline"><label class="muted" for="loanAmount">Loan amount (PHP)</label><input id="loanAmount" type="number" min="1" step="10000" value="100000"></div>
    <button class="action" id="borrowLoan" type="button">Borrow</button>
    <div class="section"><div class="eyebrow">Your loans</div><div id="loanList" class="muted">No loans</div>
    <label class="muted" for="repay" style="display:block;margin-top:8px">Repayment (PHP)</label><input id="repay" type="number" min="1" step="1000" placeholder="Amount to repay">
    <button class="action secondary" id="repayLoan">Repay loans</button>
    </div>
  </section>
  <section class="panel-page" role="tabpanel" data-panel-page="barangays" hidden>
    <div class="eyebrow">Barangays · 14</div><div class="barangay-list">{''.join(sidebar_buttons)}</div>
  </section>
</aside></main>
<footer>© OpenStreetMap contributors, ODbL · Satellite imagery: Esri · NPC villages and plots are illustrative, not surveys or real residents · Progress is saved locally.</footer>
<script>
const barangays={data_script};
const banks=[
  {{name:'BPI',baseApr:.085}},{{name:'BDO',baseApr:.09}},
  {{name:'Metrobank',baseApr:.0925}},{{name:'LandBank',baseApr:.08}},
  {{name:'PNB',baseApr:.09}}
];
const buildingTypes={{
  house:{{name:'House',cost:100000,wood:30,land:100,population:4,symbol:'H'}},
  farm:{{name:'Farm',cost:180000,wood:20,land:250,food:15,symbol:'F'}},
  market:{{name:'Market',cost:260000,wood:35,land:150,income:12000,symbol:'M'}},
  lumber:{{name:'Lumber yard',cost:150000,wood:25,land:200,woodProduction:20,symbol:'L'}}
}};
const levelThresholds=[0,100,250,450,700];
const creditLimits=[1500000,3000000,5000000,8000000,12000000];
const starterBarangay='Bonga Mayor';
const starterPlots=[55,56,65,66];
const storageKey='bustos-land-economy-v1';
const money=new Intl.NumberFormat('en-PH',{{style:'currency',currency:'PHP',maximumFractionDigits:0}});
const number=new Intl.NumberFormat('en-PH',{{maximumFractionDigits:0}});
function localCalendarDay(date=new Date()){{return Math.floor(Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())/86400000);}}
function makeNpcVillage(barangay,plot,index){{return {{id:index+1,name:barangay+' NPC Village '+(index+1),plot,level:1,population:8,treasury:10000,wood:8,food:20,buildings:1,upgrades:0}};}}
function seedNpcVillages(){{return Object.fromEntries(barangays.map(item=>[item.name,item.npcPlots.slice(0,5).map((plot,index)=>makeNpcVillage(item.name,plot,index))]));}}
const newGame=()=>({{cash:1500000,holdings:{{[starterBarangay]:1000}},ownedPlots:{{[starterBarangay]:starterPlots}},plotAreas:{{[starterBarangay]:{{55:250,56:250,65:250,66:250}}}},loans:[],prices:{{}},npcVillages:seedNpcVillages(),lastProductionDay:localCalendarDay(),lastInterestAt:Date.now(),xp:0,wood:100,food:100,buildings:[{{barangay:starterBarangay,lot:55,kind:'house'}},{{barangay:starterBarangay,lot:56,kind:'farm'}}],starterKitReceived:true,lastBarangay:starterBarangay}});
let state;
try{{state=JSON.parse(localStorage.getItem(storageKey))||newGame();}}
catch(error){{state=newGame();}}
if(!Number.isFinite(state.cash))state.cash=1500000;
if(!state.holdings)state.holdings={{}};
if(!state.ownedPlots){{
  state.ownedPlots={{}};
  Object.keys(state.holdings).forEach(name=>{{if(state.holdings[name]>0)state.ownedPlots[name]=[1];}});
}}
if(!state.plotAreas)state.plotAreas={{}};
if(!Array.isArray(state.loans))state.loans=[];
if(!state.prices)state.prices={{}};
if(!Number.isFinite(state.xp))state.xp=0;
if(!Number.isFinite(state.wood))state.wood=100;
if(!Number.isFinite(state.food))state.food=100;
if(!Array.isArray(state.buildings))state.buildings=[];
if(!state.starterKitReceived){{
  state.cash=Math.max(1500000,state.cash);
  state.holdings[starterBarangay]=Math.max(1000,Number(state.holdings[starterBarangay])||0);
  state.ownedPlots[starterBarangay]=Array.from(new Set([...(state.ownedPlots[starterBarangay]||[]),...starterPlots]));
  if(state.buildings.length===0)state.buildings=[
    {{barangay:starterBarangay,lot:55,kind:'house'}},
    {{barangay:starterBarangay,lot:56,kind:'farm'}}
  ];
  state.starterKitReceived=true;
}}
if(!Number.isFinite(state.lastProductionDay))state.lastProductionDay=localCalendarDay();
if(!Number.isFinite(state.lastInterestAt))state.lastInterestAt=Date.now();
if(!state.npcVillages||typeof state.npcVillages!=='object')state.npcVillages={{}};
barangays.forEach(item=>{{
  const name=item.name;
  const villages=Array.isArray(state.npcVillages[name])?state.npcVillages[name].filter(village=>village&&typeof village==='object'):[];
  const usedPlots=new Set([
    ...(state.ownedPlots[name]||[]).map(Number),
    ...state.buildings.filter(building=>building.barangay===name).map(building=>Number(building.lot))
  ]);
  const normalized=[];
  villages.slice(0,5).forEach((village,index)=>{{
    const plot=Number(village.plot);
    if(!Number.isInteger(plot)||plot<1||plot>100||usedPlots.has(plot))return;
    usedPlots.add(plot);
    normalized.push({{
      ...makeNpcVillage(name,plot,index),...village,plot,
      level:Math.max(1,Number(village.level)||1),
      population:Math.max(1,Number(village.population)||8),
      treasury:Math.max(0,Number(village.treasury)||0),
      wood:Math.max(0,Number(village.wood)||0),
      food:Math.max(0,Number(village.food)||0),
      buildings:Math.max(1,Number(village.buildings)||1),
      upgrades:Math.max(0,Number(village.upgrades)||0)
    }});
  }});
  [...item.npcPlots,...Array.from({{length:100}},(_,index)=>index+1)].forEach(plot=>{{
    if(normalized.length>=5||usedPlots.has(plot))return;
    usedPlots.add(plot);normalized.push(makeNpcVillage(name,plot,normalized.length));
  }});
  state.npcVillages[name]=normalized;
}});
Object.entries(state.ownedPlots).forEach(([name,plots])=>{{
  state.plotAreas[name]||={{}};
  const missing=plots.filter(lot=>!Number.isFinite(Number(state.plotAreas[name][lot])));
  const remaining=Math.max(0,(Number(state.holdings[name])||0)-Object.values(state.plotAreas[name]).reduce((sum,area)=>sum+(Number(area)||0),0));
  missing.forEach((lot,index)=>{{
    state.plotAreas[name][lot]=Math.floor(remaining/missing.length)+(index<remaining%missing.length?1:0);
  }});
}});
function save(){{localStorage.setItem(storageKey,JSON.stringify(state));}}
function simulateNpcDays(days,firstDay){{
  Object.values(state.npcVillages).forEach(villages=>villages.forEach(village=>{{
    for(let offset=0;offset<days;offset++){{
      const currentDay=firstDay+offset+1;
      village.treasury+=6000+village.level*1200;
      village.wood+=3+Math.floor(village.level/2);
      village.food=Math.max(0,village.food+4+village.level-Math.ceil(village.population/20));
      if(currentDay%3===0&&village.food>=2){{village.food-=2;village.population+=1;}}
      const upgradeCost=20000*village.level,woodCost=8+village.level*2;
      if(village.level<20&&village.treasury>=upgradeCost&&village.wood>=woodCost){{
        village.treasury-=upgradeCost;village.wood-=woodCost;village.level++;village.upgrades++;
        village.buildings++;village.population+=2;
      }}
    }}
  }}));
}}
function advanceRealTime(now=Date.now()){{
  const currentDay=localCalendarDay(new Date(now)),productionDays=Math.max(0,currentDay-state.lastProductionDay);
  const elapsed=Math.max(0,now-state.lastInterestAt);
  if(elapsed>=60000||productionDays>0){{
    const days=elapsed/86400000;
    state.loans.forEach(loan=>{{loan.balance*=Math.pow(1+loan.apr/365,days);}});
    state.lastInterestAt=now;
  }}
  if(productionDays>0){{
    const farms=state.buildings.filter(building=>building.kind==='farm').length;
    const markets=state.buildings.filter(building=>building.kind==='market').length;
    const lumberYards=state.buildings.filter(building=>building.kind==='lumber').length;
    const villagers=populationTotal();
    state.cash+=markets*buildingTypes.market.income*productionDays;
    state.food=Math.max(0,state.food+(farms*buildingTypes.farm.food-villagers)*productionDays);
    state.wood+=lumberYards*buildingTypes.lumber.woodProduction*productionDays;
    simulateNpcDays(productionDays,state.lastProductionDay);
    state.lastProductionDay=currentDay;
    setStatus('Automatic real-time update: production and NPC village upgrades advanced '+productionDays+' day'+(productionDays===1?'':'s')+'.');
  }}
  if(elapsed>=60000||productionDays>0)save();
  return productionDays;
}}
advanceRealTime();
let selected=state.lastBarangay||starterBarangay;
if(!barangays.some(barangay=>barangay.name===selected))selected=starterBarangay;
let selectedLot=(state.ownedPlots[selected]||[]).find(lot=>!state.buildings.some(building=>building.barangay===selected&&Number(building.lot)===Number(lot)))||(state.ownedPlots[selected]||[])[0]||null;
let activeMode='lots';
let viewMode='village';
let roadsVisible=true;
const gameMap=document.getElementById('gameMap');
const defaultViewBox=[0,0,{VIEW_WIDTH},{VIEW_HEIGHT}];
function villageLevel(){{
  let level=1;
  for(let index=1;index<levelThresholds.length;index++)if(state.xp>=levelThresholds[index])level=index+1;
  return Math.min(level,creditLimits.length);
}}
function creditLimit(){{return creditLimits[villageLevel()-1];}}
function debtTotal(){{return state.loans.reduce((sum,loan)=>sum+loan.balance,0);}}
function populationTotal(){{return state.buildings.reduce((sum,building)=>sum+(building.kind==='house'?buildingTypes.house.population:0),0);}}
function usedLand(name){{return state.buildings.filter(building=>building.barangay===name).reduce((sum,building)=>sum+buildingTypes[building.kind].land,0);}}
function ownsPlot(name,lot){{return (state.ownedPlots[name]||[]).some(owned=>Number(owned)===Number(lot));}}
function plotArea(name,lot){{return Number(state.plotAreas[name]?.[lot])||0;}}
function npcVillageForPlot(name,lot){{return (state.npcVillages[name]||[]).find(village=>Number(village.plot)===Number(lot));}}
function roadFrontages(name,lot){{return Number(barangays.find(item=>item.name===name)?.lotRoadAccess?.[Number(lot)-1]?.frontages)||1;}}
function awardExperience(points){{state.xp+=points;}}
function promoRate(bank,index){{
  const seed=Math.abs(Math.sin((localCalendarDay()+1)*(index+3)*12.9898)*43758.5453)%1;
  const discount=.002+seed*.008;
  return {{apr:Math.max(.04,bank.baseApr-discount),discount}};
}}
function updateEconomy(){{
  advanceRealTime();
  document.getElementById('gameClock').textContent=new Intl.DateTimeFormat(undefined,{{dateStyle:'medium',timeStyle:'medium'}}).format(new Date());
  document.getElementById('cash').textContent=money.format(state.cash);
  const totalDebt=debtTotal(),level=villageLevel(),limit=creditLimit();
  document.getElementById('debt').textContent='Loans: '+money.format(totalDebt)+' · Level '+level+' borrowing limit: '+money.format(limit);
  document.getElementById('credit').textContent=money.format(Math.max(0,limit-totalDebt));
  document.getElementById('level').textContent='Level '+level;
  document.getElementById('population').textContent=number.format(populationTotal());
  document.getElementById('experience').textContent=number.format(state.xp)+' XP';
  document.getElementById('wood').textContent=number.format(state.wood);
  document.getElementById('food').textContent=number.format(state.food);
  const nextThreshold=levelThresholds[level]||levelThresholds[levelThresholds.length-1];
  const previousThreshold=levelThresholds[level-1]||0;
  document.getElementById('xpProgress').style.width=(level>=levelThresholds.length?100:Math.min(100,(state.xp-previousThreshold)/(nextThreshold-previousThreshold)*100))+'%';
  document.getElementById('loanList').innerHTML=state.loans.length
    ?state.loans.map(loan=>'<div class="loan-row">'+loan.bank+' · '+(loan.apr*100).toFixed(2)+'% APR · '+money.format(loan.balance)+'</div>').join('')
    :'No loans';
  const bankIndex=Number(document.getElementById('bankSelect').value)||0;
  const offer=promoRate(banks[bankIndex],bankIndex),available=Math.max(0,limit-totalDebt);
  document.getElementById('bankOffer').textContent=(offer.apr*100).toFixed(2)+'% APR · today’s promo '+(offer.discount*100).toFixed(2)+' percentage points · '+money.format(available)+' credit available.';
  document.getElementById('loanAmount').max=available;
  document.getElementById('loanAmount').disabled=available===0;
  document.getElementById('borrowLoan').disabled=available===0;
  if(selected)updateBarangayPanel(selected);
  renderMapLayers();
}}
function updateBarangayPanel(name){{
  const item=barangays.find(b=>b.name===name);
  if(!item)return;
  const owned=state.holdings[name]||0;
  const price=Number(state.prices[name]??item.pricePerSqm);
  document.getElementById('selectedName').textContent=name;
  document.getElementById('totalArea').textContent=number.format(item.areaSqm)+' sqm';
  document.getElementById('ownedArea').textContent=number.format(owned)+' sqm';
  document.getElementById('price').value=price;
  document.querySelectorAll('.territory,.barangay').forEach(element=>element.classList.toggle('selected',element.dataset.name===name));
  const npcVillages=state.npcVillages[name]||[];
  const npc=selectedLot&&npcVillageForPlot(name,selectedLot);
  document.getElementById('lotSelection').textContent=selectedLot
    ?npc
      ?npc.name+' · Level '+npc.level+' · NPC-owned plot; village upgrades automatically.'
      :'Game plot '+String(selectedLot).padStart(2,'0')+' · '+(ownsPlot(name,selectedLot)?number.format(plotArea(name,selectedLot))+' sqm owned':'not owned')+' · '+roadFrontages(name,selectedLot)+' nearby mapped road option'+(roadFrontages(name,selectedLot)===1?'':'s')+' · '+(state.buildings.some(building=>building.barangay===name&&Number(building.lot)===Number(selectedLot))?'already built':'ready to build')+'.'
    :'No owned empty plot. Buy the next plot to build here.';
  const npcPopulation=npcVillages.reduce((sum,village)=>sum+village.population,0);
  document.getElementById('npcSummary').textContent=npcVillages.length+' / 5 autonomous NPC villages · '+number.format(npcPopulation)+' NPC villagers · their economies and upgrades run independently.';
  const selectedBuilding=state.buildings.some(building=>building.barangay===name&&Number(building.lot)===Number(selectedLot));
  document.querySelectorAll('.build').forEach(button=>{{button.disabled=!selectedLot||!ownsPlot(name,selectedLot)||Boolean(npc)||selectedBuilding;}});
}}
function showBarangay(name){{
  selected=name;
  viewMode='village';
  state.lastBarangay=name;
  selectedLot=(state.ownedPlots[name]||[]).find(lot=>!state.buildings.some(building=>building.barangay===name&&Number(building.lot)===Number(lot)))||(state.ownedPlots[name]||[])[0]||null;
  save();
  updateBarangayPanel(name);
  if(activeMode==='lots')zoomToSelectedBarangay();
  renderMapLayers();
}}
function zoomToSelectedBarangay(){{
  const boundary=Array.from(document.querySelectorAll('.territory')).find(path=>path.dataset.name===selected);
  if(!boundary)return;
  const bounds=boundary.getBBox(),padding=Math.max(bounds.width,bounds.height)*.06;
  gameMap.setAttribute('viewBox',[bounds.x-padding,bounds.y-padding,bounds.width+padding*2,bounds.height+padding*2].join(' '));
}}
function addSvgElement(parent,tag,attributes={{}},label=''){{
  const element=document.createElementNS('http://www.w3.org/2000/svg',tag);
  Object.entries(attributes).forEach(([name,value])=>element.setAttribute(name,value));
  if(label)element.textContent=label;
  parent.appendChild(element);
  return element;
}}
function drawNpcVillageIcon(layer,village,x,y,cellWidth,cellHeight){{
  const group=addSvgElement(layer,'g',{{class:'npc-village-icon'}});
  const width=Math.max(5,Math.min(cellWidth,cellHeight)*.7),height=width*.76;
  const baseX=x-width/2,baseY=y-height/2;
  addSvgElement(group,'rect',{{x:baseX,y:baseY+height*.48,width,height:height*.48,rx:1.5,class:'npc-village-ground'}});
  const houseCount=Math.min(5,1+Math.floor((village.level-1)/2));
  for(let index=0;index<houseCount;index++){{
    const columns=Math.min(3,houseCount),row=Math.floor(index/3),column=index%3;
    const houseWidth=width/(columns+1.4),houseHeight=height*.3;
    const houseX=baseX+width*.08+column*(houseWidth+width*.035);
    const houseY=baseY+height*.46-houseHeight-row*height*.25;
    addSvgElement(group,'rect',{{x:houseX,y:houseY,width:houseWidth,height:houseHeight,class:'npc-village-house'}});
    addSvgElement(group,'path',{{d:`M${{houseX-width*.035}} ${{houseY}} L${{houseX+houseWidth/2}} ${{houseY-houseHeight*.42}} L${{houseX+houseWidth+width*.035}} ${{houseY}} Z`,class:'npc-village-roof'}});
  }}
  const title=addSvgElement(group,'title',{{}},village.name+' · Level '+village.level+' · '+village.population+' villagers · '+village.buildings+' buildings · upgrades automatically');
  group.appendChild(title);
}}
function renderLotInterior(){{
  const layer=document.getElementById('lotInteriorLayer');
  layer.replaceChildren();
  const npc=npcVillageForPlot(selected,selectedLot);
  const area=plotArea(selected,selectedLot)||(npc?500:Number(document.getElementById('buySqm').value)||250);
  const side=Math.max(48,Math.sqrt(area)*4.5);
  const sceneWidth=Math.max(600,side+180),left=(sceneWidth-side)/2,top=72,bottom=top+side;
  const roadY=bottom+48,sceneHeight=Math.max(420,roadY+90);
  const centerX=sceneWidth/2,groundY=sceneHeight*.42;
  const owned=ownsPlot(selected,selectedLot)||Boolean(npc);
  const building=state.buildings.find(item=>item.barangay===selected&&Number(item.lot)===Number(selectedLot));
  addSvgElement(layer,'rect',{{x:0,y:0,width:sceneWidth,height:sceneHeight,fill:'#b9d1db'}});
  addSvgElement(layer,'circle',{{cx:sceneWidth-80,cy:60,r:30,fill:'#ffe29a'}});
  addSvgElement(layer,'path',{{d:`M0 ${{groundY}} Q${{sceneWidth*.2}} ${{groundY-54}} ${{sceneWidth*.4}} ${{groundY}} T${{sceneWidth*.8}} ${{groundY-18}} T${{sceneWidth}} ${{groundY}} V${{sceneHeight}} H0Z`,fill:'#88aa70'}});
  addSvgElement(layer,'rect',{{x:0,y:groundY,width:sceneWidth,height:sceneHeight-groundY,fill:'#93aa69'}});
  addSvgElement(layer,'rect',{{x:left,y:top,width:side,height:side,rx:4,fill:owned?'#b9ce82':'#c6c8a0',stroke:'#fff8df','stroke-width':3}});
  addSvgElement(layer,'rect',{{x:left+5,y:top+5,width:Math.max(0,side-10),height:Math.max(0,side-10),fill:'none',stroke:'#806343','stroke-width':2,'stroke-dasharray':'7 5'}});
  addSvgElement(layer,'text',{{x:centerX,y:top-14,'text-anchor':'middle',class:'lot-label'}},
    (npc?'NPC VILLAGE':owned?'OWNED':'PREVIEW')+' · '+number.format(area)+' sqm');
  for(let tree=0;tree<4;tree++){{
    const tx=left+side*(.18+tree*.21),ty=top+side*(tree%2?.28:.68);
    if(tx<left+side-18&&ty<bottom-18){{
      addSvgElement(layer,'circle',{{cx:tx,cy:ty,r:Math.max(3,Math.min(11,side*.09)),class:'scene-tree'}});
    }}
  }}
  if(building){{
    const centerY=top+side*.54,size=Math.max(16,Math.min(54,side*.42));
    addSvgElement(layer,'rect',{{x:centerX-size/2,y:centerY-size*.32,width:size,height:size*.65,fill:building.kind==='farm'?'#9cbb6c':'#d18a58',class:'scene-building'}});
    addSvgElement(layer,'path',{{d:`M${{centerX-size*.65}} ${{centerY-size*.3}} L${{centerX}} ${{centerY-size*.85}} L${{centerX+size*.65}} ${{centerY-size*.3}} Z`,fill:'#a9533c',class:'scene-building'}});
    addSvgElement(layer,'rect',{{x:centerX-size*.11,y:centerY-size*.02,width:size*.22,height:size*.35,fill:'#f2deb0'}});
    addSvgElement(layer,'text',{{x:centerX,y:centerY+size*.56,'text-anchor':'middle',class:'lot-label'}},buildingTypes[building.kind].name);
  }}
  if(npc){{
    drawNpcVillageIcon(layer,npc,centerX,top+side*.48,side*.7,side*.7);
    addSvgElement(layer,'text',{{x:centerX,y:top+side*.79,'text-anchor':'middle',class:'lot-label'}},
      npc.name+' · Level '+npc.level+' · '+npc.population+' villagers');
  }}
  addSvgElement(layer,'path',{{d:`M${{centerX}} ${{bottom}} V${{roadY}}`,fill:'none',stroke:'#c7b581','stroke-width':Math.max(5,Math.min(14,side*.12))}});
  addSvgElement(layer,'rect',{{x:0,y:roadY,width:sceneWidth,height:75,fill:'#454943'}});
  addSvgElement(layer,'path',{{d:`M0 ${{roadY}} H${{sceneWidth}} M0 ${{roadY+15}} H${{sceneWidth}}`,fill:'none',stroke:'#d9c99c','stroke-width':3}});
  addSvgElement(layer,'text',{{x:centerX,y:roadY+52,'text-anchor':'middle',class:'road-label'}},'SHARED ROAD · OUTSIDE YOUR LOT');
  addSvgElement(layer,'text',{{x:22,y:32,class:'lot-label'}},selected+' · Plot '+String(selectedLot).padStart(2,'0'));
  addSvgElement(layer,'text',{{x:22,y:55,class:'lot-label'}},npc
    ?'NPC village · '+npc.upgrades+' upgrades · '+money.format(npc.treasury)+' treasury'
    :'Lot frontage: '+Math.sqrt(area).toFixed(1)+' m · area: '+number.format(area)+' sqm');
  const barWidth=side;
  addSvgElement(layer,'path',{{d:`M22 75 H${{22+barWidth}}`,fill:'none',stroke:'#17243a','stroke-width':3,class:'scale-bar'}});
  addSvgElement(layer,'text',{{x:22,y:102,class:'lot-label'}},npc
    ?'Runs independently and upgrades automatically at local midnight.'
    :'Illustrative scale · parcel size changes with owned area and road access');
  document.getElementById('backToVillage').style.display='';
  gameMap.setAttribute('viewBox','0 0 '+sceneWidth+' '+sceneHeight);
  gameMap.setAttribute('aria-label','Illustrative inside view of '+selected+' plot '+selectedLot);
}}
function renderMapLayers(){{
  const satelliteLayer=document.getElementById('satelliteLayer'),territoryLayer=document.getElementById('territoryLayer'),labelLayer=document.getElementById('labelLayer'),roadLayer=document.getElementById('roadLayer'),interiorLayer=document.getElementById('lotInteriorLayer');
  const backButton=document.getElementById('backToVillage');
  const lotLayer=document.getElementById('lotLayer'),accessLayer=document.getElementById('lotAccessLayer');
  const npcLayer=document.getElementById('npcVillageLayer'),buildingLayer=document.getElementById('buildingLayer');
  lotLayer.replaceChildren();accessLayer.replaceChildren();npcLayer.replaceChildren();buildingLayer.replaceChildren();
  if(viewMode==='lot'){{
    satelliteLayer.style.display='none';territoryLayer.style.display='none';labelLayer.style.display='none';roadLayer.style.display='none';lotLayer.style.display='none';accessLayer.style.display='none';npcLayer.style.display='none';buildingLayer.style.display='none';interiorLayer.style.display='';backButton.style.display='';
    renderLotInterior();
    return;
  }}
  interiorLayer.style.display='none';backButton.style.display='none';
  satelliteLayer.style.display=activeMode==='satellite'||activeMode==='lots'?'':'none';
  territoryLayer.style.display='';labelLayer.style.display='';
  roadLayer.style.display=roadsVisible?'':'none';
  const item=barangays.find(barangay=>barangay.name===selected);
  const lotsVisible=activeMode==='lots'&&item;
  lotLayer.style.display=lotsVisible?'':'none';
  accessLayer.style.display=lotsVisible&&roadsVisible?'':'none';
  npcLayer.style.display=lotsVisible?'':'none';
  buildingLayer.style.display=lotsVisible?'':'none';
  if(!lotsVisible)return;
  const clip=document.getElementById('clipPath');
  const boundary=Array.from(document.querySelectorAll('.territory')).find(path=>path.dataset.name===selected);
  if(!boundary)return;
  clip.setAttribute('d',boundary.getAttribute('d'));
  clip.setAttribute('clip-rule','evenodd');
  const bounds=boundary.getBBox(),cellWidth=bounds.width/10,cellHeight=bounds.height/10;
  const accesses=item.lotRoadAccess||[];
  for(let row=0;row<10;row++)for(let column=0;column<10;column++){{
    const lot=(row*10)+column+1,rect=document.createElementNS('http://www.w3.org/2000/svg','rect');
    const centerX=bounds.x+(column+.5)*cellWidth,centerY=bounds.y+(row+.5)*cellHeight;
    const area=plotArea(selected,lot);
    const access=accesses[lot-1]||{{roadX:centerX,roadY:centerY,frontages:1}};
    const frontages=Math.max(1,Number(access.frontages)||1);
    const accessScale=frontages===1?1.18:Math.max(.7,1.18-.12*(frontages-1));
    const sizeFactor=Math.min(2.5,(area?Math.max(.45,Math.sqrt(area/250)):1)*accessScale);
    const visualWidth=cellWidth*sizeFactor,visualHeight=cellHeight*sizeFactor;
    rect.setAttribute('x',centerX-visualWidth/2);rect.setAttribute('y',centerY-visualHeight/2);
    rect.setAttribute('width',visualWidth);rect.setAttribute('height',visualHeight);
    const ownedPlot=ownsPlot(selected,lot),npc=npcVillageForPlot(selected,lot);
    rect.setAttribute('class','lot'+(ownedPlot?' owned':'')+(npc?' npc-occupied':'')+(selectedLot===lot?' selected':''));
    const title=document.createElementNS('http://www.w3.org/2000/svg','title');
    title.textContent=npc
      ?npc.name+' · Level '+npc.level+' · NPC settlement; upgrades automatically'
      :'Game plot '+String(lot).padStart(2,'0')+' · '+(ownedPlot?number.format(area)+' sqm owned':'select to inspect')+' · '+frontages+' nearby mapped road option'+(frontages===1?'':'s')+' · access link to nearest mapped road';
    rect.appendChild(title);
    rect.dataset.lot=lot;rect.addEventListener('click',event=>{{event.stopPropagation();selectedLot=lot;updateBarangayPanel(selected);openLotView();}});
    lotLayer.appendChild(rect);

    const roadX=Number(access.roadX),roadY=Number(access.roadY),dx=roadX-centerX,dy=roadY-centerY;
    const edgeX=dx===0?Infinity:visualWidth/2/Math.abs(dx),edgeY=dy===0?Infinity:visualHeight/2/Math.abs(dy);
    const edgeFraction=Math.min(1,edgeX,edgeY);
    const link=document.createElementNS('http://www.w3.org/2000/svg','path');
    link.setAttribute('class','npc-access');
    link.setAttribute('d','M'+(centerX+dx*edgeFraction)+' '+(centerY+dy*edgeFraction)+' L'+roadX+' '+roadY);
    accessLayer.appendChild(link);
    if(npc)drawNpcVillageIcon(npcLayer,npc,centerX,centerY,cellWidth,cellHeight);
  }}
  state.buildings.filter(building=>building.barangay===selected).forEach(building=>{{
    const lot=Number(building.lot)-1,row=Math.floor(lot/10),column=lot%10;
    const buildingX=bounds.x+(column+.5)*cellWidth,buildingY=bounds.y+(row+.5)*cellHeight;
    const label=document.createElementNS('http://www.w3.org/2000/svg','text');
    label.setAttribute('x',buildingX);label.setAttribute('y',buildingY);
    label.setAttribute('text-anchor','middle');label.setAttribute('dominant-baseline','middle');label.setAttribute('class','villager-label');
    label.textContent=buildingTypes[building.kind].symbol;
    const title=document.createElementNS('http://www.w3.org/2000/svg','title');title.textContent=buildingTypes[building.kind].name;label.appendChild(title);buildingLayer.appendChild(label);
    if(building.kind==='house')for(let person=0;person<buildingTypes.house.population;person++){{
      const marker=document.createElementNS('http://www.w3.org/2000/svg','circle');
      marker.setAttribute('cx',buildingX+(person-1.5)*5);marker.setAttribute('cy',buildingY+10);marker.setAttribute('r','2.8');marker.setAttribute('class','player-villager');
      const residentTitle=document.createElementNS('http://www.w3.org/2000/svg','title');residentTitle.textContent='Your villager '+(person+1);marker.appendChild(residentTitle);buildingLayer.appendChild(marker);
    }}
  }});
}}
function openLotView(){{
  activeMode='lots';
  viewMode='lot';
  document.getElementById('satelliteMode').classList.remove('active');
  document.getElementById('territoryMode').classList.remove('active');
  document.getElementById('lotMode').classList.add('active');
  document.getElementById('satelliteMode').setAttribute('aria-pressed','false');
  document.getElementById('territoryMode').setAttribute('aria-pressed','false');
  document.getElementById('lotMode').setAttribute('aria-pressed','true');
  setPanelSection('build');
  renderMapLayers();
}}
function returnToVillage(){{
  viewMode='village';
  activeMode='lots';
  zoomToSelectedBarangay();
  gameMap.setAttribute('aria-label','Satellite lot map and NPC villages of '+selected);
  renderMapLayers();
}}
function setMapMode(mode){{
  activeMode=mode;
  viewMode='village';
  const satelliteVisible=mode==='satellite'||mode==='lots';
  document.getElementById('satelliteLayer').style.display=satelliteVisible?'':'none';
  document.getElementById('territoryLayer').style.display='';
  document.getElementById('satelliteMode').classList.toggle('active',mode==='satellite');
  document.getElementById('territoryMode').classList.toggle('active',mode==='territory');
  document.getElementById('lotMode').classList.toggle('active',mode==='lots');
  document.getElementById('satelliteMode').setAttribute('aria-pressed',String(mode==='satellite'));
  document.getElementById('territoryMode').setAttribute('aria-pressed',String(mode==='territory'));
  document.getElementById('lotMode').setAttribute('aria-pressed',String(mode==='lots'));
  gameMap.setAttribute('aria-label',mode==='lots'?'Satellite lot map and NPC villages of '+(selected||'Bustos'):'Satellite map of Bustos barangays');
  if(mode==='lots'&&!selected)showBarangay(barangays[0].name);
  if(mode==='lots')zoomToSelectedBarangay();
  else gameMap.setAttribute('viewBox',defaultViewBox.join(' '));
  renderMapLayers();
}}
function setPanelSection(section){{
  document.querySelectorAll('.panel-tab').forEach(button=>{{
    const active=button.dataset.panelTarget===section;
    button.classList.toggle('active',active);button.setAttribute('aria-selected',String(active));
  }});
  document.querySelectorAll('.panel-page').forEach(page=>{{
    const active=page.dataset.panelPage===section;
    page.classList.toggle('active',active);page.hidden=!active;
  }});
}}
document.querySelectorAll('.panel-tab').forEach(button=>button.addEventListener('click',()=>setPanelSection(button.dataset.panelTarget)));
document.querySelectorAll('.mobile-switch button').forEach(button=>button.addEventListener('click',()=>{{
  const showPanel=button.dataset.mobileScreen==='panel';
  document.body.classList.toggle('show-panel',showPanel);
  document.querySelectorAll('.mobile-switch button').forEach(item=>{{
    const active=item===button;item.classList.toggle('active',active);item.setAttribute('aria-selected',String(active));
  }});
}}));
document.querySelectorAll('.territory').forEach(path=>path.addEventListener('click',()=>showBarangay(path.dataset.name)));
document.querySelectorAll('.barangay').forEach(button=>button.addEventListener('click',()=>showBarangay(button.dataset.name)));
document.getElementById('satelliteMode').addEventListener('click',()=>setMapMode('satellite'));
document.getElementById('territoryMode').addEventListener('click',()=>setMapMode('territory'));
document.getElementById('lotMode').addEventListener('click',()=>setMapMode('lots'));
document.getElementById('backToVillage').addEventListener('click',returnToVillage);
document.getElementById('roadsMode').addEventListener('click',()=>{{
  roadsVisible=!roadsVisible;
  document.getElementById('roadsMode').classList.toggle('active',roadsVisible);
  document.getElementById('roadsMode').textContent=roadsVisible?'Roads on':'Roads off';
  document.getElementById('roadsMode').setAttribute('aria-pressed',String(roadsVisible));
  renderMapLayers();
}});
document.getElementById('zoomIn').addEventListener('click',()=>zoomMap(.8));
document.getElementById('zoomOut').addEventListener('click',()=>zoomMap(1.25));
document.getElementById('resetView').addEventListener('click',()=>{{
  if(viewMode==='lot')returnToVillage();
  else if(activeMode==='lots')zoomToSelectedBarangay();
  else gameMap.setAttribute('viewBox',defaultViewBox.join(' '));
}});
function zoomMap(factor){{
  const [x,y,width,height]=gameMap.getAttribute('viewBox').split(' ').map(Number),newWidth=width*factor,newHeight=height*factor;
  const maximumWidth=viewMode==='lot'?{VIEW_WIDTH*12}:{VIEW_WIDTH*2};
  if(newWidth<{VIEW_WIDTH/30}||newWidth>maximumWidth)return;
  gameMap.setAttribute('viewBox',[x+(width-newWidth)/2,y+(height-newHeight)/2,newWidth,newHeight].join(' '));
}}
let panStart=null;
gameMap.addEventListener('pointerdown',event=>{{
  if(event.target.closest('.territory,.lot'))return;
  const [x,y,width,height]=gameMap.getAttribute('viewBox').split(' ').map(Number);
  panStart={{clientX:event.clientX,clientY:event.clientY,x,y,width,height}};
  gameMap.setPointerCapture(event.pointerId);
  gameMap.classList.add('dragging');
}});
gameMap.addEventListener('pointermove',event=>{{
  if(!panStart)return;
  const rect=gameMap.getBoundingClientRect();
  const dx=(event.clientX-panStart.clientX)*panStart.width/rect.width;
  const dy=(event.clientY-panStart.clientY)*panStart.height/rect.height;
  gameMap.setAttribute('viewBox',[panStart.x-dx,panStart.y-dy,panStart.width,panStart.height].join(' '));
}});
function endPan(){{panStart=null;gameMap.classList.remove('dragging');}}
gameMap.addEventListener('pointerup',endPan);
gameMap.addEventListener('pointercancel',endPan);
gameMap.addEventListener('wheel',event=>{{
  event.preventDefault();
  zoomMap(event.deltaY<0?.85:1.18);
}},{{passive:false}});
document.getElementById('bankSelect').addEventListener('change',updateEconomy);
document.getElementById('borrowLoan').addEventListener('click',()=>{{
  const index=Number(document.getElementById('bankSelect').value)||0;
  const bank=banks[index],amount=Number(document.getElementById('loanAmount').value);
  const available=Math.max(0,creditLimit()-debtTotal());
  if(!Number.isFinite(amount)||amount<=0){{setStatus('Enter a loan amount greater than zero.');return;}}
  if(amount>available){{setStatus('Level '+villageLevel()+' allows up to '+money.format(available)+' more borrowing. Increase your level or repay a loan.');return;}}
  state.cash+=amount;state.loans.push({{bank:bank.name,principal:amount,balance:amount,apr:promoRate(bank,index).apr,openedAt:Date.now()}});
  save();setStatus('Borrowed '+money.format(amount)+' from '+bank.name+'. APR is locked for this loan.');updateEconomy();
}});
function setStatus(message){{document.getElementById('status').textContent=message;}}
document.getElementById('price').addEventListener('change',event=>{{
  if(!selected)return;
  const value=Number(event.target.value);
  if(!Number.isFinite(value)||value<=0){{setStatus('Price must be greater than zero.');return;}}
  state.prices[selected]=Math.round(value);save();setStatus('Game land price updated for '+selected+'.');
}});
document.getElementById('buySqm').addEventListener('input',()=>{{
  if(viewMode==='lot'&&!ownsPlot(selected,selectedLot))renderLotInterior();
}});
document.getElementById('buyLand').addEventListener('click',()=>{{
  if(!selected){{setStatus('Select a barangay first.');return;}}
  const item=barangays.find(b=>b.name===selected),sqm=Number(document.getElementById('buySqm').value);
  const owned=state.holdings[selected]||0,available=item.areaSqm-owned;
  const claimedPlots=state.ownedPlots[selected]||[];
  if(selectedLot&&npcVillageForPlot(selected,selectedLot)&&!ownsPlot(selected,selectedLot)){{setStatus('That plot belongs to an NPC village. Select another plot to buy.');return;}}
  const nextLot=Array.from({{length:100}},(_,index)=>index+1).find(lot=>!ownsPlot(selected,lot)&&!npcVillageForPlot(selected,lot));
  const targetLot=selectedLot&&!ownsPlot(selected,selectedLot)&&!npcVillageForPlot(selected,selectedLot)?Number(selectedLot):nextLot;
  const price=Number(state.prices[selected]??item.pricePerSqm);
  if(!Number.isInteger(sqm)||sqm<=0){{setStatus('Enter a whole number of square metres.');return;}}
  if(sqm>available){{setStatus('Only '+number.format(available)+' sqm remain in this barangay.');return;}}
  if(!targetLot){{setStatus('No unclaimed plots remain in this barangay.');return;}}
  const cost=sqm*price;
  if(cost>state.cash){{setStatus('Not enough cash: land costs '+money.format(cost)+'. Borrow first.');return;}}
  state.cash-=cost;state.holdings[selected]=owned+sqm;state.ownedPlots[selected]=[...claimedPlots,targetLot];state.plotAreas[selected]||={{}};state.plotAreas[selected][targetLot]=sqm;awardExperience(25);save();
  selectedLot=targetLot;setStatus('Claimed game plot '+String(targetLot).padStart(2,'0')+' for '+money.format(cost)+'. Roads stay shared; they are not included in your land.');openLotView();updateEconomy();
}});
document.querySelectorAll('.build').forEach(button=>button.addEventListener('click',()=>{{
  if(!selected){{setStatus('Select a barangay before building.');return;}}
  if(!selectedLot){{setStatus('Open Lots + villagers and select a game plot first.');return;}}
  const kind=button.dataset.building,building=buildingTypes[kind],owned=state.holdings[selected]||0;
  if(npcVillageForPlot(selected,selectedLot)){{setStatus('NPC village plots are reserved for their autonomous settlements.');return;}}
  if(!ownsPlot(selected,selectedLot)){{setStatus('Buy land to claim this illustrative game plot before building.');return;}}
  if(state.buildings.some(item=>item.barangay===selected&&Number(item.lot)===selectedLot)){{setStatus('That game plot already has a building. Select an empty plot.');return;}}
  if(owned-usedLand(selected)<building.land){{setStatus('Buy '+number.format(building.land-(owned-usedLand(selected)))+' more sqm of land before building here.');return;}}
  if(state.cash<building.cost){{setStatus('Not enough treasury funds for the '+building.name+'.');return;}}
  if(state.wood<building.wood){{setStatus('Not enough wood. Build a lumber yard and wait for real-time production.');return;}}
  state.cash-=building.cost;state.wood-=building.wood;
  state.buildings.push({{barangay:selected,lot:selectedLot,kind}});
  awardExperience(30);save();setStatus(building.name+' completed on game plot '+String(selectedLot).padStart(2,'0')+'.');updateEconomy();
}}));
document.getElementById('repayLoan').addEventListener('click',()=>{{
  let amount=Number(document.getElementById('repay').value);
  if(!Number.isFinite(amount)||amount<=0){{setStatus('Enter a repayment amount greater than zero.');return;}}
  if(amount>state.cash){{setStatus('You do not have enough cash to make that repayment.');return;}}
  const debt=state.loans.reduce((sum,loan)=>sum+loan.balance,0);
  if(!debt){{setStatus('There are no loans to repay.');return;}}
  amount=Math.min(amount,debt);state.cash-=amount;
  state.loans.sort((a,b)=>(a.openedAt??a.openedDay??0)-(b.openedAt??b.openedDay??0));
  for(const loan of state.loans){{
    const payment=Math.min(amount,loan.balance);loan.balance-=payment;amount-=payment;
    if(amount<=0)break;
  }}
  state.loans=state.loans.filter(loan=>loan.balance>.005);
  document.getElementById('repay').value='';
  save();setStatus('Repayment applied to your oldest loan first.');updateEconomy();
}});
updateEconomy();
setMapMode('lots');
let lastUiRefresh=Date.now();
setInterval(()=>{{
  const now=Date.now(),productionDays=advanceRealTime(now);
  document.getElementById('gameClock').textContent=new Intl.DateTimeFormat(undefined,{{dateStyle:'medium',timeStyle:'medium'}}).format(new Date(now));
  if(productionDays||now-lastUiRefresh>=60000){{lastUiRefresh=now;updateEconomy();}}
}},1000);
</script></body></html>"""
    OUTPUT.write_text(page, encoding="utf-8")
    print(f"Created {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    for feature in sorted(features, key=lambda item: item["properties"]["name"]):
        name = feature["properties"]["name"]
        area = round(feature_area_m2(feature["geometry"], project_area))
        print(f"{name}: {area:,} sqm")


if __name__ == "__main__":
    build()
