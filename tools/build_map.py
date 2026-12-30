#!/usr/bin/env python3
"""Build the Belgium map shown on the home page (`_includes/belgium-map.html`).

Borders: Natural Earth 1:10m admin-1 (public domain), as GeoJSON:
https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_10m_admin_1_states_provinces.geojson

Usage: python3 tools/build_map.py ne_10m_admin_1_states_provinces.geojson [-o OUTPUT]

A city becomes a link when a page with the same title exists in `_cities/`, so the
map only needs rebuilding to add a dot or move a label.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

WIDTH = 1000
MARGIN = 10
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "_includes" / "belgium-map.html"

Point = tuple[float, float]  # (longitude, latitude)

# Province name in Natural Earth -> label and its centre. Brussels only has its city label.
PROVINCE_LABELS: dict[str, tuple[str, Point]] = {
    "West Flanders": ("West Flanders", (3.02, 50.98)),
    "East Flanders": ("East Flanders", (3.78, 50.93)),
    "Antwerp": ("Antwerp", (4.75, 51.27)),
    "Limburg": ("Limburg", (5.45, 51.06)),
    "Flemish Brabant": ("Flemish Brabant", (4.64, 50.94)),
    "Walloon Brabant": ("Walloon Brabant", (4.59, 50.64)),
    "Hainaut": ("Hainaut", (4.02, 50.56)),
    "Namur": ("Namur", (4.85, 50.30)),
    "Liege": ("Liège", (5.85, 50.48)),
    "Luxembourg": ("Luxembourg", (5.50, 49.98)),
}

# Fill colour of each province: the flag's yellow and red, plus orange, so that no two
# neighbours share a colour. The colours themselves are set in assets/main-hacker.scss.
COLOUR_GROUPS: dict[str, list[str]] = {
    "yellow": ["West Flanders", "Flemish Brabant", "Namur"],
    "orange": ["Antwerp", "Hainaut", "Liege", "Brussels"],
    "red": ["East Flanders", "Limburg", "Walloon Brabant", "Luxembourg"],
}
COLOUR_OF = {province: colour for colour, names in COLOUR_GROUPS.items() for province in names}

# City -> its province and position.
CITIES: dict[str, tuple[str, Point]] = {
    "Bruges": ("West Flanders", (3.2247, 51.2093)),
    "Ghent": ("East Flanders", (3.7174, 51.0543)),
    "Antwerp": ("Antwerp", (4.4025, 51.2194)),
    "Brussels": ("Brussels", (4.3517, 50.8503)),
    "Leuven": ("Flemish Brabant", (4.7005, 50.8798)),
    "Hasselt": ("Limburg", (5.3378, 50.9307)),
    "Wavre": ("Walloon Brabant", (4.6117, 50.7170)),
    "Liège": ("Liege", (5.5797, 50.6326)),
    "Namur": ("Namur", (4.8675, 50.4674)),
    "Mons": ("Hainaut", (3.9514, 50.4542)),
    "Arlon": ("Luxembourg", (5.8167, 49.6833)),
}

# Offset of a city's name from its dot. A negative x puts the name on the left.
# The exceptions keep names inside borders and apart from each other, also on phones.
DEFAULT_OFFSET = (10, 5)
LABEL_OFFSETS = {
    "Bruges": (-10, 12),
    "Brussels": (6, -18),
    "Leuven": (10, 14),
    "Arlon": (-10, 5),
}


class Projection:
    """Equirectangular projection fitted to the map width."""

    def __init__(self, points: list[Point]) -> None:
        lons, lats = zip(*points)
        self.west, self.north = min(lons), max(lats)
        self.squash = math.cos(math.radians((min(lats) + max(lats)) / 2))
        self.scale = (WIDTH - 2 * MARGIN) / ((max(lons) - self.west) * self.squash)
        self.height = round((self.north - min(lats)) * self.scale + 2 * MARGIN)

    def __call__(self, point: Point) -> Point:
        x = (point[0] - self.west) * self.squash * self.scale + MARGIN
        y = (self.north - point[1]) * self.scale + MARGIN
        return round(x, 1), round(y, 1)


def load_provinces(path: Path) -> dict[str, list[list[Point]]]:
    """Return the border rings of each Belgian province, by name."""
    provinces = {}
    for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
        if feature["properties"].get("adm0_a3") != "BEL":
            continue
        geometry = feature["geometry"]
        polygons = geometry["coordinates"]
        if geometry["type"] == "Polygon":
            polygons = [polygons]
        provinces[feature["properties"]["name"]] = [
            [(p[0], p[1]) for p in ring] for polygon in polygons for ring in polygon
        ]
    if set(provinces) != set(COLOUR_OF):
        raise SystemExit(f"Unexpected provinces in {path}: {sorted(provinces)}")
    return provinces


def province_svg(name: str, rings: list[list[Point]], project: Projection) -> str:
    """Return the outline of one province."""
    path = "".join(
        "M" + "L".join(f"{x},{y}" for x, y in map(project, ring[:-1])) + "Z" for ring in rings
    )
    return f'  <path class="province {COLOUR_OF[name]}" fill-rule="evenodd" d="{path}"><title>{name}</title></path>'


def label_svg(name: str, project: Projection) -> str:
    """Return the label of one province."""
    label, centre = PROVINCE_LABELS[name]
    x, y = project(centre)
    return f'  <text class="province-name on-{COLOUR_OF[name]}" x="{x}" y="{y}">{label}</text>'


def city_svg(name: str, project: Projection) -> str:
    """Return a city dot that links to the city's page when there is one."""
    province, point = CITIES[name]
    css = f"city on-{COLOUR_OF[province]}"
    x, y = project(point)
    dx, dy = LABEL_OFFSETS.get(name, DEFAULT_OFFSET)
    anchor = "end" if dx < 0 else "start"
    dot = (
        f'<circle cx="{x}" cy="{y}" r="5"/>'
        f'<text x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{name}</text>'
    )
    return (
        f'  {{%- assign city = site.cities | where: "title", "{name}" | first %}}\n'
        f'  {{% if city %}}<a class="{css}" href="{{{{ city.url | relative_url }}}}">{dot}</a>'
        f'{{% else %}}<g class="{css}">{dot}</g>{{% endif %}}'
    )


def build_map(provinces: dict[str, list[list[Point]]]) -> str:
    """Return the whole map as an SVG with Liquid links."""
    project = Projection([p for rings in provinces.values() for ring in rings for p in ring])
    parts = [
        "{%- comment -%} Generated by tools/build_map.py. Do not edit by hand. {%- endcomment -%}",
        f'<svg class="belgium-map" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {WIDTH} {project.height}" role="group" '
        f'aria-label="Map of Belgium with its provinces and main cities">',
    ]
    parts += [province_svg(name, rings, project) for name, rings in provinces.items()]
    parts += [label_svg(name, project) for name in PROVINCE_LABELS]
    parts += [city_svg(name, project) for name in CITIES]
    return "\n".join([*parts, "</svg>", ""])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("geojson", type=Path, help="Natural Earth admin-1 GeoJSON file")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    args.output.write_text(build_map(load_provinces(args.geojson)), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
