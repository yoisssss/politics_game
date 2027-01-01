"""Вкладка «Карта мира»: обзорная карта, фронты, секторы и управление войсками."""

from __future__ import annotations

import tkinter as tk

from . import geo
from .countries import get_country
from .theme import COLORS, f
from .utils import fmt_money, ru_number, ru_plural, short_month_label
from .warfare import (
    ORDER_LABELS, PEACE_BAD_LINE, PEACE_GOOD_LINE, PEACE_PC, RECRUIT_PC,
    RESULT_COLORS, RESULT_LABELS, WAR_DECLARE_PC, WAR_DEFEAT_CONTROL,
    WAR_GROWTH_DRAG, WAR_SPEND_PCT, WAR_VICTORY_CONTROL,
    enemy_army_total, quality_rating, quality_word,
)
from .widgets import Bar, Btn, autowrap

MAP_HEIGHT = 330

SHORT_NAMES = {
    "russia": "Россия", "usa": "США", "china": "Китай", "germany": "Германия",
    "france": "Франция", "uk": "Британия", "japan": "Япония", "india": "Индия",
    "brazil": "Бразилия", "turkey": "Турция", "kazakhstan": "Казахстан",
    "poland": "Польша", "korea": "Ю. Корея", "canada": "Канада",
    "australia": "Австралия", "argentina": "Аргентина",
}


def _control_color(control: float) -> str:
    if control >= PEACE_GOOD_LINE:
        return COLORS["green"]
    if control <= PEACE_BAD_LINE:
        return COLORS["red"]
    return COLORS["accent"]


# ====================================================================== отрисовка карты
def _legend(canvas: tk.Canvas, w: int) -> None:
    x = 12
    for color, label in (
        (COLORS["accent"], "ваша страна"),
        (COLORS["red"], "противник"),
        ("#2c4a75", "выбрана"),
        ("#1a3050", "другие страны"),
    ):
        canvas.create_rectangle(x, 12, x + 9, 21, fill=color, outline="")
        canvas.create_text(x + 13, 16, anchor="w", text=label, fill=COLORS["muted"], font=f(7))
        x += 24 + len(label) * 5


def _polygon_color(cid: str | None, player: str, enemies: set[str], selected: str | None) -> tuple[str, str]:
    if cid == player:
        return "#6d5515", COLORS["accent"]
    if cid in enemies:
        return "#5c2029", COLORS["red"]
    if cid == selected:
        return "#26466f", "#9cc7ff"
    if cid is not None:
        return "#1a3050", "#2f4d78"
    return "#12233a", "#1c3150"


def _draw_polygons(canvas: tk.Canvas, view: dict, st, selected: str | None, only_visible: bool) -> None:
    player = st.country_id
    enemies = {war["enemy_id"] for war in st.wars}
    lon0, lat0, lon1, lat1 = geo.view_bounds(view)
    for iso, ring, bbox in geo.all_polygons():
        if only_visible and (bbox[2] < lon0 or bbox[0] > lon1 or bbox[3] < lat0 or bbox[1] > lat1):
            continue
        cid = geo.COUNTRY_BY_ISO.get(iso)
        fill, outline = _polygon_color(cid, player, enemies, selected)
        coords: list[float] = []
        for lon, lat in ring:
            x, y = geo.project(view, lon, lat)
            coords.extend((x, y))
        if len(coords) >= 6:
            canvas.create_polygon(*coords, fill=fill, outline=outline, width=1)


def _draw_world(canvas: tk.Canvas, screen) -> None:
    st = screen.state
    w = max(canvas.winfo_width(), 200)
    h = max(canvas.winfo_height(), 120)
    base = geo.make_world_view(w, h)
    view = geo.map_view(base, screen.map_zoom, screen.map_center)
    screen.map_sector_points = []
    canvas.delete("all")
    canvas.create_rectangle(0, 0, w, h, fill="#07131f", outline="")
    for lon in range(-150, 180, 30):
        x, _ = geo.project(view, lon, 0)
        canvas.create_line(x, 0, x, h, fill="#0c2136")
    for lat in range(-30, 90, 30):
        _, y = geo.project(view, 0, lat)
        canvas.create_line(0, y, w, y, fill="#0c2136")
    selected = screen.map_selected_country
    _draw_polygons(canvas, view, st, selected, only_visible=False)
    enemies = {war["enemy_id"] for war in st.wars}
    player = st.country_id
    for cid, (lon, lat) in geo.LABEL_POINTS.items():
        x, y = geo.project(view, lon, lat)
        if not (-30 < x < w + 30 and 0 < y < h):
            continue
        if cid == player:
            color = COLORS["accent"]
        elif cid in enemies:
            color = COLORS["red"]
        elif cid == selected:
            color = "#d7e7ff"
        else:
            color = COLORS["text_soft"]
        canvas.create_text(x, y, text=SHORT_NAMES[cid], fill=color, font=f(8, "bold"))
    _legend(canvas, w)
    canvas.create_text(10, h - 8, anchor="sw",
                       text="Кликните по стране, чтобы открыть досье  ·  колесо — масштаб  ·  "
                            "перетаскивание — сдвиг",
                       fill=COLORS["muted"], font=f(8))


