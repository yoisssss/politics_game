"""Игровой экран мобильной версии: шапка, вкладки, Марта, карта и войны."""

from __future__ import annotations

import os

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from app.countries import TOTAL_MONTHS, get_country
from app.engine import GameError
from app.theme import COLORS, mood_color
from app.utils import (
    describe_modifier, fmt_int, fmt_money, fmt_pct, month_label, ru_number, ru_plural,
)
from app.warfare import PEACE_PC, RESULT_LABELS, WAR_DECLARE_PC
from .map import render_map
from .overlays import (
    Modal, _modal_header, show_confirm, show_final, show_month_report, show_rules,
)
from .tabs import render_decrees, render_documents, render_economy
from .texts import (
    QUICK_TOPICS, TAB_DEFS, TAB_TOPIC, approval_word, docs_word, stability_word,
)
from .theme import rgba
from .widgets import (
    ACTIVE_STYLE, Avatar, AutoBtn, BTN_STYLES, Bar, Btn, LineLabel, NAV_ACTIVE_STYLE,
    NAV_STYLE, Panel, VScroll, WLabel, add_grid_tiles, card, clear_box, divider,
    grid_container, hbox, info_tile, logical_width, vbox, window_is_wide,
)

RENDERERS = {"docs": render_documents, "decrees": render_decrees,
             "economy": render_economy, "map": render_map}


def assistant_stats_text(st) -> str:
    docs_total = len([e for e in st.decisions_log if e["kind"] == "doc"])
    return (f"Решений по документам: {docs_total}  ·  указов: {len(st.decrees_done)}  ·  "
            f"активных программ: {len(st.modifiers)}")


