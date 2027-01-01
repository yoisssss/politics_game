"""Вкладка «Карта мира» мобильной версии: обзорная карта, фронты, секторы, Генштаб."""

from __future__ import annotations

import math

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import (
    Color, Ellipse, InstructionGroup, Line, Mesh, Rectangle, StencilPop,
    StencilPush, StencilUnUse, StencilUse, Triangle,
)
from kivy.metrics import dp
from kivy.uix.widget import Widget

from app import geo
from app.countries import get_country
from app.theme import COLORS
from app.utils import fmt_money, ru_number, ru_plural, short_month_label
from app.warfare import (
    ORDER_LABELS, PEACE_BAD_LINE, PEACE_GOOD_LINE, PEACE_PC, RECRUIT_PC,
    RESULT_COLORS, RESULT_LABELS, WAR_DECLARE_PC, WAR_DEFEAT_CONTROL,
    WAR_GROWTH_DRAG, WAR_SPEND_PCT, WAR_VICTORY_CONTROL,
    enemy_army_total, quality_rating, quality_word,
)
from .textures import draw_text
from .theme import (
    MAP_BG, MAP_ENEMY_FILL, MAP_GRID, MAP_OTHER_FILL, MAP_OTHER_OUTLINE,
    MAP_PLAYABLE_FILL, MAP_PLAYABLE_OUTLINE, MAP_PLAYER_FILL, MAP_SELECTED_FILL,
    MAP_SELECTED_OUTLINE, SHORT_NAMES, rgba,
)
from .widgets import (
    AutoBtn, Bar, Btn, Chip, ChipRow, LineLabel, Panel, WLabel, add_grid_tiles,
    card, grid_container, hbox, info_tile, section_head, vbox,
)
from .world_mesh import POLYGONS as WORLD_MESH


def _control_color(control: float) -> str:
    if control >= PEACE_GOOD_LINE:
        return COLORS["green"]
    if control <= PEACE_BAD_LINE:
        return COLORS["red"]
    return COLORS["accent"]


def _polygon_color(cid: str | None, player: str, enemies: set[str],
                   selected: str | None) -> tuple[str, str]:
    if cid == player:
        return MAP_PLAYER_FILL, COLORS["accent"]
    if cid in enemies:
        return MAP_ENEMY_FILL, COLORS["red"]
    if cid == selected:
        return MAP_SELECTED_FILL, MAP_SELECTED_OUTLINE
    if cid is not None:
        return MAP_PLAYABLE_FILL, MAP_PLAYABLE_OUTLINE
    return MAP_OTHER_FILL, MAP_OTHER_OUTLINE