def _draw_focus(canvas: tk.Canvas, screen, war: dict) -> None:
    st = screen.state
    player_id = st.country_id
    enemy_id = war["enemy_id"]
    enemy = get_country(enemy_id)
    w = max(canvas.winfo_width(), 200)
    h = max(canvas.winfo_height(), 120)
    controls = [float(sec["control"]) for sec in war["sectors"]]
    base = geo.make_focus_view(player_id, enemy_id, controls, w, h)
    view = geo.map_view(base, screen.map_zoom, screen.map_center)
    canvas.delete("all")
    canvas.create_rectangle(0, 0, w, h, fill="#07131f", outline="")
    _draw_polygons(canvas, view, st, None, only_visible=True)

    # Подписи видимых стран (кроме участников — их подпишем у столиц).
    for cid, (lon, lat) in geo.LABEL_POINTS.items():
        if cid in (player_id, enemy_id):
            continue
        x, y = geo.project(view, lon, lat)
        if 0 < x < w and 0 < y < h:
            canvas.create_text(x, y, text=SHORT_NAMES[cid], fill=COLORS["dim"], font=f(7))

    # Столицы.
    px, py = geo.project(view, *geo.CAPITALS[player_id])
    ex, ey = geo.project(view, *geo.CAPITALS[enemy_id])
    for x, y, color, title in (
        (px, py, COLORS["accent"], st.country["name"]),
        (ex, ey, COLORS["red"], enemy["name"]),
    ):
        canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=color, outline="#07131f", width=2)
        canvas.create_text(x, y + 15, text=title, fill=color, font=f(8, "bold"))

    # Линия фронта по трём секторам (координаты из geo переводим в пиксели).
    geom = geo.front_geometry(player_id, enemy_id, controls)
    pts = [geo.project(view, *pt)
           for pt in (geom["line_start"], *geom["points"], geom["line_end"])]
    mid01 = ((pts[1][0] + pts[2][0]) / 2.0, (pts[1][1] + pts[2][1]) / 2.0)
    mid12 = ((pts[2][0] + pts[3][0]) / 2.0, (pts[2][1] + pts[3][1]) / 2.0)
    segments = (
        (pts[0], mid01, _control_color(controls[0])),
        (mid01, mid12, _control_color(controls[1])),
        (mid12, pts[4], _control_color(controls[2])),
    )
    for a, b, _color in segments:
        canvas.create_line(a[0], a[1], b[0], b[1], fill="#07131f", width=9)
    for a, b, color in segments:
        canvas.create_line(a[0], a[1], b[0], b[1], fill=color, width=5, capstyle="round")

    points = pts[1:4]
    screen.map_sector_points = list(points)
    # Направление «к противнику» на экране: ось lon/lat проецируется с инверсией Y.
    axis = (geom["axis"][0], -geom["axis"][1])
    axis_len = (axis[0] ** 2 + axis[1] ** 2) ** 0.5 or 1.0
    axis = (axis[0] / axis_len, axis[1] / axis_len)
    for i, (x, y) in enumerate(points):
        sec = war["sectors"][i]
        control = controls[i]
        color = _control_color(control)
        selected = screen.selected_sector == i
        r = 19
        tag = f"sector_{i}"
        if selected:
            canvas.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5,
                               outline=COLORS["text"], width=2)
        canvas.create_oval(x - r, y - r, x + r, y + r, fill="#0f1d30",
                           outline=color, width=3, tags=(tag,))
        canvas.create_text(x, y - 2, text=f"{ru_number(control, 0)}%", fill=color,
                           font=f(9, "bold"), tags=(tag,))
        canvas.create_text(x, y + r + 9, text=f"{int(sec['player'])} / {int(sec['enemy'])}",
                           fill=COLORS["text"], font=f(8, "bold"), tags=(tag,))
        if sec.get("order") == "attack":
            tip_x = x + axis[0] * (r + 20)
            tip_y = y + axis[1] * (r + 20)
            base_x = x + axis[0] * (r + 8)
            base_y = y + axis[1] * (r + 8)
            perp_x, perp_y = -axis[1], axis[0]
            canvas.create_polygon(
                tip_x, tip_y,
                base_x + perp_x * 6, base_y + perp_y * 6,
                base_x - perp_x * 6, base_y - perp_y * 6,
                fill=COLORS["accent"], outline="#07131f", width=2,
            )

    avg = sum(controls) / len(controls)
    canvas.create_text(12, 10, anchor="nw",
                       text=f"{st.country['name']}  ⚔  {enemy['name']}",
                       fill=COLORS["text"], font=f(12, "bold"))
    canvas.create_text(12, 34, anchor="nw",
                       text=f"Средний контроль фронта: {ru_number(avg, 0)}%  ·  "
                            "в кружке контроль, под ним — наши / противник",
                       fill=COLORS["muted"], font=f(8))
    canvas.create_text(w - 12, h - 8, anchor="se",
                       text="Клик по сектору — выбрать карточку  ·  колесо — масштаб  ·  сдвиг — перетаскивание",
                       fill=COLORS["dim"], font=f(8))


