"""Модальные окна Kivy: подтверждение, отчёт месяца, финал партии, правила."""

from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from app.theme import COLORS, change_color
from app.utils import (
    fmt_money, fmt_pct, fmt_pp, ru_number,
)
from .texts import rules_sections
from .theme import rgba
from .widgets import (
    Avatar, Btn, Panel, VScroll, WLabel, hbox, vbox, card, grid_container,
    add_grid_tiles, info_tile, logical_width, spacer, LineLabel,
)


class Modal(Widget):
    """Полноэкранная подложка с центрированной карточкой и прокруткой внутри."""

    def __init__(self, app, max_width: float = 560, padding: float = 8, on_close=None, **kw):
        super().__init__(size_hint=(1, 1), **kw)
        self.app = app
        self.on_close = on_close
        self._pad = dp(padding)
        self._max_width = dp(max_width)
        with self.canvas.before:
            self._scrim_color = Color(0, 0, 0, 0.72)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.scroll = VScroll(padding=12, spacing=8, bg=COLORS["bg"],
                              border=COLORS["border"], radius=14)
        self.scroll.size_hint = (None, None)
        self.box = self.scroll.content
        self.add_widget(self.scroll)
        self.scroll.content.bind(minimum_height=self._fit)
        self.bind(pos=self._sync_scrim, size=self._sync_scrim)
        self._sync_scrim()

    def _sync_scrim(self, *_args):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        self._fit()

    def _fit(self, *_args):
        if self.width <= 1 or self.height <= 1:
            return
        avail_w = max(self.width - 2 * self._pad, dp(140))
        avail_h = max(self.height - 2 * self._pad, dp(140))
        content_h = max(self.scroll.content.minimum_height, dp(40))
        w = min(avail_w, self._max_width)
        h = min(avail_h, content_h)
        if abs(self.scroll.width - w) > 0.5 or abs(self.scroll.height - h) > 0.5:
            self.scroll.size = (w, h)
        self.scroll.pos = (self.x + (self.width - w) / 2.0,
                           self.y + (self.height - h) / 2.0)

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True

    def on_touch_move(self, touch):
        super().on_touch_move(touch)
        return True

    def on_touch_up(self, touch):
        super().on_touch_up(touch)
        return True


def _modal_header(box, title: str, on_close=None):
    """Заголовок модального окна с кнопкой закрытия (если on_close передан)."""
    if on_close is None:
        box.add_widget(WLabel(title, size=14.5, bold=True, color=COLORS["text"]))
        return
    row = hbox(spacing=8)
    row.add_widget(WLabel(title, size=14.5, bold=True, color=COLORS["text"]))
    row.add_widget(Btn("✕", on_press=on_close, kind="dark", size=11, bold=True,
                       height=34, width=40))
    box.add_widget(row)


def _marta_card(text: str, avatar_size: float = 48, title: str = "Марта, личная помощница") -> Panel:
    panel = Panel(bg=COLORS["card"], border=COLORS["border_light"], radius=11,
                  padding=(10, 8, 10, 9), spacing=6, orientation="horizontal")
    panel.add_widget(Avatar(avatar_size, pos_hint={"center_y": 0.5}))
    col = vbox(spacing=2)
    col.add_widget(LineLabel(title, size=8.5, bold=True, color=COLORS["accent"]))
    col.add_widget(WLabel(text, size=9.8, color=COLORS["text"]))
    panel.add_widget(col)
    return panel


# ====================================================================== подтверждение
def show_confirm(app, title: str, message: str, yes: str = "Подтвердить",
                 no: str = "Отмена", on_yes=None, danger: bool = False) -> Modal:
    modal = Modal(app, max_width=440)
    box = modal.box
    box.add_widget(WLabel(title, size=14.5, bold=True, color=COLORS["text"]))
    box.add_widget(WLabel(message, size=10.5, color=COLORS["text_soft"]))
    row = hbox(spacing=8)

    def _yes():
        app.close_modal(modal)
        if on_yes:
            on_yes()

    def _no():
        app.close_modal(modal)

    row.add_widget(Btn(yes, on_press=_yes, kind="danger" if danger else "primary",
                       size=10, bold=True, height=42, size_hint_x=1.25))
    row.add_widget(Btn(no, on_press=_no, kind="secondary", size=10, height=42, size_hint_x=1))
    box.add_widget(row)
    app.open_modal(modal)
    return modal


