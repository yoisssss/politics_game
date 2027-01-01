"""География для карты мира: проекция, определение стран, геометрия фронтов.

Контуры стран лежат в world_data.py (Natural Earth 1:110m, общественное достояние).
Проекция — равнопромежуточная по долготе и широте (градусы переводятся в пиксели
с единым масштабом), поэтому карта узнаваема и не требует внешних библиотек.
"""

from __future__ import annotations

import math
from functools import lru_cache

from .world_data import WORLD_POLYGONS

# Границы мировой карты (без Антарктиды).
WORLD_LON_MIN, WORLD_LON_MAX = -180.0, 180.0
WORLD_LAT_MIN, WORLD_LAT_MAX = -57.0, 84.0
WORLD_CENTER = ((WORLD_LON_MIN + WORLD_LON_MAX) / 2.0,
                (WORLD_LAT_MIN + WORLD_LAT_MAX) / 2.0)

ISO_BY_COUNTRY_ID = {
    "russia": "RUS", "usa": "USA", "china": "CHN", "germany": "DEU",
    "france": "FRA", "uk": "GBR", "japan": "JPN", "india": "IND",
    "brazil": "BRA", "turkey": "TUR", "kazakhstan": "KAZ", "poland": "POL",
    "korea": "KOR", "canada": "CAN", "australia": "AUS", "argentina": "ARG",
}
COUNTRY_BY_ISO = {iso: cid for cid, iso in ISO_BY_COUNTRY_ID.items()}

# Приблизительные координаты столиц (долгота, широта) — опорные точки фронтов.
CAPITALS = {
    "russia": (37.62, 55.75),
    "usa": (-77.04, 38.90),
    "china": (116.40, 39.90),
    "germany": (13.40, 52.52),
    "france": (2.35, 48.86),
    "uk": (-0.13, 51.51),
    "japan": (139.69, 35.69),
    "india": (77.21, 28.61),
    "brazil": (-47.88, -15.79),
    "turkey": (32.85, 39.93),
    "kazakhstan": (71.43, 51.17),
    "poland": (21.01, 52.23),
    "korea": (126.98, 37.57),
    "canada": (-75.70, 45.42),
    "australia": (149.13, -35.28),
    "argentina": (-58.38, -34.60),
}

# Точки для подписей стран на обзорной карте мира (долгота, широта).
LABEL_POINTS = {
    "russia": (92.0, 61.0),
    "usa": (-100.0, 40.0),
    "china": (103.0, 35.0),
    "germany": (10.4, 51.1),
    "france": (2.5, 46.5),
    "uk": (-2.5, 54.0),
    "japan": (138.5, 36.5),
    "india": (79.0, 22.5),
    "brazil": (-52.0, -10.0),
    "turkey": (35.0, 39.0),
    "kazakhstan": (67.0, 48.0),
    "poland": (19.4, 52.0),
    "korea": (127.8, 36.4),
    "canada": (-105.0, 58.0),
    "australia": (134.0, -25.0),
    "argentina": (-64.0, -35.0),
}


def _polygon_bbox(points) -> tuple[float, float, float, float]:
    lons = [p[0] for p in points]
    lats = [p[1] for p in points]
    return min(lons), min(lats), max(lons), max(lats)


@lru_cache(maxsize=1)
def _prepare():
    """Готовит плоский список полигонов с bbox и bbox по странам."""
    polygons: list[tuple[str, tuple[tuple[float, float], ...],
                         tuple[float, float, float, float]]] = []
    country_boxes: dict[str, tuple[float, float, float, float]] = {}
    for iso, rings in WORLD_POLYGONS.items():
        cid = COUNTRY_BY_ISO.get(iso)
        for ring in rings:
            bbox = _polygon_bbox(ring)
            polygons.append((iso, ring, bbox))
            if cid:
                old = country_boxes.get(cid)
                if old is None:
                    country_boxes[cid] = bbox
                else:
                    country_boxes[cid] = (min(old[0], bbox[0]), min(old[1], bbox[1]),
                                          max(old[2], bbox[2]), max(old[3], bbox[3]))
    return polygons, country_boxes


def all_polygons():
    return _prepare()[0]


def country_bbox(country_id: str) -> tuple[float, float, float, float] | None:
    return _prepare()[1].get(country_id)


def point_in_ring(lon: float, lat: float, ring) -> bool:
    """Алгоритм трассировки луча для точки внутри кольца."""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (xj - xi) * (lat - yi) / (yj - yi) + xi > lon:
            inside = not inside
        j = i
    return inside