# ====================================================================== боковая панель
def fill_sidebar(box, st) -> None:
    """Наполняет колонку «Положение в стране» (широкий режим и модальное окно)."""
    box.add_widget(LineLabel("ПОЛОЖЕНИЕ В СТРАНЕ", size=8.4, bold=True, color=COLORS["muted"]))
    for title, value, color, word, bar_val, sub in (
        ("Одобрение", fmt_pct(st.approval, 0), mood_color(st.approval),
         approval_word(st.approval), st.approval, "порог отставки — 8% три месяца подряд"),
        ("Стабильность", fmt_pct(st.stability, 0), mood_color(st.stability),
         stability_word(st.stability), st.stability, "при 0% правительство падает"),
        ("Полит. капитал", f"{int(round(st.pc))}", COLORS["accent"],
         f"+{ru_number(st.pc_income(), 1)} в месяц", min(100.0, max(0.0, st.pc)),
         "копится без ограничений · валюта указов"),
    ):
        block = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=10,
                      padding=(9, 7, 9, 8), spacing=3)
        top = hbox(spacing=6)
        top.add_widget(LineLabel(title, size=9, color=COLORS["text_soft"]))
        top.add_widget(LineLabel(value, size=12.5, bold=True, color=color,
                                 size_hint_x=None, width=dp(46), align="right"))
        block.add_widget(top)
        block.add_widget(Bar(value=bar_val, color=color, bg=COLORS["panel"], thickness=6))
        block.add_widget(WLabel(f"{word}  ·  {sub}", size=7.9, color=COLORS["muted"]))
        box.add_widget(block)

    box.add_widget(LineLabel("ЭКОНОМИКА", size=8.4, bold=True, color=COLORS["muted"]))
    bp = st.budget_preview()
    forecast = st.forecast_growth_real()
    inf = st.inflation
    inf_color = COLORS["green"] if inf <= 4 else (COLORS["accent"] if inf <= 10 else COLORS["red"])
    unemp = st.unemployment
    u_color = COLORS["green"] if unemp <= 5 else (COLORS["accent"] if unemp <= 8 else COLORS["red"])
    debt = st.debt_ratio
    d_color = COLORS["green"] if debt < 60 else (COLORS["accent"] if debt < 100 else COLORS["orange"])
    growth_color = COLORS["green"] if forecast >= 2 else (COLORS["accent"] if forecast >= 0.8 else COLORS["red"])
    items = [
        ("ВВП", fmt_money(st.gdp), COLORS["text"], f"{fmt_int(st.gdp_per_capita)} $ на человека"),
        ("Рост ВВП", fmt_pct(forecast, 1, True), growth_color, "реальный, прогноз"),
        ("Инфляция", fmt_pct(inf, 1), inf_color, "цель — 3%"),
        ("Безработица", fmt_pct(unemp, 1), u_color, f"структурная {fmt_pct(st.unemployment_struct, 1)}"),
        ("Казна", fmt_money(st.treasury, digits=1), COLORS["text"],
         f"баланс {fmt_money(bp['balance'], signed=True)}/мес"),
        ("Госдолг", fmt_pct(debt, 0) + " ВВП", d_color, f"ставка {fmt_pct(bp['interest_rate'], 1)}"),
        ("Качество жизни", ru_number(st.quality_index, 1), COLORS["blue"], "средний индекс"),
        ("Деловой климат", ru_number(st.indices["business"], 0), COLORS["purple"], "индекс 0–100"),
    ]
    cols = 2
    grid = grid_container(cols, spacing=5)
    tiles = [info_tile(label, value, sub, value_color=color, value_size=10.4,
                       padding=(8, 5, 8, 6), sub_size=7.1) for label, value, color, sub in items]
    add_grid_tiles(grid, tiles, cols)
    box.add_widget(grid)

    box.add_widget(LineLabel("АКТИВНЫЕ ПРОГРАММЫ", size=8.4, bold=True, color=COLORS["muted"]))
    if not st.modifiers:
        box.add_widget(WLabel("Пока нет долгосрочных программ. Они появляются после указов и "
                              "решений с отложенным эффектом.", size=8.2, color=COLORS["dim"]))
    else:
        for mod in st.modifiers[:6]:
            block = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=10,
                          padding=(8, 6, 8, 6), spacing=2)
            top = hbox(spacing=6)
            top.add_widget(WLabel(mod["label"], size=8.6, bold=True, color=COLORS["text"]))
            top.add_widget(LineLabel(f"{mod['months']} мес.", size=8.4, bold=True,
                                     color=COLORS["accent"], size_hint_x=None,
                                     width=dp(42), align="right"))
            block.add_widget(top)
            desc = describe_modifier(mod, st.gdp).replace("В течение", "Ещё")
            block.add_widget(WLabel(desc, size=7.8, color=COLORS["muted"]))
            box.add_widget(block)
        if len(st.modifiers) > 6:
            box.add_widget(WLabel(f"и ещё {len(st.modifiers) - 6} программ…", size=8,
                                  color=COLORS["dim"]))