def _redraw_map(screen, canvas: tk.Canvas) -> None:
    try:
        if not canvas.winfo_exists():
            return
    except tk.TclError:
        return
    st = screen.state
    war = st.war_by_id(screen.selected_war_id) if screen.selected_war_id is not None else None
    mode = "focus" if war is not None else "world"
    if getattr(screen, "map_mode", None) != mode:
        screen.map_mode = mode
        screen.map_zoom = 1.0
        screen.map_center = None
    if war is not None:
        _draw_focus(canvas, screen, war)
    else:
        _draw_world(canvas, screen)
    _update_zoom_label(screen)


def _update_zoom_label(screen) -> None:
    label = getattr(screen, "map_zoom_label", None)
    if label is None:
        return
    try:
        if label.winfo_exists():
            label.configure(text=f"{int(round(float(screen.map_zoom) * 100))}%")
    except tk.TclError:
        pass


def _map_base(screen, canvas: tk.Canvas):
    w = max(canvas.winfo_width(), 10)
    h = max(canvas.winfo_height(), 10)
    st = screen.state
    war = st.war_by_id(screen.selected_war_id) if screen.selected_war_id is not None else None
    if war is not None:
        controls = [float(sec["control"]) for sec in war["sectors"]]
        return geo.make_focus_view(st.country_id, war["enemy_id"], controls, w, h), war
    return geo.make_world_view(w, h), None


def _zoom_map_at(screen, canvas: tk.Canvas, factor: float, anchor: tuple[float, float]) -> None:
    try:
        if canvas is None or not canvas.winfo_exists():
            return
    except tk.TclError:
        return
    base, _war = _map_base(screen, canvas)
    _view, zoom, center = geo.zoom_camera(
        base, screen.map_zoom, screen.map_center, factor, anchor)
    if abs(zoom - screen.map_zoom) < 1e-9 and center == screen.map_center:
        return
    screen.map_zoom = zoom
    screen.map_center = center
    _redraw_map(screen, canvas)


def _zoom_map_by(screen, factor: float) -> None:
    _zoom_map_at(screen, screen.map_canvas, factor, (0.5, 0.5))


def _reset_map_zoom(screen) -> None:
    canvas = screen.map_canvas
    try:
        if canvas is None or not canvas.winfo_exists():
            return
    except tk.TclError:
        return
    screen.map_zoom = 1.0
    screen.map_center = None
    _redraw_map(screen, canvas)


def _on_map_wheel(screen, canvas: tk.Canvas, event, direction: int | None = None) -> str:
    try:
        if not canvas.winfo_exists():
            return "break"
    except tk.TclError:
        return "break"
    delta = getattr(event, "delta", 0)
    if direction is not None:
        steps = float(direction)
    elif delta:
        steps = float(delta) / 120.0
        if abs(steps) < 0.08:
            steps = 0.08 if steps > 0 else -0.08
    else:
        return "break"
    w = max(canvas.winfo_width(), 10)
    h = max(canvas.winfo_height(), 10)
    anchor = (max(0.0, min(1.0, event.x / w)), max(0.0, min(1.0, event.y / h)))
    _zoom_map_at(screen, canvas, 1.2 ** steps, anchor)
    return "break"