def point_in_country(lon: float, lat: float, country_id: str) -> bool:
    box = country_bbox(country_id)
    if box is None or not (box[0] <= lon <= box[2] and box[1] <= lat <= box[3]):
        return False
    iso = ISO_BY_COUNTRY_ID.get(country_id)
    if iso is None:
        return False
    for ring in WORLD_POLYGONS.get(iso, ()):
        if point_in_ring(lon, lat, ring):
            return True
    return False


def find_playable_at(lon: float, lat: float) -> str | None:
    """Какая из 16 игровых стран находится в точке (или None)."""
    for country_id in ISO_BY_COUNTRY_ID:
        if point_in_country(lon, lat, country_id):
            return country_id
    return None


# ---------------------------------------------------------------------- проекция
def make_world_view(width: float, height: float) -> dict:
    lon_span = WORLD_LON_MAX - WORLD_LON_MIN
    lat_span = WORLD_LAT_MAX - WORLD_LAT_MIN
    scale = min(width / lon_span, height / lat_span)
    return {"lon_c": WORLD_CENTER[0], "lat_c": WORLD_CENTER[1], "scale": scale,
            "w": width, "h": height, "bounds": "world"}


def make_focus_view(player_id: str, enemy_id: str, controls: list[float],
                    width: float, height: float) -> dict:
    """Масштабирует карту вокруг театра военных действий двух стран."""
    p = CAPITALS[player_id]
    e = CAPITALS[enemy_id]
    pts = [p, e]
    for ctrl in (0.0, 50.0, 100.0):
        geom = front_geometry(player_id, enemy_id, [ctrl, ctrl, ctrl])
        pts.extend(geom["points"])
        pts.append(geom["line_start"])
        pts.append(geom["line_end"])
    lon_min = min(x for x, _ in pts) - 7.0
    lon_max = max(x for x, _ in pts) + 7.0
    lat_min = min(y for _, y in pts) - 5.0
    lat_max = max(y for _, y in pts) + 5.0
    lon_span = max(lon_max - lon_min, 26.0)
    lat_span = max(lat_max - lat_min, 17.0)
    lon_c = (lon_min + lon_max) / 2.0
    lat_c = (lat_min + lat_max) / 2.0
    lon_c = max(-170.0, min(170.0, lon_c))
    lat_c = max(-42.0, min(72.0, lat_c))
    scale = min(width / lon_span, height / lat_span)
    return {"lon_c": lon_c, "lat_c": lat_c, "scale": scale, "w": width, "h": height,
            "bounds": "focus"}


def project(view: dict, lon: float, lat: float) -> tuple[float, float]:
    x = view["w"] / 2.0 + (lon - view["lon_c"]) * view["scale"]
    y = view["h"] / 2.0 - (lat - view["lat_c"]) * view["scale"]
    return x, y


def unproject(view: dict, x: float, y: float) -> tuple[float, float]:
    lon = view["lon_c"] + (x - view["w"] / 2.0) / view["scale"]
    lat = view["lat_c"] - (y - view["h"] / 2.0) / view["scale"]
    return lon, lat


def view_bounds(view: dict) -> tuple[float, float, float, float]:
    """Возвращает (lon_min, lat_min, lon_max, lat_max) видимой области."""
    lon0, lat1 = unproject(view, 0.0, 0.0)
    lon1, lat0 = unproject(view, view["w"], view["h"])
    return lon0, lat0, lon1, lat1


# ---------------------------------------------------------------------- масштаб карты
MAP_MIN_ZOOM = 1.0
MAP_MAX_ZOOM = 8.0


def map_view(base: dict, zoom: float = MAP_MIN_ZOOM,
             center: tuple[float, float] | None = None) -> dict:
    """Применяет к базовому виду масштаб и центр, не выпуская карту за края.

    center — (долгота, широта) центра экрана; None — центр базового вида.
    Камера всегда остаётся внутри базовой области: при масштабе 1 сдвиг невозможен.
    """
    z = clamp(float(zoom), MAP_MIN_ZOOM, MAP_MAX_ZOOM)
    scale = base["scale"]
    base_half_lon = base["w"] / (2.0 * scale)
    base_half_lat = base["h"] / (2.0 * scale)
    half_lon = base_half_lon / z
    half_lat = base_half_lat / z
    lon_c = base["lon_c"] if center is None else float(center[0])
    lat_c = base["lat_c"] if center is None else float(center[1])

    max_dx = max(0.0, base_half_lon - half_lon)
    max_dy = max(0.0, base_half_lat - half_lat)
    lon_c = clamp(lon_c, base["lon_c"] - max_dx, base["lon_c"] + max_dx)
    lat_c = clamp(lat_c, base["lat_c"] - max_dy, base["lat_c"] + max_dy)

    return {"lon_c": lon_c, "lat_c": lat_c, "scale": scale * z,
            "w": base["w"], "h": base["h"], "zoom": z,
            "bounds": base.get("bounds", "focus")}