# ====================================================================== отчёт месяца
def show_month_report(app, report: dict, state, on_closed=None) -> Modal:
    modal = Modal(app, max_width=640)
    box = modal.box
    d = report["deltas"]

    box.add_widget(LineLabel("ИТОГИ МЕСЯЦА", size=9, bold=True, color=COLORS["accent"]))
    box.add_widget(WLabel(report["month_label"], size=20, bold=True, color=COLORS["text"]))

    balance = state.last_balance
    bal_color = COLORS["green"] if balance >= 0 else COLORS["red"]
    text = COLORS["text"]
    items = [
        ("Одобрение", fmt_pct(state.approval, 1), text, fmt_pp(d["approval"]),
         change_color(d["approval"])),
        ("Стабильность", fmt_pct(state.stability, 1), text, fmt_pp(d["stability"]),
         change_color(d["stability"])),
        ("Инфляция", fmt_pct(state.inflation, 1), text, fmt_pp(d["inflation"]),
         change_color(d["inflation"], invert=True)),
        ("Безработица", fmt_pct(state.unemployment, 1), text, fmt_pp(d["unemployment"]),
         change_color(d["unemployment"], invert=True)),
        ("Госдолг", fmt_pct(state.debt_ratio, 1) + " ВВП", text, fmt_pp(d["debt"]),
         change_color(d["debt"], invert=True)),
        ("Баланс бюджета", fmt_money(balance, signed=True), bal_color, "за месяц", COLORS["muted"]),
        ("Полит. капитал", f"{int(round(state.pc))}", text,
         ru_number(d["pc"], 1, signed=True) + " ПК", change_color(d["pc"])),
        ("Казна", fmt_money(state.treasury, digits=1), text,
         fmt_money(d["treasury"], signed=True), change_color(d["treasury"])),
    ]
    cols = 4 if logical_width() >= 560 else 2
    grid = grid_container(cols, spacing=5)
    tiles = [info_tile(label, value, delta, value_color=vcolor, sub_color=color,
                       value_size=12.5, padding=(9, 6, 9, 7)) for label, value, vcolor, delta, color in items]
    add_grid_tiles(grid, tiles, cols)
    box.add_widget(grid)

    box.add_widget(LineLabel("ЧТО ПРОИЗОШЛО", size=8.5, bold=True, color=COLORS["muted"]))
    lines = "\n".join("•  " + h for h in report["highlights"])
    happened = Panel(bg=COLORS["panel"], border=COLORS["border"], radius=10,
                     padding=(11, 8, 11, 9), spacing=4)
    happened.add_widget(WLabel(lines, size=9.8, color=COLORS["text_soft"]))
    box.add_widget(happened)

    box.add_widget(_marta_card(report["advisor"]))

    caption = ("Подвести итоги правления  →" if report.get("game_over")
               else "К следующему месяцу  →")

    def _close():
        app.close_modal(modal)
        if on_closed:
            on_closed()

    box.add_widget(Btn(caption, on_press=_close, kind="primary", size=11, bold=True, height=44))
    app.open_modal(modal)
    return modal