def _on_map_press(screen, canvas: tk.Canvas, event) -> None:
    screen._map_drag_start = (event.x, event.y)
    screen._map_drag_last = (event.x, event.y)
    screen._map_dragged = False


def _schedule_map_redraw(screen, canvas: tk.Canvas) -> None:
    if getattr(screen, "_map_redraw_job", None) is not None:
        return

    def _run():
        screen._map_redraw_job = None
        _redraw_map(screen, canvas)

    try:
        screen._map_redraw_job = canvas.after(16, _run)
    except tk.TclError:
        screen._map_redraw_job = None


def _on_map_motion(screen, canvas: tk.Canvas, event) -> None:
    start = getattr(screen, "_map_drag_start", None)
    if start is None:
        return
    if not getattr(screen, "_map_dragged", False):
        if abs(event.x - start[0]) + abs(event.y - start[1]) <= 4:
            return
        screen._map_dragged = True
    last = screen._map_drag_last
    dx = event.x - last[0]
    dy = event.y - last[1]
    screen._map_drag_last = (event.x, event.y)
    if dx == 0 and dy == 0:
        return
    base, _war = _map_base(screen, canvas)
    _view, zoom, center = geo.pan_camera(
        base, screen.map_zoom, screen.map_center, dx, dy)
    if center == screen.map_center:
        return
    screen.map_zoom = zoom
    screen.map_center = center
    _schedule_map_redraw(screen, canvas)


def _on_map_release(screen, canvas: tk.Canvas, event) -> None:
    start = getattr(screen, "_map_drag_start", None)
    dragged = bool(getattr(screen, "_map_dragged", False))
    screen._map_drag_start = None
    screen._map_drag_last = None
    screen._map_dragged = False
    if dragged:
        _redraw_map(screen, canvas)
    elif start is not None:
        _on_map_click(screen, canvas, event)


def _on_map_click(screen, canvas: tk.Canvas, event) -> None:
    if event is None:
        return
    st = screen.state
    war = st.war_by_id(screen.selected_war_id) if screen.selected_war_id is not None else None
    if war is not None:
        best = None
        for idx, (sx, sy) in enumerate(getattr(screen, "map_sector_points", [])):
            d = ((event.x - sx) ** 2 + (event.y - sy) ** 2) ** 0.5
            if d <= 30 and (best is None or d < best[0]):
                best = (d, idx)
        if best is not None:
            screen.select_sector(best[1])
        return
    w = max(canvas.winfo_width(), 10)
    h = max(canvas.winfo_height(), 10)
    base = geo.make_world_view(w, h)
    view = geo.map_view(base, screen.map_zoom, screen.map_center)
    lon, lat = geo.unproject(view, event.x, event.y)
    cid = geo.find_playable_at(lon, lat)
    screen.select_map_country(cid)