# ====================================================================== Марта (широкий режим)
def fill_assistant(screen, box) -> None:
    st = screen.state
    head = hbox(spacing=10, padding=(2, 2, 2, 2))
    head.add_widget(Avatar(58, pos_hint={"center_y": 0.5}))
    col = vbox(spacing=1)
    col.add_widget(WLabel("Марта", size=16, bold=True, color=COLORS["text"]))
    col.add_widget(LineLabel("личная помощница", size=8.4, color=COLORS["muted"]))
    col.add_widget(LineLabel("● на связи 24/7", size=8, bold=True, color=COLORS["green"]))
    head.add_widget(col)
    box.add_widget(head)

    bubble = Panel(bg=COLORS["card"], border=COLORS["border_light"], radius=11,
                   padding=(10, 8, 10, 10), spacing=3)
    bubble.add_widget(LineLabel("СОВЕТ МАРТЫ", size=8.3, bold=True, color=COLORS["accent"]))
    bubble.add_widget(WLabel(st.advisor_brief(screen.advisor_topic), size=9.5, color=COLORS["text"]))
    box.add_widget(bubble)

    box.add_widget(LineLabel("СПРОСИТЬ МАРТУ", size=8.3, bold=True, color=COLORS["muted"]))
    topics = list(QUICK_TOPICS)
    rows = (topics[0:2], topics[2:4], topics[4:5])
    for pair in rows:
        row = hbox(spacing=5)
        for key, label in pair:
            active = key == screen.advisor_topic
            row.add_widget(Btn(
                label,
                on_press=lambda k=key: screen.set_advisor_topic(k),
                style=ACTIVE_STYLE if active else BTN_STYLES["secondary"],
                size=8.7, bold=True, height=34, size_hint_x=1,
            ))
        if len(pair) == 1:
            row.add_widget(Widget(size_hint_x=1))
        box.add_widget(row)

    tip = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=9,
                padding=(9, 7, 9, 7), spacing=0)
    tip.add_widget(WLabel(
        "Марта анализирует ситуацию и предлагает решения, но окончательный выбор всегда за вами. "
        "Её совет можно спросить в любой момент.", size=8.1, color=COLORS["muted"]))
    box.add_widget(tip)
    box.add_widget(WLabel(assistant_stats_text(st), size=8.1, color=COLORS["dim"]))


# ====================================================================== модальные окна помощницы
class AdvisorModal(Modal):
    """Совет Марты с быстрыми темами (портретный режим)."""

    def __init__(self, app, screen):
        super().__init__(app, max_width=540)
        self.screen = screen
        valid = {key for key, _label in QUICK_TOPICS}
        self.topic = screen.advisor_topic if screen.advisor_topic in valid else "docs"
        box = self.box
        _modal_header(box, "Марта, личная помощница", on_close=lambda: app.close_modal(self))

        head = Panel(bg=COLORS["card"], border=COLORS["border_light"], radius=11,
                     padding=(10, 8, 10, 9), spacing=8, orientation="horizontal")
        head.add_widget(Avatar(58, pos_hint={"center_y": 0.5}))
        col = vbox(spacing=1)
        col.add_widget(WLabel("Марта", size=15.5, bold=True, color=COLORS["text"]))
        col.add_widget(LineLabel("личная помощница", size=8.4, color=COLORS["muted"]))
        col.add_widget(LineLabel("● на связи 24/7", size=8, bold=True, color=COLORS["green"]))
        head.add_widget(col)
        box.add_widget(head)

        bubble = Panel(bg=COLORS["card"], border=COLORS["border_light"], radius=11,
                       padding=(10, 8, 10, 10), spacing=3)
        bubble.add_widget(LineLabel("СОВЕТ МАРТЫ", size=8.3, bold=True, color=COLORS["accent"]))
        self.advice = WLabel("", size=9.8, color=COLORS["text"])
        bubble.add_widget(self.advice)
        box.add_widget(bubble)

        box.add_widget(LineLabel("СПРОСИТЬ МАРТУ", size=8.4, bold=True, color=COLORS["muted"]))
        self.btns: dict[str, Btn] = {}
        topics = list(QUICK_TOPICS)
        for pair in (topics[0:2], topics[2:4], topics[4:5]):
            row = hbox(spacing=6)
            for key, label in pair:
                btn = Btn(label, on_press=lambda k=key: self.set_topic(k), kind="secondary",
                          size=9.2, bold=True, height=36, size_hint_x=1)
                self.btns[key] = btn
                row.add_widget(btn)
            if len(pair) == 1:
                row.add_widget(Widget(size_hint_x=1))
            box.add_widget(row)

        tip = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=9,
                    padding=(9, 7, 9, 7), spacing=0)
        tip.add_widget(WLabel(
            "Марта анализирует ситуацию и предлагает решения, но окончательный выбор всегда за вами. "
            "Её совет можно спросить в любой момент.", size=8.2, color=COLORS["muted"]))
        box.add_widget(tip)
        self.stats = WLabel("", size=8.2, color=COLORS["dim"])
        box.add_widget(self.stats)
        self.refresh()

    def set_topic(self, key: str):
        self.topic = key
        self.screen.advisor_topic = key
        self.refresh()

    def refresh(self):
        st = self.screen.state
        self.advice.set_text(st.advisor_brief(self.topic))
        for key, btn in self.btns.items():
            btn.set_style(ACTIVE_STYLE if key == self.topic else BTN_STYLES["secondary"])
        self.stats.set_text(assistant_stats_text(st))