def zoom_camera(base: dict, zoom: float, center: tuple[float, float] | None,
                factor: float, anchor: tuple[float, float] = (0.5, 0.5)) -> tuple[dict, float, tuple[float, float]]:
    """Меняет масштаб вокруг точки anchor (доли ширины/высоты, Y сверху вниз)."""
    z0 = clamp(float(zoom), MAP_MIN_ZOOM, MAP_MAX_ZOOM)
    view0 = map_view(base, z0, center)
    ax = clamp(float(anchor[0]), 0.0, 1.0)
    ay = clamp(float(anchor[1]), 0.0, 1.0)
    px, py = ax * base["w"], ay * base["h"]
    lon_pt, lat_pt = unproject(view0, px, py)
    z1 = clamp(z0 * float(factor), MAP_MIN_ZOOM, MAP_MAX_ZOOM)
    scale1 = base["scale"] * z1
    lon_c = lon_pt - (px - base["w"] / 2.0) / scale1
    lat_c = lat_pt + (py - base["h"] / 2.0) / scale1
    view1 = map_view(base, z1, (lon_c, lat_c))
    return view1, z1, (view1["lon_c"], view1["lat_c"])


def pan_camera(base: dict, zoom: float, center: tuple[float, float] | None,
               dx: float, dy: float) -> tuple[dict, float, tuple[float, float]]:
    """Сдвигает карту: dx вправо и dy вниз — в пикселях экрана (Y сверху вниз)."""
    z = clamp(float(zoom), MAP_MIN_ZOOM, MAP_MAX_ZOOM)
    view0 = map_view(base, z, center)
    scale = view0["scale"]
    lon_c = view0["lon_c"] - float(dx) / scale
    lat_c = view0["lat_c"] + float(dy) / scale
    view1 = map_view(base, z, (lon_c, lat_c))
    return view1, z, (view1["lon_c"], view1["lat_c"])


# ---------------------------------------------------------------------- фронты
SECTOR_NAMES = ("Левый фланг", "Центр", "Правый фланг")


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def front_geometry(player_id: str, enemy_id: str, controls: list[float]) -> dict:
    """Геометрия линии фронта между двумя странами.

    Фронт проходит поперёк линии «столица игрока — столица противника» в её середине;
    три сектора (левый фланг, центр, правый фланг) смещаются вдоль направления
    наступления по мере изменения контроля (0..100, 50 — исходная линия).
    """
    p = CAPITALS[player_id]
    e = CAPITALS[enemy_id]
    dx, dy = e[0] - p[0], e[1] - p[1]
    dist = math.hypot(dx, dy) or 1.0
    ux, uy = dx / dist, dy / dist
    # «Влево», если смотреть из своей столицы на столицу противника (север при движении на восток).
    lx, ly = -uy, ux
    mx, my = p[0] + dx * 0.52, p[1] + dy * 0.52
    span = clamp(dist * 0.30, 2.6, 8.5)
    depth = clamp(dist * 0.34, 2.2, 10.0)
    points: list[tuple[float, float]] = []
    for i, ctrl in enumerate(controls):
        offset = (1 - i) * span  # i=0 — левый фланг, i=1 — центр, i=2 — правый фланг
        shift = (clamp(float(ctrl), 0.0, 100.0) - 50.0) / 50.0 * depth
        points.append((mx + ux * shift + lx * offset, my + uy * shift + ly * offset))
    extra = span * 0.9
    p0, p2 = points[0], points[-1]
    line_start = (p0[0] + lx * extra, p0[1] + ly * extra)
    line_end = (p2[0] - lx * extra, p2[1] - ly * extra)
    return {
        "points": points, "line_start": line_start, "line_end": line_end,
        "mid": (mx, my), "span": span, "depth": depth,
        "axis": (ux, uy), "left": (lx, ly),
    }