def _style(active: bool) -> dict:
    if active:
        return {"bg": COLORS["accent"], "hover": COLORS["accent_hover"],
                "fg": COLORS["accent_text"], "disabled_bg": "#5a4a25", "disabled_fg": "#b8a57c"}
    return {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
            "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]}


class MapView(Widget):
    """Canvas-карта мира или театра военных действий с обработкой касаний."""

    def __init__(self, screen, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(260))
        super().__init__(**kw)
        self.screen = screen
        self._touches: dict[int, tuple[float, float]] = {}
        self._touch_objs: dict[int, object] = {}
        self._tap_start = None
        self._gesture_moved = False
        self._sectors: list[tuple[float, float]] = []
        self._mode = "world"
        self._layer = InstructionGroup()
        with self.canvas.before:
            StencilPush()
            self._clip_rect = Rectangle(pos=self.pos, size=self.size)
            StencilUse()
        self.canvas.add(self._layer)
        with self.canvas.after:
            StencilUnUse()
            self._clip_unrect = Rectangle(pos=self.pos, size=self.size)
            StencilPop()
        self.bind(pos=self._sync_clip, size=self._sync_clip)
        self.opacity = 0.0

        def _fade_in(_dt):
            if self.parent is not None:
                Animation(opacity=1.0, d=0.3, t="out_quad").start(self)

        Clock.schedule_once(_fade_in, 0)

    def _sync_clip(self, *_args):
        self._clip_rect.pos = self.pos
        self._clip_rect.size = self.size
        self._clip_unrect.pos = self.pos
        self._clip_unrect.size = self.size
        self._redraw()

    # ------------------------------------------------------------------ отрисовка
    def _base_view(self, st, war, w, h):
        if war is not None:
            controls = [float(sec["control"]) for sec in war["sectors"]]
            return geo.make_focus_view(st.country_id, war["enemy_id"], controls, w, h)
        return geo.make_world_view(w, h)

    def _current_base(self):
        w, h = max(self.size[0], dp(40)), max(self.size[1], dp(40))
        st = self.screen.state
        war = (st.war_by_id(self.screen.selected_war_id)
               if self.screen.selected_war_id is not None else None)
        return self._base_view(st, war, w, h)

    def _redraw(self, *_args):
        w, h = self.size
        if w < dp(40) or h < dp(40):
            return
        self._layer.clear()
        st = self.screen.state
        war = (st.war_by_id(self.screen.selected_war_id)
               if self.screen.selected_war_id is not None else None)
        mode = "focus" if war is not None else "world"
        if getattr(self.screen, "map_mode", None) != mode:
            self.screen.map_mode = mode
            self.screen.map_zoom = 1.0
            self.screen.map_center = None
        base = self._base_view(st, war, w, h)
        view = geo.map_view(base, self.screen.map_zoom, self.screen.map_center)
        if war is not None:
            self._mode = "focus"
            self._draw_focus(st, war, w, h, view)
        else:
            self._mode = "world"
            self._sectors = []
            self._draw_world(st, w, h, view)

    def _draw_bg(self, w, h):
        self._layer.add(Color(*rgba(MAP_BG)))
        self._layer.add(Rectangle(pos=(self.x, self.y), size=(w, h)))

    def _draw_polygons(self, view, st, selected: str | None, only_visible: bool):
        ox, oy, w, h = self.x, self.y, self.size[0], self.size[1]
        lon_c, lat_c, scale = view["lon_c"], view["lat_c"], view["scale"]
        player = st.country_id
        enemies = {war["enemy_id"] for war in st.wars}
        if only_visible:
            lon0, lat0, lon1, lat1 = geo.view_bounds(view)
        else:
            lon0 = lat0 = -1e9
            lon1 = lat1 = 1e9

        for iso, (bx0, bx1, by0, by1), base_verts, tris in WORLD_MESH:
            if only_visible:
                lon_min, lon_max = bx0 / 10.0, bx1 / 10.0
                lat_min, lat_max = -by1 / 10.0, -by0 / 10.0
                if lon_max < lon0 or lon_min > lon1 or lat_max < lat0 or lat_min > lat1:
                    continue
            cid = geo.COUNTRY_BY_ISO.get(iso)
            fill, outline = _polygon_color(cid, player, enemies, selected)
            verts: list[float] = []
            for i in range(0, len(base_verts), 2):
                vx, vy = base_verts[i], base_verts[i + 1]
                verts.append(ox + w / 2.0 + (vx / 10.0 - lon_c) * scale)
                verts.append(oy + h / 2.0 - (vy / 10.0 + lat_c) * scale)
            self._layer.add(Color(*rgba(fill)))
            self._layer.add(Mesh(vertices=verts, indices=list(tris), mode="triangles",
                                 fmt=[("vPosition", 2, "float")]))

        for iso, ring, bbox in geo.all_polygons():
            if only_visible and (bbox[2] < lon0 or bbox[0] > lon1
                                 or bbox[3] < lat0 or bbox[1] > lat1):
                continue
            cid = geo.COUNTRY_BY_ISO.get(iso)
            _fill, outline = _polygon_color(cid, player, enemies, selected)
            coords: list[float] = []
            for lon, lat in ring:
                gx, gy = geo.project(view, lon, lat)
                coords.extend((ox + gx, oy + h - gy))
            if len(coords) >= 4:
                self._layer.add(Color(*rgba(outline)))
                self._layer.add(Line(points=coords, width=1.0))

    def _draw_world(self, st, w, h, view):
        ox, oy = self.x, self.y
        self._draw_bg(w, h)
        for lon in range(-150, 180, 30):
            gx, _ = geo.project(view, lon, 0)
            x = ox + gx
            self._layer.add(Color(*rgba(MAP_GRID)))
            self._layer.add(Line(points=[x, oy, x, oy + h], width=1))
        for lat in range(-30, 90, 30):
            _, gy = geo.project(view, 0, lat)
            y = oy + h - gy
            self._layer.add(Color(*rgba(MAP_GRID)))
            self._layer.add(Line(points=[ox, y, ox + w, y], width=1))

        self._draw_polygons(view, st, self.screen.map_selected_country, only_visible=False)

        enemies = {war["enemy_id"] for war in st.wars}
        player = st.country_id
        selected = self.screen.map_selected_country
        for cid, (lon, lat) in geo.LABEL_POINTS.items():
            gx, gy = geo.project(view, lon, lat)
            x, y = ox + gx, oy + h - gy
            if not (ox - dp(24) < x < ox + w + dp(24) and oy < y < oy + h):
                continue
            if cid == player:
                color = COLORS["accent"]
            elif cid in enemies:
                color = COLORS["red"]
            elif cid == selected:
                color = "#d7e7ff"
            else:
                color = COLORS["text_soft"]
            draw_text(self._layer, SHORT_NAMES[cid], x, y, size=7.8, bold=True,
                      color=color, anchor="cm")

        # Легенда сверху слева.
        legend = (
            (COLORS["accent"], "ваша страна"),
            (COLORS["red"], "противник"),
            ("#2c4a75", "выбрана"),
            ("#1a3050", "другие страны"),
        )
        legend_w = min(w - dp(10), dp(258))
        self._layer.add(Color(0.03, 0.07, 0.12, 0.78))
        self._layer.add(Rectangle(pos=(ox + dp(5), oy + h - dp(25)), size=(legend_w, dp(20))))
        lx = ox + dp(11)
        ly = oy + h - dp(15)
        for color, label in legend:
            self._layer.add(Color(*rgba(color)))
            self._layer.add(Rectangle(pos=(lx, ly - dp(4)), size=(dp(8), dp(8))))
            lx += dp(11)
            tw, _th = draw_text(self._layer, label, lx, ly, size=7.0,
                                color=COLORS["muted"], anchor="lm")
            lx += tw + dp(8)

        zoom_pct = int(round(float(self.screen.map_zoom) * 100))
        draw_text(self._layer, f"{zoom_pct}%", ox + w - dp(9), oy + h - dp(15),
                  size=8.0, bold=True, color=COLORS["muted"], anchor="rm")
        draw_text(self._layer, "Коснитесь страны · Щипок — масштаб · Сдвиг — перетаскивание",
                  ox + dp(9), oy + dp(10), size=8.0, color=COLORS["muted"], anchor="lm")

    def _draw_focus(self, st, war, w, h, view):
        ox, oy = self.x, self.y
        self._draw_bg(w, h)
        player_id = st.country_id
        enemy_id = war["enemy_id"]
        enemy = get_country(enemy_id)
        controls = [float(sec["control"]) for sec in war["sectors"]]

        self._draw_polygons(view, st, None, only_visible=True)

        for cid, (lon, lat) in geo.LABEL_POINTS.items():
            if cid in (player_id, enemy_id):
                continue
            gx, gy = geo.project(view, lon, lat)
            x, y = ox + gx, oy + h - gy
            if ox + dp(6) < x < ox + w - dp(6) and oy + dp(6) < y < oy + h - dp(6):
                draw_text(self._layer, SHORT_NAMES[cid], x, y, size=7.0,
                          color=COLORS["dim"], anchor="cm")

        # Столицы.
        px, py = geo.project(view, *geo.CAPITALS[player_id])
        ex, ey = geo.project(view, *geo.CAPITALS[enemy_id])
        for gx, gy, color, title in (
            (px, py, COLORS["accent"], st.country["name"]),
            (ex, ey, COLORS["red"], enemy["name"]),
        ):
            x, y = ox + gx, oy + h - gy
            r = dp(5)
            self._layer.add(Color(*rgba("#07131f")))
            self._layer.add(Ellipse(pos=(x - r - dp(2), y - r - dp(2)),
                                    size=(2 * r + dp(4), 2 * r + dp(4))))
            self._layer.add(Color(*rgba(color)))
            self._layer.add(Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r)))
            draw_text(self._layer, title, x, y - dp(9), size=8.0, bold=True,
                      color=color, anchor="ct")

        # Линия фронта по трём секторам.
        geom = geo.front_geometry(player_id, enemy_id, controls)

        def proj(pt):
            gx, gy = geo.project(view, pt[0], pt[1])
            return ox + gx, oy + h - gy

        pts = [proj(pt) for pt in (geom["line_start"], *geom["points"], geom["line_end"])]
        mid01 = ((pts[1][0] + pts[2][0]) / 2.0, (pts[1][1] + pts[2][1]) / 2.0)
        mid12 = ((pts[2][0] + pts[3][0]) / 2.0, (pts[2][1] + pts[3][1]) / 2.0)
        segments = (
            (pts[0], mid01, _control_color(controls[0])),
            (mid01, mid12, _control_color(controls[1])),
            (mid12, pts[4], _control_color(controls[2])),
        )
        for a, b, _color in segments:
            self._layer.add(Color(*rgba("#07131f")))
            self._layer.add(Line(points=[a[0], a[1], b[0], b[1]], width=dp(9)))
        for a, b, color in segments:
            self._layer.add(Color(*rgba(color)))
            self._layer.add(Line(points=[a[0], a[1], b[0], b[1]], width=dp(5)))

        axis = geom["axis"]
        axis_len = (axis[0] ** 2 + axis[1] ** 2) ** 0.5 or 1.0
        ux, uy = axis[0] / axis_len, axis[1] / axis_len
        self._sectors = []
        sector_points = pts[1:4]
        r = dp(17)
        for i, (x, y) in enumerate(sector_points):
            sec = war["sectors"][i]
            control = controls[i]
            color = _control_color(control)
            self._sectors.append((x, y))
            if self.screen.selected_sector == i:
                self._layer.add(Color(*rgba(COLORS["text"])))
                rr = r + dp(4)
                self._layer.add(Line(ellipse=(x - rr, y - rr, 2 * rr, 2 * rr, 0, 360), width=dp(2)))
            self._layer.add(Color(*rgba("#0f1d30")))
            self._layer.add(Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r)))
            self._layer.add(Color(*rgba(color)))
            self._layer.add(Line(ellipse=(x - r, y - r, 2 * r, 2 * r, 0, 360), width=dp(2.5)))
            draw_text(self._layer, f"{ru_number(control, 0)}%", x, y, size=9.0,
                      bold=True, color=color, anchor="cm")
            draw_text(self._layer, f"{int(sec['player'])} / {int(sec['enemy'])}",
                      x, y - r - dp(4), size=8.2, bold=True, color=COLORS["text"], anchor="ct")
            if sec.get("order") == "attack":
                tip = (x + ux * (r + dp(20)), y + uy * (r + dp(20)))
                base = (x + ux * (r + dp(8)), y + uy * (r + dp(8)))
                perp = (-uy, ux)
                self._layer.add(Color(*rgba(COLORS["accent"])))
                self._layer.add(Triangle(points=[
                    tip[0], tip[1],
                    base[0] + perp[0] * dp(6), base[1] + perp[1] * dp(6),
                    base[0] - perp[0] * dp(6), base[1] - perp[1] * dp(6),
                ]))

        # Заголовок и подсказки.
        avg = sum(controls) / len(controls)
        draw_text(self._layer, f"{st.country['name']}  ⚔  {enemy['name']}",
                  ox + dp(10), oy + h - dp(9), size=11.0, bold=True,
                  color=COLORS["text"], anchor="lt")
        draw_text(self._layer, f"Средний контроль фронта: {ru_number(avg, 0)}%  ·  "
                               "в кружке контроль, под ним — наши / противник",
                  ox + dp(10), oy + h - dp(29), size=7.8, color=COLORS["muted"], anchor="lt")
        zoom_pct = int(round(float(self.screen.map_zoom) * 100))
        draw_text(self._layer, f"{zoom_pct}%", ox + w - dp(9), oy + h - dp(9),
                  size=8.0, bold=True, color=COLORS["muted"], anchor="rt")
        draw_text(self._layer, "Коснитесь сектора · Щипок — масштаб · Сдвиг — перетаскивание",
                  ox + dp(9), oy + dp(9), size=8.0, color=COLORS["dim"], anchor="lm")

    # ------------------------------------------------------------------ масштаб
    def _sync_zoom_label(self):
        label = getattr(self.screen, "_map_zoom_label", None)
        if label is None:
            return
        try:
            label.set_text(f"{int(round(float(self.screen.map_zoom) * 100))}%")
        except Exception:
            pass

    def _set_camera(self, zoom, center):
        self.screen.map_zoom = zoom
        self.screen.map_center = center
        self._redraw()
        self._sync_zoom_label()

    def zoom_by(self, factor: float):
        if self.size[0] < dp(40) or self.size[1] < dp(40):
            return
        base = self._current_base()
        _view, zoom, center = geo.zoom_camera(
            base, self.screen.map_zoom, self.screen.map_center, factor, (0.5, 0.5))
        if abs(zoom - self.screen.map_zoom) < 1e-9 and center == self.screen.map_center:
            return
        self._set_camera(zoom, center)

    def reset_zoom(self):
        self._set_camera(1.0, None)

    # ------------------------------------------------------------------ касания
    def _mark_gesture(self, touch):
        touch.ud["kabmin_map_gesture"] = self

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        touch.grab(self)
        self._touches[touch.uid] = (touch.x, touch.y)
        self._touch_objs[touch.uid] = touch
        if len(self._touches) == 1:
            self._tap_start = (touch.x, touch.y)
            self._gesture_moved = False
            if float(self.screen.map_zoom) > 1.001:
                self._mark_gesture(touch)
        else:
            self._tap_start = None
            self._gesture_moved = True
            for obj in list(self._touch_objs.values()):
                self._mark_gesture(obj)
        return True

    def on_touch_move(self, touch):
        if touch.uid not in self._touches:
            return False
        old = self._touches[touch.uid]
        new = (touch.x, touch.y)
        w = max(float(self.size[0]), 1.0)
        h = max(float(self.size[1]), 1.0)
        if len(self._touches) >= 2:
            self._gesture_moved = True
            other_uid = next(uid for uid in self._touches if uid != touch.uid)
            other = self._touches[other_uid]
            old_dist = math.hypot(old[0] - other[0], old[1] - other[1])
            new_dist = math.hypot(new[0] - other[0], new[1] - other[1])
            old_mid = ((old[0] + other[0]) / 2.0, (old[1] + other[1]) / 2.0)
            new_mid = ((new[0] + other[0]) / 2.0, (new[1] + other[1]) / 2.0)
            ratio = new_dist / old_dist if old_dist > 1.0 else 1.0
            anchor = ((old_mid[0] - self.x) / w, ((self.y + h) - old_mid[1]) / h)
            base = self._current_base()
            _view, zoom, center = geo.zoom_camera(
                base, self.screen.map_zoom, self.screen.map_center, ratio, anchor)
            dx = new_mid[0] - old_mid[0]
            dy = -(new_mid[1] - old_mid[1])
            _view, zoom, center = geo.pan_camera(base, zoom, center, dx, dy)
            self._touches[touch.uid] = new
            self._set_camera(zoom, center)
            return True
        self._touches[touch.uid] = new
        if float(self.screen.map_zoom) > 1.001:
            start = self._tap_start
            if start is not None and not self._gesture_moved:
                if math.hypot(touch.x - start[0], touch.y - start[1]) > dp(6):
                    self._gesture_moved = True
            if self._gesture_moved:
                dx = touch.x - old[0]
                dy = -(touch.y - old[1])
                if dx or dy:
                    base = self._current_base()
                    _view, zoom, center = geo.pan_camera(
                        base, self.screen.map_zoom, self.screen.map_center, dx, dy)
                    self._set_camera(zoom, center)
        else:
            start = self._tap_start
            if start is not None and not self._gesture_moved:
                if math.hypot(touch.x - start[0], touch.y - start[1]) > dp(11):
                    self._gesture_moved = True
        return True

    def on_touch_up(self, touch):
        if touch.uid not in self._touches:
            return False
        self._touches.pop(touch.uid, None)
        self._touch_objs.pop(touch.uid, None)
        try:
            touch.ungrab(self)
        except Exception:
            pass
        if self._touches:
            self._tap_start = None
            return True
        rec = self._tap_start
        self._tap_start = None
        if rec is not None and not self._gesture_moved and self.collide_point(*touch.pos):
            dx = touch.x - rec[0]
            dy = touch.y - rec[1]
            if math.hypot(dx, dy) <= dp(11):
                self._handle_tap(touch.x, touch.y)
        return True

    def _handle_tap(self, tx, ty):
        screen = self.screen
        w, h = self.size
        if self._mode == "focus":
            best = None
            for i, (sx, sy) in enumerate(self._sectors):
                d = ((tx - sx) ** 2 + (ty - sy) ** 2) ** 0.5
                if d <= dp(26) and (best is None or d < best[0]):
                    best = (d, i)
            if best is not None:
                screen.select_sector(best[1])
            return
        base = self._current_base()
        view = geo.map_view(base, screen.map_zoom, screen.map_center)
        lon, lat = geo.unproject(view, tx - self.x, (self.y + h) - ty)
        cid = geo.find_playable_at(lon, lat)
        screen.select_map_country(cid)