# ====================================================================== вкладка
def render_map(screen) -> None:
    st = screen.state
    sf = screen.map_scroll
    sf.clear()
    body = sf.inner
    content = tk.Frame(body, bg=COLORS["bg"])
    content.pack(fill="x", padx=(0, 10), pady=(0, 18))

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

    head = tk.Frame(content, bg=COLORS["bg"])
    head.pack(fill="x", pady=(0, 8))
    tk.Label(head, text="Карта мира", bg=COLORS["bg"], fg=COLORS["text"],
             font=f(16, "bold", "Georgia")).pack(side="left")
    sub_text = (f"Театр военных действий: {st.country['name']} — {get_country(war['enemy_id'])['name']}"
                if war is not None else
                f"Активных войн: {len(st.wars)}  ·  выберите страну на карте или откройте фронт")
    tk.Label(head, text=sub_text, bg=COLORS["bg"], fg=COLORS["muted"],
             font=f(8)).pack(side="left", padx=(10, 0), pady=(6, 0))

    zoom_box = tk.Frame(head, bg=COLORS["bg"])
    zoom_box.pack(side="right")
    Btn(zoom_box, "−", lambda: _zoom_map_by(screen, 1.0 / 1.25), kind="dark", size=9,
        bold=True, padx=8, pady=4).pack(side="left", padx=1)
    zoom_label = tk.Label(zoom_box, text=f"{int(round(screen.map_zoom * 100))}%",
                          bg=COLORS["bg"], fg=COLORS["accent"], font=f(9, "bold"),
                          width=5)
    zoom_label.pack(side="left", padx=2)
    screen.map_zoom_label = zoom_label
    Btn(zoom_box, "+", lambda: _zoom_map_by(screen, 1.25), kind="dark", size=9,
        bold=True, padx=8, pady=4).pack(side="left", padx=1)
    Btn(zoom_box, "Сброс", _reset_map_zoom, kind="dark", size=8,
        padx=8, pady=4).pack(side="left", padx=(4, 0))

    if st.wars:
        row = tk.Frame(content, bg=COLORS["bg"])
        row.pack(fill="x", pady=(0, 8))
        tk.Label(row, text="ФРОНТЫ:", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(side="left", padx=(0, 6))
        for w in st.wars:
            enemy = get_country(w["enemy_id"])
            active = war is not None and w["id"] == war["id"]
            btn = Btn(row, f"⚔ {enemy['name']}  ·  {ru_number(st.war_sector_avg(w), 0)}%",
                      lambda wid=w["id"]: screen.select_war(wid), kind="secondary",
                      size=9, bold=active, padx=10, pady=6)
            if active:
                btn._style = {"bg": COLORS["accent"], "hover": COLORS["accent_hover"],
                              "fg": COLORS["accent_text"]}
                btn.configure(bg=btn._style["bg"], fg=btn._style["fg"])
            btn.pack(side="left", padx=(0, 6))
        if war is not None:
            Btn(row, "Вся карта", lambda: screen.select_war(None), kind="dark", size=9,
                padx=10, pady=6).pack(side="right")

    map_panel = tk.Frame(content, bg="#07131f", highlightbackground=COLORS["border"],
                         highlightthickness=1)
    map_panel.pack(fill="x", pady=(0, 10))
    canvas = tk.Canvas(map_panel, height=MAP_HEIGHT, bg="#07131f", highlightthickness=0, bd=0)
    canvas.pack(fill="x", expand=True)
    screen.map_canvas = canvas
    screen._map_drag_start = None
    screen._map_drag_last = None
    screen._map_dragged = False
    canvas.bind("<ButtonPress-1>", lambda e: _on_map_press(screen, canvas, e))
    canvas.bind("<B1-Motion>", lambda e: _on_map_motion(screen, canvas, e))
    canvas.bind("<ButtonRelease-1>", lambda e: _on_map_release(screen, canvas, e))
    canvas.bind("<MouseWheel>", lambda e: _on_map_wheel(screen, canvas, e))
    canvas.bind("<Button-4>", lambda e: _on_map_wheel(screen, canvas, e, 1))
    canvas.bind("<Button-5>", lambda e: _on_map_wheel(screen, canvas, e, -1))
    canvas.bind("<Configure>", lambda e=None: _redraw_map(screen, canvas))
    canvas.after(40, lambda: _redraw_map(screen, canvas))

    if war is not None:
        _war_panel(screen, content, war)
    else:
        _country_panel(screen, content)
    _army_panel(screen, content)
    sf.refresh()


# ====================================================================== панели
def _war_panel(screen, parent: tk.Frame, war: dict) -> None:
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

    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"],
                     highlightthickness=1)
    panel.pack(fill="x", pady=(0, 10))
    inner = tk.Frame(panel, bg=COLORS["panel"])
    inner.pack(fill="x", padx=14, pady=(11, 11))

    top = tk.Frame(inner, bg=COLORS["panel"])
    top.pack(fill="x")
    tk.Label(top, text=f"Фронт: {st.country['name']} — {enemy['name']}", bg=COLORS["panel"],
             fg=COLORS["text"], font=f(13, "bold")).pack(side="left")
    Btn(top, f"Предложить мир · {PEACE_PC} ПК",
        lambda wid=war["id"]: screen.on_war_peace(wid),
        kind=("success" if peace_result == "peace_good" else "dark"),
        size=9, bold=True, padx=12, pady=7).pack(side="right")

    chips = tk.Frame(inner, bg=COLORS["panel"])
    chips.pack(fill="x", pady=(8, 6))
    for text, color in (
        (f"Контроль фронта: {ru_number(avg, 0)}%", _control_color(avg)),
        (f"Наши на фронте: {ours}  ·  противник: {theirs}", COLORS["text_soft"]),
        (f"Идёт месяцев: {months}", COLORS["text_soft"]),
        (f"Условия мира: {peace_label}", peace_color),
    ):
        tk.Label(chips, text=text, bg=COLORS["panel2"], fg=color, font=f(8, "bold"),
                 padx=8, pady=4).pack(side="left", padx=(0, 6))

    sup_row = tk.Frame(inner, bg=COLORS["panel"])
    sup_row.pack(fill="x", pady=(2, 10))
    tk.Label(sup_row, text="Поддержка войны", bg=COLORS["panel"], fg=COLORS["muted"],
             font=f(8)).pack(side="left")
    sup_color = (COLORS["green"] if support >= 55 else
                 (COLORS["accent"] if support >= 35 else COLORS["red"]))
    sup_bar = Bar(sup_row, width=140, height=6, value=support, color=sup_color,
                  bg=COLORS["panel"])
    sup_bar.pack(side="left", fill="x", expand=True, padx=(8, 8))
    tk.Label(sup_row, text=f"{ru_number(support, 0)}%", bg=COLORS["panel"], fg=sup_color,
             font=f(8, "bold")).pack(side="right")

    if ours == 0:
        warn_text = (f"На фронте нет ваших дивизий. В резерве {st.army_reserve} — "
                     "нажмите «+» на нужном секторе, иначе противник будет наступать без сопротивления."
                     if st.army_reserve > 0 else
                     "На фронте и в резерве нет дивизий — нанимайте новые в Генеральном штабе ниже.")
        warn = tk.Label(inner, text=warn_text, bg=COLORS["panel"], fg=COLORS["orange"],
                        font=f(8, "bold"), anchor="w", justify="left")
        warn.pack(fill="x", pady=(0, 8))
        autowrap(warn, inner, padding=4, min_wrap=260)

    grid = tk.Frame(inner, bg=COLORS["panel"])
    grid.pack(fill="x", pady=(2, 8))
    for col in range(3):
        grid.grid_columnconfigure(col, weight=1, uniform="sector")
    for idx, sec in enumerate(war["sectors"]):
        _sector_card(screen, grid, war, idx, sec)

    hint = tk.Label(inner,
                    text="◀ ▶ — перебросить дивизию между секторами  ·  − в резерв  ·  + из резерва. "
                         "«Наступление» двигает фронт к столице противника, «Оборона» снижает потери. "
                         f"Победа при контроле {ru_number(WAR_VICTORY_CONTROL, 0)}%, поражение — "
                         f"при {ru_number(WAR_DEFEAT_CONTROL, 0)}% и ниже.",
                    bg=COLORS["panel"], fg=COLORS["dim"], font=f(8), anchor="w", justify="left")
    hint.pack(fill="x")
    autowrap(hint, inner, padding=4, min_wrap=260)