# ====================================================================== игровой экран
class GameScreen(FloatLayout):
    def __init__(self, app, state, **kw):
        super().__init__(size_hint=(1, 1), **kw)
        self.app = app
        self.state = state
        self.active_tab = "docs"
        self.advisor_topic = "docs"
        self.decree_filter = "Все"
        self.chart_metric = "gdp"
        self.selected_war_id = None
        self.map_selected_country = None
        self.selected_sector = 1
        self.map_zoom = 1.0
        self.map_center = None
        self.map_mode = None
        self._map_view = None
        self._map_zoom_label = None
        self._eco_tax = None
        self._eco_spend = None
        self._wide = window_is_wide()
        self._side_w = 220.0
        self._assist_w = 230.0
        self.kpi_cols = 2
        self.sector_cols = 1
        self.side_scroll = None
        self.assistant_scroll = None
        self._scroll_target = None
        self._build_ui()
        self.refresh_all(preserve_scroll=False)

    # ================================================================== раскладка
    def _compute_metrics(self):
        lw = logical_width()
        self._wide = lw >= 680
        if self._wide:
            self._side_w = min(260.0, max(176.0, lw * 0.25))
            self._assist_w = min(300.0, max(196.0, lw * 0.27))
            cw = lw - 32.0 - self._side_w - self._assist_w
        else:
            cw = lw - 16.0
        self.kpi_cols = 4 if cw >= 520.0 else 2
        self.sector_cols = 3 if cw >= 500.0 else 1

    def _build_ui(self):
        self.clear_widgets()
        self._compute_metrics()
        self.tab_btns: dict[str, Btn] = {}
        self.side_scroll = None
        self.assistant_scroll = None

        root = BoxLayout(orientation="vertical", size_hint=(1, 1), spacing=0)
        self.add_widget(root)

        # ---------------------------------------------------------- шапка
        top = Panel(bg=COLORS["panel"], border=None, radius=0, padding=(10, 6, 10, 8),
                    spacing=4)
        st = self.state
        badge = Panel(bg=COLORS["accent"], border=None, radius=7, padding=(7, 4, 7, 4),
                      spacing=0, size_hint=(None, None), width=dp(38))
        badge.add_widget(WLabel(st.country["code"], size=11.5, bold=True,
                                color=COLORS["accent_text"], align="center"))
        titles = vbox(spacing=0)
        titles.add_widget(WLabel(st.country["name"], size=12.8, bold=True, color=COLORS["text"]))
        titles.add_widget(LineLabel(f"{st.country['leader_title']}  ·  срок 2025–2028",
                                    size=7.8, color=COLORS["muted"]))

        self.lbl_month = LineLabel("", size=11.2, bold=True, color=COLORS["text"])
        self.lbl_month_sub = LineLabel("", size=7.4, color=COLORS["muted"])
        self.turn_bar = Bar(value=0, color=COLORS["accent"], bg=COLORS["panel2"], thickness=4)
        date_col = vbox(spacing=1)
        date_col.add_widget(self.lbl_month)
        date_col.add_widget(self.lbl_month_sub)
        date_col.add_widget(self.turn_bar)

        pill = Panel(bg=COLORS["card"], border=COLORS["border"], radius=10,
                     padding=(6, 4, 6, 4), spacing=0, size_hint=(None, None), width=dp(88))
        self.pc_pill_value = LineLabel("ПК  0", size=10.2, bold=True, color=COLORS["accent"],
                                       align="center")
        self.pc_pill_sub = LineLabel("", size=6.7, color=COLORS["muted"], align="center")
        pill.add_widget(self.pc_pill_value)
        pill.add_widget(self.pc_pill_sub)

        self.end_btn = AutoBtn("Завершить месяц  →", on_press=self.on_end_month, kind="primary",
                               size=9.0, bold=True, min_width=104, height=36)
        self.menu_btn = Btn("Меню ≡", on_press=self._open_menu, kind="dark", size=8.6,
                            bold=True, height=32, width=dp(70))

        if self._wide:
            row = hbox(spacing=8)
            row.add_widget(badge)
            row.add_widget(titles)
            row.add_widget(date_col)
            row.add_widget(Widget(size_hint_x=1))
            row.add_widget(pill)
            row.add_widget(self.end_btn)
            row.add_widget(self.menu_btn)
            top.add_widget(row)
        else:
            row1 = hbox(spacing=8)
            row1.add_widget(badge)
            row1.add_widget(titles)
            row1.add_widget(self.menu_btn)
            top.add_widget(row1)
            row2 = hbox(spacing=8)
            row2.add_widget(date_col)
            row2.add_widget(pill)
            row2.add_widget(self.end_btn)
            top.add_widget(row2)
        root.add_widget(top)
        root.add_widget(divider())

        # ---------------------------------------------------------- тело
        if self._wide:
            body = BoxLayout(orientation="horizontal", size_hint_y=1, spacing=dp(8),
                             padding=[dp(8), dp(6), dp(8), dp(6)])
            self.side_scroll = VScroll(padding=8, spacing=7, bg=COLORS["panel"],
                                       border=COLORS["border"], radius=12,
                                       size_hint=(None, 1), width=dp(self._side_w))
            body.add_widget(self.side_scroll)

            center = BoxLayout(orientation="vertical", size_hint_x=1, spacing=dp(6))
            tabbar = hbox(spacing=5)
            for key, title in TAB_DEFS:
                btn = Btn(title, on_press=lambda k=key: self.switch_tab(k), kind="ghost",
                          size=9.0, bold=True, height=36, size_hint_x=1)
                self.tab_btns[key] = btn
                tabbar.add_widget(btn)
            center.add_widget(tabbar)
            self.content_scroll = VScroll(padding=10, spacing=8)
            self.box = self.content_scroll.content
            center.add_widget(self.content_scroll)
            body.add_widget(center)

            self.assistant_scroll = VScroll(padding=10, spacing=8, bg=COLORS["panel"],
                                            border=COLORS["border"], radius=12,
                                            size_hint=(None, 1), width=dp(self._assist_w))
            body.add_widget(self.assistant_scroll)
            root.add_widget(body)
        else:
            body = BoxLayout(orientation="vertical", size_hint_y=1, spacing=0)
            self.content_scroll = VScroll(padding=10, spacing=8)
            self.box = self.content_scroll.content
            body.add_widget(self.content_scroll)

            tools = hbox(spacing=6, padding=(8, 4, 8, 4))
            tools.add_widget(Btn("Совет Марты", on_press=lambda *_: self.open_advisor(),
                                 kind="secondary", size=9.2, bold=True, height=36,
                                 size_hint_x=1))
            tools.add_widget(Btn("Положение в стране", on_press=lambda *_: self.open_status(),
                                 kind="dark", size=9.2, bold=True, height=36, size_hint_x=1))
            body.add_widget(tools)

            tabbar = hbox(spacing=4, padding=(6, 0, 6, 6))
            for key, title in TAB_DEFS:
                btn = Btn(title, on_press=lambda k=key: self.switch_tab(k), kind="ghost",
                          size=8.2, bold=True, height=44, size_hint_x=1)
                self.tab_btns[key] = btn
                tabbar.add_widget(btn)
            body.add_widget(tabbar)
            root.add_widget(body)

    # ================================================================== обновление
    def refresh_topbar(self):
        st = self.state
        self.lbl_month.set_text(month_label(st.turn))
        self.lbl_month_sub.set_text(f"Месяц {st.turn}/{TOTAL_MONTHS} · осталось {st.months_left}")
        self.turn_bar.set_value(st.turn / TOTAL_MONTHS * 100.0, animate=True)
        self.pc_pill_value.set_text(f"ПК  {int(round(st.pc))}")
        self.pc_pill_sub.set_text(f"+{ru_number(st.pc_income(), 1)} ПК в месяц")
        last = st.turn >= TOTAL_MONTHS
        self.end_btn.reset_text("Завершить срок  →" if last else "Завершить месяц  →")
        if st.game_over:
            self.end_btn.set_enabled(False, "Срок завершён")
        else:
            self.end_btn.set_enabled(True)

    def update_tab_labels(self):
        st = self.state
        for key, title in TAB_DEFS:
            if key == "docs":
                text = f"Документы · {len(st.inbox)}"
            elif key == "map":
                n = len(st.wars)
                text = (f"Карта · {n} {ru_plural(n, 'война', 'войны', 'войн')}"
                        if n and self._wide else (f"Карта · {n}" if n else "Карта мира"))
            else:
                text = title
            btn = self.tab_btns.get(key)
            if btn is None:
                continue
            btn.reset_text(text)
            btn.set_style(NAV_ACTIVE_STYLE if key == self.active_tab else NAV_STYLE)

    def render_sidebar(self):
        if self.side_scroll is None:
            return
        box = self.side_scroll.content
        clear_box(box)
        fill_sidebar(box, self.state)
        self.side_scroll._sync_layout()
        self.side_scroll.scroll_to_top()

    def update_assistant(self):
        if self.assistant_scroll is None:
            return
        box = self.assistant_scroll.content
        clear_box(box)
        fill_assistant(self, box)
        self.assistant_scroll._sync_layout()
        self.assistant_scroll.scroll_to_top()

    def refresh_all(self, preserve_scroll: bool = True, update_assistant: bool = True):
        self._compute_metrics()
        self.refresh_topbar()
        self.render_sidebar()
        self.update_tab_labels()
        self.rerender_current(preserve_scroll=preserve_scroll)
        if update_assistant:
            self.update_assistant()

    def _render_active_tab(self):
        clear_box(self.box)
        RENDERERS[self.active_tab](self)
        self.content_scroll._sync_layout()

    def _apply_scroll_target(self, *_args):
        if self._scroll_target is not None:
            self.content_scroll.set_scroll(self._scroll_target)
            self._scroll_target = None

    def rerender_current(self, preserve_scroll: bool = True):
        target = self.content_scroll.scroll if preserve_scroll else 0.0
        self._scroll_target = None
        self._render_active_tab()
        if preserve_scroll and target > 1.0:
            self._scroll_target = target
            Clock.schedule_once(self._apply_scroll_target, 0)
            Clock.schedule_once(self._apply_scroll_target, 0.15)
        else:
            self.content_scroll.scroll_to_top()

    def switch_tab(self, key: str):
        if key not in RENDERERS:
            return
        self.active_tab = key
        self.advisor_topic = TAB_TOPIC[key]
        self.update_tab_labels()
        self._render_active_tab()
        self.content_scroll.scroll_to_top()
        self._scroll_target = None
        self.content_scroll.opacity = 0.35
        Animation(opacity=1.0, d=0.18, t="out_quad").start(self.content_scroll)
        self.update_assistant()

    def set_advisor_topic(self, topic: str):
        self.advisor_topic = topic
        self.update_assistant()

    def set_decree_filter(self, category: str):
        self.decree_filter = category
        self.rerender_current(preserve_scroll=False)

    def set_chart_metric(self, metric: str):
        self.chart_metric = metric
        self.rerender_current(preserve_scroll=True)

    # ================================================================== оверлеи
    def open_advisor(self):
        modal = AdvisorModal(self.app, self)
        self.app.open_modal(modal)
        return modal

    def open_status(self):
        modal = Modal(self.app, max_width=540)
        _modal_header(modal.box, "Положение в стране",
                      on_close=lambda: self.app.close_modal(modal))
        fill_sidebar(modal.box, self.state)
        self.app.open_modal(modal)
        return modal

    def _open_menu(self):
        modal = Modal(self.app, max_width=440)
        box = modal.box
        box.add_widget(WLabel("Меню", size=15, bold=True, color=COLORS["text"]))

        def act(fn):
            def _handler(*_a):
                self.app.close_modal(modal)
                fn()
            return _handler

        box.add_widget(Btn("Сохранить игру", on_press=act(self.on_save), kind="secondary",
                           size=10.5, bold=True, height=42))
        if os.path.exists(self.app.save_path):
            box.add_widget(Btn("Загрузить сохранение", on_press=act(self.app.load_from_menu),
                               kind="secondary", size=10.5, height=42))
        box.add_widget(Btn("Правила игры", on_press=act(self.app.show_rules), kind="secondary",
                           size=10.5, height=42))
        box.add_widget(divider())
        box.add_widget(Btn("В главное меню", on_press=act(lambda: self.on_menu_home(modal)),
                           kind="dark", size=10.5, height=42))
        box.add_widget(Btn("Выход", on_press=act(self.app.stop), kind="ghost",
                           size=10.5, height=42))
        self.app.open_modal(modal)
        return modal

    def on_menu_home(self, menu_modal=None):
        if menu_modal is not None:
            self.app.close_modal(menu_modal)
        show_confirm(
            self.app, "Выйти в главное меню?",
            "Партия сохранена автоматически. Вы сможете продолжить её с титульного экрана.",
            yes="В меню", no="Остаться", on_yes=self._go_home,
        )

    def _go_home(self):
        self.app.save_game()
        self.app.show_country_select()

    # ================================================================== действия
    def on_save(self):
        self.app.save_game()
        self.app.toast("Партия сохранена.", "success")

    def on_choose_document(self, uid: int, option_index: int):
        try:
            entry = self.state.choose_document(uid, option_index)
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(entry["result"], "info", 5.6)

    def on_issue_decree(self, decree_id: str):
        try:
            entry = self.state.issue_decree(decree_id)
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(f"{entry['title']} — указ вступил в силу.", "success", 4.6)

    def on_apply_fiscal(self, tax: float, spend: float):
        try:
            entry = self.state.apply_fiscal_policy(tax, spend)
        except GameError as exc:
            self.app.toast(str(exc), "warning")
            return
        self._eco_tax = None
        self._eco_spend = None
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(f"{entry['choice']} Манёвр оплачен: 3 ПК.", "success", 5.2)

    # ------------------------------------------------------------------ карта и войны
    def select_map_country(self, country_id: str | None):
        self.map_selected_country = country_id
        if country_id is not None:
            war = self.state.war_with(country_id)
            if war is not None:
                self.selected_war_id = war["id"]
                self.selected_sector = 1
            else:
                self.selected_war_id = None
        else:
            self.selected_war_id = None
        self.rerender_current(preserve_scroll=True)

    def select_war(self, war_id):
        war = self.state.war_by_id(war_id) if war_id is not None else None
        if war is None:
            self.selected_war_id = None
        else:
            self.selected_war_id = war["id"]
            self.map_selected_country = war["enemy_id"]
            self.selected_sector = 1
        self.rerender_current(preserve_scroll=True)

    def select_sector(self, idx: int):
        if idx in (0, 1, 2):
            self.selected_sector = idx
            self.rerender_current(preserve_scroll=True)

    def on_declare_war(self, country_id: str):
        enemy = get_country(country_id)
        show_confirm(
            self.app, f"Объявить войну — {enemy['name']}?",
            f"Это обойдётся в {WAR_DECLARE_PC} ПК и сразу ударит по одобрению и стабильности. "
            "Война увеличит расходы бюджета, замедлит рост экономики, а противник выставит "
            "армию на трёх секторах фронта. Дивизии из резерва придётся перебросить вручную. "
            "Объявить войну?",
            yes="Объявить войну", no="Отмена", danger=True,
            on_yes=lambda: self._declare_war_confirmed(country_id),
        )

    def _declare_war_confirmed(self, country_id: str):
        try:
            entry = self.state.declare_war(country_id)
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        war = self.state.war_with(country_id)
        self.selected_war_id = war["id"] if war else None
        self.map_selected_country = country_id
        self.selected_sector = 1
        self.refresh_all(preserve_scroll=False)
        self.app.toast(entry["result"], "warning", 5.6)

    def on_war_move(self, war_id, src: int, dst: int):
        try:
            self.state.transfer_division(war_id, src, dst)
        except GameError as exc:
            self.app.toast(str(exc), "warning")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)

    def on_war_order(self, war_id, sector_idx: int, order: str):
        try:
            self.state.set_sector_order(war_id, sector_idx, order)
        except GameError as exc:
            self.app.toast(str(exc), "warning")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)

    def on_war_peace(self, war_id):
        war = self.state.war_by_id(war_id)
        if war is None:
            return
        enemy = get_country(war["enemy_id"])
        avg = self.state.war_sector_avg(war)
        result = self.state.war_peace_result(war)
        label = RESULT_LABELS.get(result, result)
        show_confirm(
            self.app, "Предложить мир?",
            f"Текущий контроль фронта: {ru_number(avg, 0)}%. Условия мира сейчас: «{label}». "
            f"Переговоры стоят {PEACE_PC} ПК и сразу завершат войну с {enemy['name']}.",
            yes="Заключить мир", no="Продолжать войну",
            on_yes=lambda: self._peace_confirmed(war_id),
        )

    def _peace_confirmed(self, war_id):
        try:
            entry = self.state.offer_peace(war_id)
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        self.selected_war_id = None
        self.map_selected_country = None
        self.refresh_all(preserve_scroll=False)
        self.app.toast(entry["result"], "info", 5.6)

    def on_recruit(self):
        try:
            info = self.state.recruit_division()
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(
            f"Дивизия отправлена на подготовку — в конце месяца пополнит резерв "
            f"(расход {fmt_money(info['cost'])}).", "success", 4.6,
        )

    # ================================================================== конец месяца
    def on_end_month(self):
        st = self.state
        if st.game_over:
            return
        pending = len(st.inbox)
        if pending:
            show_confirm(
                self.app, "Завершить месяц?",
                f"На столе осталось нерешённых документов: {pending}. Они будут списаны в архив, "
                "а их возможные эффекты не сработают. Завершить месяц?",
                yes="Завершить месяц", no="Вернуться к бумагам",
                on_yes=self._do_end_month,
            )
            return
        self._do_end_month()

    def _do_end_month(self):
        st = self.state
        try:
            report = st.end_month()
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        if st.game_over:
            self.app.clear_save()
        else:
            self.app.save_game()
        show_month_report(self.app, report, st, on_closed=self._after_report)

    def _after_report(self):
        st = self.state
        if st.game_over:
            show_final(self.app, st, on_action=self.app.on_final_action)
            return
        self.active_tab = "docs"
        self.advisor_topic = "docs"
        self._scroll_target = None
        self.refresh_all(preserve_scroll=False)

    # ================================================================== смена ориентации
    def rebuild_for_width(self):
        self._eco_tax = None
        self._eco_spend = None
        self._build_ui()
        self.refresh_all(preserve_scroll=False)