# ====================================================================== вкладка
def render_map(screen) -> None:
    st = screen.state
    box = screen.box
    if screen.selected_war_id is not None and st.war_by_id(screen.selected_war_id) is None:
        screen.selected_war_id = None
    if screen.selected_sector not in (0, 1, 2):
        screen.selected_sector = 1
    war = st.war_by_id(screen.selected_war_id) if screen.selected_war_id is not None else None
    if war is not None:
        screen.map_selected_country = war["enemy_id"]
    mode = "focus" if war is not None else "world"
    if getattr(screen, "map_mode", None) != mode:
        screen.map_mode = mode
        screen.map_zoom = 1.0
        screen.map_center = None

    sub_text = (f"Театр военных действий: {st.country['name']} — {get_country(war['enemy_id'])['name']}"
                if war is not None else
                f"Активных войн: {len(st.wars)}  ·  выберите страну на карте или откройте фронт")
    box.add_widget(section_head("Карта мира", sub_text))

    if st.wars:
        box.add_widget(LineLabel("ФРОНТЫ:", size=8.5, bold=True, color=COLORS["muted"]))
        items = []
        for w in st.wars:
            enemy = get_country(w["enemy_id"])
            active = war is not None and w["id"] == war["id"]
            items.append(AutoBtn(
                f"⚔ {enemy['name']} · {ru_number(st.war_sector_avg(w), 0)}%",
                on_press=lambda wid=w["id"]: screen.select_war(wid),
                style=_style(active), size=9, bold=active, min_width=86, height=34))
        if war is not None:
            items.append(AutoBtn("Вся карта", on_press=lambda: screen.select_war(None),
                                 style=_style(False), size=9, min_width=70, height=34))
        box.add_widget(ChipRow(height=38, spacing=6, items=items))

    map_h = dp(272) if screen._wide else dp(250)
    map_view = MapView(screen, height=map_h)
    screen._map_view = map_view
    zoom_row = hbox(spacing=5, height=dp(34))
    zoom_row.add_widget(LineLabel("Масштаб карты", size=8.6, color=COLORS["muted"],
                                  size_hint_x=1))
    zoom_row.add_widget(Btn("−", on_press=lambda *_: map_view.zoom_by(1 / 1.4),
                            kind="dark", size=11, bold=True, height=32, width=34))
    zoom_lbl = LineLabel(f"{int(round(screen.map_zoom * 100))}%", size=9.5, bold=True,
                         color=COLORS["accent"], size_hint_x=None, width=dp(50),
                         align="center")
    screen._map_zoom_label = zoom_lbl
    zoom_row.add_widget(zoom_lbl)
    zoom_row.add_widget(Btn("+", on_press=lambda *_: map_view.zoom_by(1.4),
                            kind="dark", size=11, bold=True, height=32, width=34))
    zoom_row.add_widget(Btn("Сброс", on_press=lambda *_: map_view.reset_zoom(),
                            kind="dark", size=8.6, height=32, width=58))
    box.add_widget(zoom_row)
    map_panel = Panel(bg=MAP_BG, border=COLORS["border"], radius=11,
                      padding=0, spacing=0)
    map_panel.add_widget(map_view)
    box.add_widget(map_panel)

    if war is not None:
        _war_panel(screen, war)
    else:
        _country_panel(screen)
    _army_panel(screen)