def _sector_card(screen, parent: tk.Frame, war: dict, idx: int, sec: dict) -> None:
    st = screen.state
    selected = screen.selected_sector == idx
    bg = COLORS["card"]
    border = COLORS["accent"] if selected else COLORS["border_light"]
    card = tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1)
    card.grid(row=0, column=idx, sticky="nsew", padx=3)
    inner = tk.Frame(card, bg=bg)
    inner.pack(fill="x", padx=9, pady=(8, 9))

    control = float(sec.get("control", 50.0))
    color = _control_color(control)
    top = tk.Frame(inner, bg=bg)
    top.pack(fill="x")
    tk.Label(top, text=geo.SECTOR_NAMES[idx], bg=bg, fg=COLORS["text"],
             font=f(9, "bold")).pack(side="left")
    tk.Label(top, text=f"{ru_number(control, 0)}%", bg=bg, fg=color,
             font=f(10, "bold")).pack(side="right")
    Bar(inner, width=110, height=6, value=control, color=color, bg=bg).pack(fill="x", pady=(5, 7))

    counts = tk.Frame(inner, bg=bg)
    counts.pack(fill="x")
    tk.Label(counts, text=f"Наши: {int(sec.get('player', 0))}", bg=bg, fg=COLORS["blue"],
             font=f(9, "bold")).pack(side="left")
    tk.Label(counts, text=f"Противник: {int(sec.get('enemy', 0))}", bg=bg, fg=COLORS["red"],
             font=f(9, "bold")).pack(side="right")

    order_row = tk.Frame(inner, bg=bg)
    order_row.pack(fill="x", pady=(8, 4))
    current_order = sec.get("order", "defend")
    for order in ("defend", "attack"):
        active = current_order == order
        btn = Btn(order_row, ORDER_LABELS[order],
                  lambda wid=war["id"], i=idx, o=order: screen.on_war_order(wid, i, o),
                  kind="secondary", size=8, bold=active, padx=5, pady=5)
        if active:
            if order == "attack":
                btn._style = {"bg": COLORS["blue"], "hover": "#2b86cf", "fg": "#ffffff"}
            else:
                btn._style = {"bg": COLORS["card2"], "hover": COLORS["card_hover"],
                              "fg": COLORS["accent"]}
            btn.configure(bg=btn._style["bg"], fg=btn._style["fg"])
        btn.pack(side="left", fill="x", expand=True, padx=(0, 3 if order == "defend" else 0))

    player = int(sec.get("player", 0))
    move = tk.Frame(inner, bg=bg)
    move.pack(fill="x", pady=(4, 0))

    def small(text: str, command, enabled: bool) -> None:
        btn = Btn(move, text, command, kind="dark", size=8, padx=4, pady=5)
        if not enabled:
            btn.set_enabled(False)
        btn.pack(side="left", fill="x", expand=True, padx=1)

    small("◀", lambda wid=war["id"], i=idx: screen.on_war_move(wid, i, i - 1),
          player > 0 and idx > 0)
    small("−", lambda wid=war["id"], i=idx: screen.on_war_move(wid, i, -1), player > 0)
    small("+", lambda wid=war["id"], i=idx: screen.on_war_move(wid, -1, i), st.army_reserve > 0)
    small("▶", lambda wid=war["id"], i=idx: screen.on_war_move(wid, i, i + 1),
          player > 0 and idx < len(war["sectors"]) - 1)


