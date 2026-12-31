"""Генерирует app/world_data.py из Natural Earth 1:110m (public domain).

Запуск:
    python packaging/make_world_data.py path/to/ne_110m_admin_0_countries.geojson

Скачать исходник:
    https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "world_data.py"

# Страны, доступные игроку: для них упрощаем бережнее и не выбрасываем острова.
PLAYABLE_ISO = {
    "RUS", "USA", "CHN", "DEU", "FRA", "GBR", "JPN", "IND",
    "BRA", "TUR", "KAZ", "POL", "KOR", "CAN", "AUS", "ARG",
}
SKIP_ISO = {"ATA"}  # Антарктида не нужна на карте
LON_MIN, LON_MAX = -180.0, 180.0
LAT_MIN, LAT_MAX = -58.0, 85.0


def _dist_sq(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _rdp(points: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    if len(points) < 3:
        return points
    stack = [(0, len(points) - 1)]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    while stack:
        start, end = stack.pop()
        if end - start < 2:
            continue
        ax, ay = points[start]
        bx, by = points[end]
        dx, dy = bx - ax, by - ay
        denom = dx * dx + dy * dy
        max_d, max_i = 0.0, -1
        for i in range(start + 1, end):
            px, py = points[i]
            if denom == 0:
                d = _dist_sq(points[i], points[start])
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
                d = (px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2
            if d > max_d:
                max_d, max_i = d, i
        if max_d > eps * eps and max_i > 0:
            keep[max_i] = True
            stack.append((start, max_i))
            stack.append((max_i, end))
    return [p for p, k in zip(points, keep) if k]


def _simplify_ring(ring: list[list[float]], eps: float) -> list[tuple[float, float]]:
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    # убираем подряд идущие дубли
    cleaned: list[tuple[float, float]] = []
    for p in pts:
        if not cleaned or _dist_sq(p, cleaned[-1]) > 1e-6:
            cleaned.append(p)
    if len(cleaned) > 2 and _dist_sq(cleaned[0], cleaned[-1]) <= 1e-6:
        cleaned.pop()
    if len(cleaned) < 3:
        return []
    # делим кольцо на две дуги и упрощаем каждую отдельно
    j = max(range(len(cleaned)), key=lambda k: _dist_sq(cleaned[k], cleaned[0]))
    if j == 0:
        return cleaned
    arc1 = _rdp(cleaned[: j + 1], eps)
    arc2 = _rdp(cleaned[j:] + [cleaned[0]], eps)
    out = arc1[:-1] + arc2[:-1]
    # округляем и снова убираем дубли
    result: list[tuple[float, float]] = []
    for lon, lat in out:
        point = (round(lon, 2), round(lat, 2))
        if not result or _dist_sq(point, result[-1]) > 1e-9:
            result.append(point)
    if len(result) > 2 and result[0] == result[-1]:
        result.pop()
    return result if len(result) >= 3 else []


def _polys(geom: dict) -> list[list[list[list[float]]]]:
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def build(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    result: dict[str, list[list[tuple[float, float]]]] = {}
    for feature in data["features"]:
        props = feature["properties"]
        iso = props.get("ISO_A3_EH") or props.get("ISO_A3") or props.get("ADM0_A3") or ""
        if not iso or iso == "-99" or iso in SKIP_ISO:
            continue
        playable = iso in PLAYABLE_ISO
        eps = 0.05 if playable else 0.12
        min_dim = 0.12 if playable else 0.35
        rings: list[list[tuple[float, float]]] = []
        for polygon in _polys(feature["geometry"]):
            outer = polygon[0]
            ring = _simplify_ring(outer, eps)
            if len(ring) < 3:
                continue
            lons = [p[0] for p in ring]
            lats = [p[1] for p in ring]
            if max(lons) < LON_MIN or min(lons) > LON_MAX:
                continue
            if max(lats) < LAT_MIN or min(lats) > LAT_MAX:
                continue
            if not playable:
                w, h = max(lons) - min(lons), max(lats) - min(lats)
                if max(w, h) < min_dim:
                    continue
            rings.append(ring)
        if rings:
            result[iso] = rings

    lines = [
        '"""Контуры стран мира (Natural Earth 1:110m, общественное достояние).',
        "",
        "Файл сгенерирован packaging/make_world_data.py — не редактируйте вручную.",
        'Формат: ISO-код страны -> список полигонов; полигон -> список точек (долгота, широта).',
        '"""',
        "",
        "WORLD_POLYGONS: dict[str, tuple[tuple[tuple[float, float], ...], ...]] = {",
    ]
    total_points = 0
    for iso in sorted(result):
        rings = result[iso]
        total_points += sum(len(r) for r in rings)
        lines.append(f'    "{iso}": (')
        for ring in rings:
            pts = ", ".join(f"({lon:g}, {lat:g})" for lon, lat in ring)
            lines.append(f"        ({pts}),")
        lines.append("    ),")
    lines.append("}")
    lines.append("")
    lines.append(f"TOTAL_POINTS = {total_points}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) < 2:
        print("Укажите путь к ne_110m_admin_0_countries.geojson")
        return 2
    src = Path(sys.argv[1])
    text = build(src)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"world_data: {OUT} ({len(text)} байт)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
