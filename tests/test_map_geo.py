"""Тесты камеры карты: масштабирование, якорь и панорамирование."""

import pytest

from app import geo


def test_map_view_identity():
    base = geo.make_world_view(1000, 330)
    view = geo.map_view(base, 1.0, None)
    assert view["lon_c"] == pytest.approx(base["lon_c"])
    assert view["lat_c"] == pytest.approx(base["lat_c"])
    assert view["scale"] == pytest.approx(base["scale"])
    assert view["zoom"] == pytest.approx(1.0)


@pytest.mark.parametrize("size", [(1000, 330), (437, 330)])
@pytest.mark.parametrize("anchor", [(0.3, 0.4), (0.5, 0.5), (0.25, 0.75)])
def test_zoom_keeps_anchor_geo_point(size, anchor):
    base = geo.make_world_view(*size)
    px, py = anchor[0] * base["w"], anchor[1] * base["h"]
    before = geo.unproject(geo.map_view(base, 1.0, None), px, py)
    view, zoom, center = geo.zoom_camera(base, 1.0, None, 2.0, anchor)
    assert zoom == pytest.approx(2.0)
    assert center == (view["lon_c"], view["lat_c"])
    after = geo.unproject(view, px, py)
    assert after[0] == pytest.approx(before[0], abs=1e-6)
    assert after[1] == pytest.approx(before[1], abs=1e-6)


def test_zoom_limits():
    base = geo.make_world_view(1000, 330)
    _view, zoom, _center = geo.zoom_camera(base, 1.0, None, 1000.0)
    assert zoom == pytest.approx(geo.MAP_MAX_ZOOM)
    _view, zoom, _center = geo.zoom_camera(base, geo.MAP_MAX_ZOOM, (40.0, 30.0), 0.0001)
    assert zoom == pytest.approx(geo.MAP_MIN_ZOOM)


def test_pan_requires_zoom_and_moves_camera():
    base = geo.make_world_view(1000, 330)
    _view, zoom, center = geo.pan_camera(base, 1.0, None, 120.0, 80.0)
    assert zoom == pytest.approx(1.0)
    assert center == pytest.approx((base["lon_c"], base["lat_c"]))

    start = geo.zoom_camera(base, 1.0, None, 3.0, (0.5, 0.5))[2]
    _view, _zoom, moved = geo.pan_camera(base, 3.0, start, 120.0, 80.0)
    assert moved[0] < start[0]
    assert moved[1] > start[1]


def test_pan_is_clamped_inside_base_view():
    base = geo.make_world_view(1000, 330)
    base_bounds = geo.view_bounds(base)
    start = geo.zoom_camera(base, 1.0, None, 2.0, (0.5, 0.5))[2]
    _view, _zoom, moved = geo.pan_camera(base, 2.0, start, 100000.0, -100000.0)
    view = geo.map_view(base, 2.0, moved)
    lon0, lat0, lon1, lat1 = geo.view_bounds(view)
    assert lon0 >= base_bounds[0] - 1e-6
    assert lon1 <= base_bounds[2] + 1e-6
    assert lat0 >= base_bounds[1] - 1e-6
    assert lat1 <= base_bounds[3] + 1e-6


def test_focus_view_keeps_base_center_at_unit_zoom():
    base = geo.make_focus_view("australia", "argentina", [50.0, 50.0, 50.0], 600, 300)
    view = geo.map_view(base, 1.0, None)
    assert view["lon_c"] == pytest.approx(base["lon_c"])
    assert view["lat_c"] == pytest.approx(base["lat_c"])
    assert view["scale"] == pytest.approx(base["scale"])