def _country_panel(screen, parent: tk.Frame) -> None:
    st = screen.state
    cid = screen.map_selected_country
    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"],
                     highlightthickness=1)
    panel.pack(fill="x", pady=(0, 10))
    inner = tk.Frame(panel, bg=COLORS["panel"])
    inner.pack(fill="x", padx=14, pady=(11, 12))

    if cid is None:
        tk.Label(inner, text="Выберите страну на карте", bg=COLORS["panel"], fg=COLORS["text"],
                 font=f(13, "bold")).pack(anchor="w")
        msg = tk.Label(
            inner,
            text="Кликните по государству на карте мира — откроется досье с оценкой его армии и "
                 f"кнопкой «Объявить войну» ({WAR_DECLARE_PC} ПК). Война сразу бьёт по одобрению и "
                 "стабильности, увеличивает расходы бюджета и замедляет рост экономики.",
            bg=COLORS["panel"], fg=COLORS["text_soft"], font=f(9), anchor="w", justify="left")
        msg.pack(fill="x", pady=(6, 0))
        autowrap(msg, inner, padding=4, min_wrap=260)
        return

    if cid == st.country_id:
        tk.Label(inner, text=f"{st.country['name']} — ваша страна", bg=COLORS["panel"],
                 fg=COLORS["accent"], font=f(13, "bold")).pack(anchor="w")
        msg = tk.Label(
            inner,
            text=f"Всего дивизий: {st.army_total()}  ·  в резерве: {st.army_reserve}  ·  "
                 f"боеготовность: {quality_rating(st.army_quality())}/100 "
                 f"({quality_word(st.army_quality())}). Выберите на карте другую страну, чтобы "
                 "открыть её досье и при необходимости объявить войну.",
            bg=COLORS["panel"], fg=COLORS["text_soft"], font=f(9), anchor="w", justify="left")
        msg.pack(fill="x", pady=(6, 0))
        autowrap(msg, inner, padding=4, min_wrap=260)
        return

    country = get_country(cid)
    top = tk.Frame(inner, bg=COLORS["panel"])
    top.pack(fill="x")
    tk.Label(top, text=f"{country['name']}  ·  {country['leader_title']}", bg=COLORS["panel"],
             fg=COLORS["text"], font=f(13, "bold")).pack(side="left")
    Btn(top, f"Объявить войну · {WAR_DECLARE_PC} ПК",
        lambda: screen.on_declare_war(cid), kind="danger", size=9, bold=True,
        padx=12, pady=7).pack(side="right")

    quality = 0.35 + 0.0065 * float(country["indices"].get("security", 50.0))
    chips = tk.Frame(inner, bg=COLORS["panel"])
    chips.pack(fill="x", pady=(8, 6))
    for text, color in (
        (f"Армия: ~{enemy_army_total(cid)} дивизий", COLORS["red"]),
        (f"Безопасность: {ru_number(country['indices'].get('security', 50), 0)}", COLORS["text_soft"]),
        (f"Боеготовность: ~{quality_rating(quality)}/100", COLORS["text_soft"]),
        (f"ВВП: {fmt_money(country['gdp'])}", COLORS["text_soft"]),
        (f"Население: {ru_number(country['population'], 1)} млн", COLORS["text_soft"]),
    ):
        tk.Label(chips, text=text, bg=COLORS["panel2"], fg=color, font=f(8, "bold"),
                 padx=8, pady=4).pack(side="left", padx=(0, 6))

    msg = tk.Label(
        inner,
        text=f"Последствия войны: одобрение −2,5 п.п., стабильность −1,5 п.п.; каждая активная война "
             f"добавляет {ru_number(WAR_SPEND_PCT, 1)}% ВВП расходов в год и отнимает "
             f"{ru_number(WAR_GROWTH_DRAG, 2)} п.п. потенциального роста. Противник выставит "
             "войска на трёх секторах фронта.",
        bg=COLORS["panel"], fg=COLORS["muted"], font=f(8), anchor="w", justify="left")
    msg.pack(fill="x")
    autowrap(msg, inner, padding=4, min_wrap=260)


