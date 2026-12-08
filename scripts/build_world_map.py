"""Build the local world outline used by the origins map.

The origins view groups the world into the five broad reference groups used by the
combined Kidd + Seldin AISNP panel, plus a neutral "rest of world" layer. This script
turns the public-domain Natural Earth 1:110m admin-0 country boundaries into compact
SVG path data, grouped by those reference areas, and writes a small classic script
(`worldmap.js`) that the origins view can consume without a build step or a network
request at runtime.

Natural Earth is public domain: https://www.naturalearthdata.com/about/terms-of-use/

The output is static cartography only: no personal genotype is read, stored or written.

Usage:
    python scripts/build_world_map.py
    python scripts/build_world_map.py --source path/to/ne_110m_admin_0_countries.geojson

The source GeoJSON is downloaded once into scripts/.cache/natural-earth/ when missing.
Requires only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "worldmap.js"
CACHE_DIR = ROOT / "scripts" / ".cache" / "natural-earth"
SOURCE_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
    "ne_110m_admin_0_countries.geojson"
)
USER_AGENT = "Helix-local-reference-builder/1.0 (offline consumer genome explorer)"

VIEW_WIDTH = 720
VIEW_HEIGHT = 360
MIN_LATITUDE = -58.0  # Antarctica is omitted from this schematic overview.

# Countries that belong to a reference group that is narrower than a continent.
SOUTH_ASIAN = {
    "India", "Pakistan", "Bangladesh", "Sri Lanka", "Nepal", "Bhutan",
    "Afghanistan", "Maldives",
}
EAST_ASIAN = {
    "China", "Japan", "Mongolia", "North Korea", "South Korea", "Taiwan",
    "Brunei", "Cambodia", "Indonesia", "Laos", "Malaysia", "Myanmar",
    "Philippines", "Singapore", "Thailand", "East Timor", "Vietnam",
    "Hong Kong", "Macao",
}
# Countries that span reference areas are left neutral rather than mislabelled.
NEUTRAL = {"Russia", "Greenland"}


def project(lon: float, lat: float) -> tuple[float, float]:
    """Equirectangular projection into the SVG viewBox."""
    x = (lon + 180.0) / 360.0 * VIEW_WIDTH
    y = (90.0 - lat) / 180.0 * VIEW_HEIGHT
    return x, y


def assign_region(properties: dict) -> str | None:
    """Map a Natural Earth country to AFR, AMR, EAS, EUR, SAS or OTHER."""
    name = properties.get("ADMIN") or properties.get("NAME") or ""
    continent = properties.get("CONTINENT") or ""
    if name in NEUTRAL:
        return "OTHER"
    if continent == "Africa":
        return "AFR"
    if continent in {"North America", "South America"}:
        return "AMR"
    if continent == "Europe":
        return "EUR"
    if continent == "Asia":
        if name in SOUTH_ASIAN:
            return "SAS"
        if name in EAST_ASIAN:
            return "EAS"
        return "OTHER"
    return "OTHER"


def ring_area(points: list[tuple[float, float]]) -> float:
    total = 0.0
    for index in range(len(points) - 1):
        x1, y1 = points[index]
        x2, y2 = points[index + 1]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def simplify(points: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Ramer-Douglas-Peucker simplification on projected coordinates."""
    if len(points) <= 3:
        return points
    start, end = points[0], points[-1]
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = (dx * dx + dy * dy) ** 0.5
    farthest = -1.0
    index = 0
    for position in range(1, len(points) - 1):
        px, py = points[position]
        if length == 0:
            distance = ((px - start[0]) ** 2 + (py - start[1]) ** 2) ** 0.5
        else:
            distance = abs(dy * px - dx * py + end[0] * start[1] - end[1] * start[0]) / length
        if distance > farthest:
            farthest = distance
            index = position
    if farthest <= tolerance:
        return [start, end]
    left = simplify(points[: index + 1], tolerance)
    right = simplify(points[index:], tolerance)
    return left[:-1] + right


def clean(value: float) -> str:
    text = f"{value:.1f}"
    if text.endswith(".0"):
        text = text[:-2]
    return text


def ring_path(points: list[tuple[float, float]], tolerance: float, min_area: float) -> str | None:
    if len(points) < 4:
        return None
    simplified = simplify(points, tolerance)
    if len(simplified) < 4:
        return None
    if ring_area(simplified) < min_area:
        return None
    parts = [f"M{clean(simplified[0][0])} {clean(simplified[0][1])}"]
    for x, y in simplified[1:]:
        parts.append(f"L{clean(x)} {clean(y)}")
    parts.append("Z")
    return "".join(parts)


def iter_rings(geometry: dict):
    if geometry.get("type") == "Polygon":
        for ring in geometry.get("coordinates") or []:
            yield ring
    elif geometry.get("type") == "MultiPolygon":
        for polygon in geometry.get("coordinates") or []:
            for ring in polygon:
                yield ring


def build(features: list[dict], tolerance: float, min_area: float) -> dict:
    regions = {"AFR": [], "AMR": [], "EAS": [], "EUR": [], "SAS": [], "OTHER": []}
    for feature in features:
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        region = assign_region(properties)
        if region is None:
            continue
        for ring in iter_rings(geometry):
            if len(ring) < 4:
                continue
            points = []
            for coordinate in ring:
                lon, lat = float(coordinate[0]), float(coordinate[1])
                if lat < MIN_LATITUDE:
                    continue
                points.append(project(lon, lat))
            if len(points) < 4:
                continue
            path = ring_path(points, tolerance, min_area)
            if path:
                regions[region].append(path)
    cropped_height = round((90.0 - MIN_LATITUDE) / 180.0 * VIEW_HEIGHT)
    return {
        "viewBox": f"0 0 {VIEW_WIDTH} {cropped_height}",
        "projection": "equirectangular",
        "regions": {key: "".join(paths) for key, paths in regions.items() if paths},
        "source": "Natural Earth 1:110m admin-0 countries (public domain)",
    }


def ensure_source(path: Path) -> Path:
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        path.write_bytes(response.read())
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the local origins world outline.")
    parser.add_argument("--source", type=Path, default=CACHE_DIR / "ne_110m_admin_0_countries.geojson")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--tolerance", type=float, default=0.9, help="Simplification tolerance in viewBox units.")
    parser.add_argument("--min-area", type=float, default=4.0, help="Drop rings smaller than this area.")
    args = parser.parse_args()

    source = ensure_source(args.source)
    payload = json.loads(source.read_text(encoding="utf-8"))
    map_data = build(payload.get("features") or [], max(0.1, args.tolerance), max(0.0, args.min_area))

    lines = [
        "/* Generated by scripts/build_world_map.py. Do not edit by hand. */",
        "/* Natural Earth 1:110m admin-0 countries, public domain. */",
        "window.HELIX_WORLD_MAP = " + json.dumps(map_data, ensure_ascii=True, separators=(",", ":")) + ";",
        "",
    ]
    args.output.write_text("\n".join(lines), encoding="utf-8")
    size = args.output.stat().st_size
    counts = {key: len(value) for key, value in map_data["regions"].items()}
    print(f"Wrote {args.output} ({size:,} bytes)")
    print("Region path data:", counts)


if __name__ == "__main__":
    main()