# ====================================================================== финал партии
def show_final(app, state, on_action=None) -> Modal:
    o = state.outcome or {}
    m = o.get("metrics", {})
    modal = Modal(app, max_width=620)
    box = modal.box

    box.add_widget(LineLabel(f"ИТОГИ ПРАВЛЕНИЯ  •  {state.country['name'].upper()}",
                             size=9, bold=True, color=COLORS["accent"]))
    title_color = COLORS["red"] if o.get("reason") != "term_completed" else COLORS["text"]
    box.add_widget(WLabel(o.get("title", ""), size=19, bold=True, color=title_color))
    box.add_widget(WLabel(o.get("reason_text", ""), size=10, color=COLORS["muted"]))

    # Оценка
    score_panel = Panel(bg=COLORS["panel"], border=COLORS["border"], radius=11,
                        padding=(12, 8, 12, 10), spacing=4)
    score_row = hbox(spacing=8)
    score = float(o.get("score", 0) or 0)
    score_row.add_widget(LineLabel(ru_number(score, 1), size=26, bold=True,
                                   color=COLORS["accent"], size_hint_x=None, width=dp(112)))
    score_row.add_widget(LineLabel("/ 100", size=11, bold=True, color=COLORS["dim"],
                                   size_hint_x=None, width=dp(52)))
    score_panel.add_widget(score_row)
    score_panel.add_widget(LineLabel("Оценка правления", size=8.5, bold=True, color=COLORS["muted"]))
    from .widgets import Bar
    score_panel.add_widget(Bar(value=score, color=COLORS["green"] if score >= 64 else COLORS["accent"],
                               bg=COLORS["panel2"], thickness=10, animate=True))
    box.add_widget(score_panel)

    eps = " п.п."
    items = [
        ("Реальный ВВП / чел.", ru_number(m.get("real_gdp_pc_growth", 0), 1, True) + "%",
         "за каденцию", COLORS["text"], change_color(m.get("real_gdp_pc_growth", 0))),
        ("Одобрение", fmt_pct(m.get("approval", 0), 0),
         ru_number(m.get("approval_delta", 0), 0, True) + eps, COLORS["text"],
         change_color(m.get("approval_delta", 0))),
        ("Стабильность", fmt_pct(m.get("stability", 0), 0),
         ru_number(m.get("stability_delta", 0), 0, True) + eps, COLORS["text"],
         change_color(m.get("stability_delta", 0))),
        ("Инфляция", fmt_pct(m.get("inflation", 0), 1),
         f"старт: {fmt_pct(state.country['inflation'], 1)}", COLORS["text"], COLORS["muted"]),
        ("Безработица", fmt_pct(m.get("unemployment", 0), 1),
         f"старт: {fmt_pct(state.country['unemployment'], 1)}", COLORS["text"], COLORS["muted"]),
        ("Госдолг", fmt_pct(m.get("debt", 0), 0) + " ВВП",
         f"старт: {fmt_pct(state.country['debt'], 0)} ВВП", COLORS["text"], COLORS["muted"]),
        ("Качество жизни", f"{ru_number(m.get('quality', 0), 1)} / 100",
         "среднее по индексам", COLORS["text"], COLORS["muted"]),
        ("Указов издано", str(m.get("decrees", 0)),
         f"месяцев у власти: {m.get('months_played', 0)}", COLORS["text"], COLORS["muted"]),
    ]
    cols = 4 if logical_width() >= 620 else 2
    grid = grid_container(cols, spacing=5)
    tiles = [info_tile(label, value, sub, value_color=vcolor, sub_color=subcolor,
                       value_size=12.5, padding=(9, 6, 9, 7)) for label, value, sub, vcolor, subcolor in items]
    add_grid_tiles(grid, tiles, cols)
    box.add_widget(grid)

    box.add_widget(WLabel(o.get("summary", ""), size=9.8, color=COLORS["text_soft"]))
    box.add_widget(_marta_card(o.get("advisor", ""), avatar_size=52))

    def _act(action: str):
        def _handler(*_):
            app.close_modal(modal)
            if on_action:
                on_action(action)
        return _handler

    row = hbox(spacing=8)
    row.add_widget(Btn("В главное меню", on_press=_act("menu"), kind="secondary",
                       size=9.5, height=42, size_hint_x=1))
    row.add_widget(Btn("Выйти из игры", on_press=_act("exit"), kind="ghost",
                       size=9.5, height=42, size_hint_x=1))
    box.add_widget(row)
    box.add_widget(Btn("Новая партия  →", on_press=_act("new"), kind="primary",
                       size=11, bold=True, height=44))
    app.open_modal(modal)
    return modal


# ====================================================================== правила
def show_rules(app) -> Modal:
    modal = Modal(app, max_width=660)
    box = modal.box
    box.add_widget(LineLabel("ПРАВИЛА ИГРЫ", size=9, bold=True, color=COLORS["accent"]))
    box.add_widget(WLabel("Как управлять страной", size=19, bold=True, color=COLORS["text"]))
    for title, text in rules_sections():
        block = card(bg=COLORS["panel"], border=COLORS["border"], padding=(11, 8, 11, 9), spacing=4)
        block.add_widget(LineLabel(title, size=11, bold=True, color=COLORS["accent"]))
        block.add_widget(WLabel(text, size=9.8, color=COLORS["text_soft"]))
        box.add_widget(block)
    box.add_widget(Btn("Понятно, за работу", on_press=lambda *_: app.close_modal(modal),
                       kind="primary", size=10.5, bold=True, height=42))
    app.open_modal(modal)
    return modal