def _army_panel(screen, parent: tk.Frame) -> None:
    st = screen.state
    bp = st.budget_preview()
    total = st.army_total()
    reserve = st.army_reserve
    quality = st.army_quality()
    rating = quality_rating(quality)

    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"],
                     highlightthickness=1)
    panel.pack(fill="x", pady=(0, 10))
    inner = tk.Frame(panel, bg=COLORS["panel"])
    inner.pack(fill="x", padx=14, pady=(11, 12))
    tk.Label(inner, text="Генеральный штаб", bg=COLORS["panel"], fg=COLORS["text"],
             font=f(13, "bold")).pack(anchor="w")

    grid = tk.Frame(inner, bg=COLORS["panel"])
    grid.pack(fill="x", pady=(8, 8))
    for col in range(3):
        grid.grid_columnconfigure(col, weight=1, uniform="army")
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
    for idx, (label, value, color, sub) in enumerate(cells):
        r, c = divmod(idx, 3)
        box = tk.Frame(grid, bg=COLORS["panel2"], highlightbackground=COLORS["border"],
                       highlightthickness=1)
        box.grid(row=r, column=c, sticky="nsew", padx=2, pady=2)
        tk.Label(box, text=label, bg=COLORS["panel2"], fg=COLORS["muted"], font=f(8),
                 anchor="w").pack(fill="x", padx=8, pady=(6, 0))
        tk.Label(box, text=value, bg=COLORS["panel2"], fg=color, font=f(11, "bold"),
                 anchor="w").pack(fill="x", padx=8)
        sub_lbl = tk.Label(box, text=sub, bg=COLORS["panel2"], fg=COLORS["dim"], font=f(7),
                           anchor="w", justify="left")
        sub_lbl.pack(fill="x", padx=8, pady=(0, 6))
        autowrap(sub_lbl, box, padding=20, min_wrap=90)

    action = tk.Frame(inner, bg=COLORS["panel"])
    action.pack(fill="x", pady=(2, 4))
    Btn(action, f"Набрать дивизию · {RECRUIT_PC} ПК · {fmt_money(st.division_cost())}",
        screen.on_recruit, kind="blue", size=9, bold=True, padx=13, pady=7).pack(side="left")
    note_text = ("Дивизия встанет в резерв в конце месяца и её можно будет перебросить на фронт."
                 if not st.recruits else
                 f"В подготовке: {len(st.recruits)} — пополнят резерв в конце месяца.")
    note = tk.Label(action, text=note_text, bg=COLORS["panel"], fg=COLORS["muted"],
                    font=f(8), anchor="w", justify="left")
    note.pack(side="left", padx=(10, 0), fill="x", expand=True)
    autowrap(note, action, padding=230, min_wrap=150)

    if st.wars_finished:
        tk.Label(inner, text="ИСТОРИЯ ВОЙН", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w", pady=(10, 3))
        for rec in reversed(st.wars_finished[-5:]):
            color_key = RESULT_COLORS.get(rec["result"], "accent")
            color = COLORS.get(color_key, COLORS["accent"])
            row = tk.Frame(inner, bg=COLORS["panel"])
            row.pack(fill="x", pady=1)
            tk.Label(row, text=f"⚔ {rec['enemy_name']} — {rec['result_label']}", bg=COLORS["panel"],
                     fg=color, font=f(8, "bold")).pack(side="left")
            months = int(rec.get("months", 0))
            tk.Label(row, text=f"{short_month_label(rec['ended_turn'])}  ·  {months} "
                               f"{ru_plural(months, 'месяц', 'месяца', 'месяцев')}",
                     bg=COLORS["panel"], fg=COLORS["muted"], font=f(8)).pack(side="right")