def _war_panel(screen, war: dict) -> None:
    st = screen.state
    enemy = get_country(war["enemy_id"])
    avg = st.war_sector_avg(war)
    ours, theirs = st.war_sector_totals(war)
    support = float(war.get("support", 50.0))
    months = int(war.get("months", 0))
    peace_result = st.war_peace_result(war)
    peace_label = RESULT_LABELS.get(peace_result, peace_result)
    color_key = RESULT_COLORS.get(peace_result, "accent")
    peace_color = COLORS.get(color_key, COLORS["accent"])

    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(10, 8, 10, 10), spacing=6)
    panel.add_widget(WLabel(f"Фронт: {st.country['name']} — {enemy['name']}", size=12.5, bold=True))
    panel.add_widget(Btn(f"Предложить мир · {PEACE_PC} ПК",
                         on_press=lambda *_: screen.on_war_peace(war["id"]),
                         kind=("success" if peace_result == "peace_good" else "dark"),
                         size=9.3, bold=True, height=38, width=dp(178)))

    chips = ChipRow(height=30, spacing=5, items=[
        Chip(f"Контроль фронта: {ru_number(avg, 0)}%", fg=_control_color(avg), bg=COLORS["panel2"], size=7.8),
        Chip(f"Наши: {ours} · враг: {theirs}", fg=COLORS["text_soft"], bg=COLORS["panel2"], size=7.8),
        Chip(f"Идёт месяцев: {months}", fg=COLORS["text_soft"], bg=COLORS["panel2"], size=7.8),
        Chip(f"Условия мира: {peace_label}", fg=peace_color, bg=COLORS["panel2"], size=7.8),
    ])
    panel.add_widget(chips)

    sup_color = (COLORS["green"] if support >= 55 else
                 (COLORS["accent"] if support >= 35 else COLORS["red"]))
    sup_head = hbox(spacing=6)
    sup_head.add_widget(LineLabel("Поддержка войны", size=8.5, color=COLORS["muted"], size_hint_x=1))
    sup_head.add_widget(LineLabel(f"{ru_number(support, 0)}%", size=8.5, bold=True, color=sup_color,
                                  size_hint_x=None, width=dp(42), align="right"))
    panel.add_widget(sup_head)
    panel.add_widget(Bar(value=support, color=sup_color, bg=COLORS["panel2"], thickness=6,
                         animate=True))

    if ours == 0:
        warn_text = (f"На фронте нет ваших дивизий. В резерве {st.army_reserve} — "
                     "нажмите «+» на нужном секторе, иначе противник будет наступать без сопротивления."
                     if st.army_reserve > 0 else
                     "На фронте и в резерве нет дивизий — нанимайте новые в Генеральном штабе ниже.")
        panel.add_widget(WLabel(warn_text, size=8.8, bold=True, color=COLORS["orange"]))

    use_grid = getattr(screen, "sector_cols", 1) >= 3
    if use_grid:
        sectors_box = grid_container(3, spacing=5)
    else:
        sectors_box = vbox(spacing=8)
    for idx, sec in enumerate(war["sectors"]):
        sector = _sector_card(screen, war, idx, sec)
        sectors_box.add_widget(sector)
    if use_grid:
        for _ in range((3 - len(war["sectors"]) % 3) % 3):
            sectors_box.add_widget(Widget(size_hint_y=None, height=dp(1)))
    panel.add_widget(sectors_box)

    panel.add_widget(WLabel(
        "◀ ▶ — перебросить дивизию между секторами  ·  − в резерв  ·  + из резерва. "
        "«Наступление» двигает фронт к столице противника, «Оборона» снижает потери. "
        f"Победа при контроле {ru_number(WAR_VICTORY_CONTROL, 0)}%, поражение — "
        f"при {ru_number(WAR_DEFEAT_CONTROL, 0)}% и ниже.",
        size=8.5, color=COLORS["dim"]))
    screen.box.add_widget(panel)


def _sector_card(screen, war: dict, idx: int, sec: dict) -> Panel:
    st = screen.state
    selected = screen.selected_sector == idx
    bg = COLORS["card"]
    border = COLORS["accent"] if selected else COLORS["border_light"]
    panel = Panel(bg=bg, border=border, radius=10, padding=(9, 7, 9, 8), spacing=5)
    control = float(sec.get("control", 50.0))
    color = _control_color(control)

    top = hbox(spacing=5)
    top.add_widget(LineLabel(geo.SECTOR_NAMES[idx], size=9.8, bold=True,
                             color=COLORS["text"], size_hint_x=1))
    top.add_widget(LineLabel(f"{ru_number(control, 0)}%", size=10.5, bold=True, color=color,
                             size_hint_x=None, width=dp(44), align="right"))
    panel.add_widget(top)
    panel.add_widget(Bar(value=control, color=color, bg=COLORS["panel2"], thickness=6,
                         animate=True))

    counts = hbox(spacing=4)
    counts.add_widget(LineLabel(f"Наши: {int(sec.get('player', 0))}", size=9.3, bold=True,
                                color=COLORS["blue"], size_hint_x=1))
    counts.add_widget(LineLabel(f"Противник: {int(sec.get('enemy', 0))}", size=9.3, bold=True,
                                color=COLORS["red"], size_hint_x=1, align="right"))
    panel.add_widget(counts)

    current_order = sec.get("order", "defend")
    order_row = hbox(spacing=5)
    for order in ("defend", "attack"):
        active = current_order == order
        if active and order == "attack":
            style = {"bg": COLORS["blue"], "hover": "#2b86cf", "fg": "#ffffff",
                     "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]}
        elif active:
            style = {"bg": COLORS["card2"], "hover": COLORS["card_hover"], "fg": COLORS["accent"],
                     "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]}
        else:
            style = {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
                     "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]}
        order_row.add_widget(Btn(
            ORDER_LABELS[order],
            on_press=lambda wid=war["id"], i=idx, o=order: screen.on_war_order(wid, i, o),
            style=style, size=8.8, bold=active, height=34, size_hint_x=1))
    panel.add_widget(order_row)

    player = int(sec.get("player", 0))
    move = hbox(spacing=4)

    def small(text: str, command, enabled: bool):
        btn = Btn(text, on_press=lambda *_: command(), kind="dark", size=10.5, bold=True,
                  height=34, size_hint_x=1)
        if not enabled:
            btn.set_enabled(False)
        move.add_widget(btn)

    small("◀", lambda wid=war["id"], i=idx: screen.on_war_move(wid, i, i - 1),
          player > 0 and idx > 0)
    small("−", lambda wid=war["id"], i=idx: screen.on_war_move(wid, i, -1), player > 0)
    small("+", lambda wid=war["id"], i=idx: screen.on_war_move(wid, -1, i), st.army_reserve > 0)
    small("▶", lambda wid=war["id"], i=idx: screen.on_war_move(wid, i, i + 1),
          player > 0 and idx < len(war["sectors"]) - 1)
    panel.add_widget(move)
    return panel


def _country_panel(screen) -> None:
    st = screen.state
    cid = screen.map_selected_country
    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(10, 8, 10, 10), spacing=6)

    if cid is None:
        panel.add_widget(WLabel("Выберите страну на карте", size=12.5, bold=True))
        panel.add_widget(WLabel(
            "Коснитесь государства на карте мира — откроется досье с оценкой его армии и "
            f"кнопкой «Объявить войну» ({WAR_DECLARE_PC} ПК). Война сразу бьёт по одобрению и "
            "стабильности, увеличивает расходы бюджета и замедляет рост экономики.",
            size=9.5, color=COLORS["text_soft"]))
        screen.box.add_widget(panel)
        return

    if cid == st.country_id:
        panel.add_widget(WLabel(f"{st.country['name']} — ваша страна", size=12.5, bold=True,
                                color=COLORS["accent"]))
        panel.add_widget(WLabel(
            f"Всего дивизий: {st.army_total()}  ·  в резерве: {st.army_reserve}  ·  "
            f"боеготовность: {quality_rating(st.army_quality())}/100 "
            f"({quality_word(st.army_quality())}). Выберите на карте другую страну, чтобы "
            "открыть её досье и при необходимости объявить войну.",
            size=9.5, color=COLORS["text_soft"]))
        screen.box.add_widget(panel)
        return

    country = get_country(cid)
    panel.add_widget(WLabel(f"{country['name']}  ·  {country['leader_title']}",
                            size=12.5, bold=True))
    panel.add_widget(Btn(f"Объявить войну · {WAR_DECLARE_PC} ПК",
                         on_press=lambda *_: screen.on_declare_war(cid),
                         kind="danger", size=9.3, bold=True, height=38, width=dp(190)))

    quality = 0.35 + 0.0065 * float(country["indices"].get("security", 50.0))
    panel.add_widget(ChipRow(height=30, spacing=5, items=[
        Chip(f"Армия: ~{enemy_army_total(cid)} дивизий", fg=COLORS["red"], bg=COLORS["panel2"], size=7.8),
        Chip(f"Безопасность: {ru_number(country['indices'].get('security', 50), 0)}",
             fg=COLORS["text_soft"], bg=COLORS["panel2"], size=7.8),
        Chip(f"Боеготовность: ~{quality_rating(quality)}/100", fg=COLORS["text_soft"],
             bg=COLORS["panel2"], size=7.8),
        Chip(f"ВВП: {fmt_money(country['gdp'])}", fg=COLORS["text_soft"], bg=COLORS["panel2"], size=7.8),
        Chip(f"Население: {ru_number(country['population'], 1)} млн", fg=COLORS["text_soft"],
             bg=COLORS["panel2"], size=7.8),
    ]))
    panel.add_widget(WLabel(
        f"Последствия войны: одобрение −2,5 п.п., стабильность −1,5 п.п.; каждая активная война "
        f"добавляет {ru_number(WAR_SPEND_PCT, 1)}% ВВП расходов в год и отнимает "
        f"{ru_number(WAR_GROWTH_DRAG, 2)} п.п. потенциального роста. Противник выставит "
        "войска на трёх секторах фронта.",
        size=8.5, color=COLORS["muted"]))
    screen.box.add_widget(panel)


def _army_panel(screen) -> None:
    st = screen.state
    bp = st.budget_preview()
    total = st.army_total()
    reserve = st.army_reserve
    quality = st.army_quality()
    rating = quality_rating(quality)

    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(10, 8, 10, 10), spacing=6)
    panel.add_widget(LineLabel("Генеральный штаб", size=12.5, bold=True, color=COLORS["text"]))

    rating_color = COLORS["green"] if rating >= 65 else (COLORS["accent"] if rating >= 52 else COLORS["orange"])
    cells = [
        ("Всего дивизий", str(total), COLORS["text"], "армия страны"),
        ("В резерве", str(reserve), COLORS["accent"], "готовы к отправке на фронт"),
        ("На фронтах", str(total - reserve), COLORS["blue"], "заняты в боях"),
        ("Боеготовность", f"{rating} / 100", rating_color, quality_word(quality)),
        ("Расходы на войны", f"{fmt_money(bp['war_spend'])}/мес",
         COLORS["red"] if st.wars else COLORS["muted"],
         f"активных войн: {len(st.wars)}  ·  {ru_number(WAR_GROWTH_DRAG, 2)} п.п. роста за войну"),
        ("Новобранцы", f"{len(st.recruits)} в подготовке",
         COLORS["blue"] if st.recruits else COLORS["muted"],
         "прибудут в резерв в конце месяца" if st.recruits else "набор открыт"),
    ]
    cols = 3 if getattr(screen, "sector_cols", 1) >= 3 else 2
    grid = grid_container(cols, spacing=5)
    tiles = [info_tile(label, value, sub, value_color=color, value_size=11.2,
                       padding=(8, 6, 8, 6), sub_size=7.8)
             for label, value, color, sub in cells]
    add_grid_tiles(grid, tiles, cols)
    panel.add_widget(grid)

    panel.add_widget(Btn(f"Набрать дивизию · {RECRUIT_PC} ПК · {fmt_money(st.division_cost())}",
                         on_press=lambda *_: screen.on_recruit(),
                         kind="blue", size=9.3, bold=True, height=38, width=dp(250)))
    note_text = ("Дивизия встанет в резерв в конце месяца и её можно будет перебросить на фронт."
                 if not st.recruits else
                 f"В подготовке: {len(st.recruits)} — пополнят резерв в конце месяца.")
    panel.add_widget(WLabel(note_text, size=8.5, color=COLORS["muted"]))

    if st.wars_finished:
        panel.add_widget(LineLabel("ИСТОРИЯ ВОЙН", size=8.5, bold=True, color=COLORS["muted"]))
        for rec in reversed(st.wars_finished[-5:]):
            color_key = RESULT_COLORS.get(rec["result"], "accent")
            color = COLORS.get(color_key, COLORS["accent"])
            row = hbox(spacing=6)
            row.add_widget(LineLabel(f"⚔ {rec['enemy_name']} — {rec['result_label']}",
                                     size=8.8, bold=True, color=color, size_hint_x=1))
            months = int(rec.get("months", 0))
            row.add_widget(LineLabel(
                f"{short_month_label(rec['ended_turn'])}  ·  {months} "
                f"{ru_plural(months, 'месяц', 'месяца', 'месяцев')}",
                size=8.3, color=COLORS["muted"], size_hint_x=None, width=dp(122), align="right"))
            panel.add_widget(row)
    screen.box.add_widget(panel)
