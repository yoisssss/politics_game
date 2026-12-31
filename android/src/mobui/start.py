"""Титульный экран: выбор страны и досье."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout

from app.countries import COUNTRIES, DIFFICULTY_COLORS, get_country
from app.decrees import COMMON_DECREES, COUNTRY_DECREES
from app.documents import DOCUMENT_TEMPLATES
from app.engine import peek_save
from app.theme import COLORS
from app.utils import (
    INDEX_LABELS, fmt_int, fmt_money, fmt_pct, ru_number, ru_plural,
)
from .texts import country_tip, pop_text
from .theme import rgba
from .widgets import (
    ACTIVE_STYLE, Avatar, AutoBtn, Bar, Btn, ChipRow, INACTIVE_TAB_STYLE,
    LineLabel, Panel, TapPanel, VScroll, WLabel, add_grid_tiles, card, divider,
    grid_container, hbox, info_tile, logical_width, stat_tile, vbox,
)


class CountrySelectScreen(FloatLayout):
    def __init__(self, app, **kw):
        super().__init__(size_hint=(1, 1), **kw)
        self.app = app
        self.selected_id = "russia"
        self.save_info = peek_save(app.save_path)
        self._wide = logical_width() >= 680
        self._side_w = min(264.0, max(208.0, logical_width() * 0.27))
        self.chip_row = None
        self.list_scroll = None
        self.dossier_scroll = None
        self._build()

    # ------------------------------------------------------------------ построение
    def _build(self):
        self.clear_widgets()
        lw = logical_width()
        panel = Panel(bg=COLORS["bg"], border=None, radius=0, padding=0, spacing=0,
                      size_hint=(1, 1), auto_height=False)
        self.add_widget(panel)

        panel.add_widget(Panel(bg=COLORS["accent"], border=None, radius=0, padding=0,
                               spacing=0, auto_height=False, size_hint_y=None, height=dp(3)))
        self._build_header(panel, lw)
        body = self._build_body(lw)
        panel.add_widget(body)
        self._build_footer(panel)

    def _build_header(self, parent, lw: float):
        head = vbox(spacing=2, padding=(12, 8, 12, 6))
        row = hbox(spacing=8)
        title_col = vbox(spacing=0)
        title_size = 21 if self._wide else 17.5
        title_col.add_widget(WLabel("КАБИНЕТ МИНИСТРОВ", size=title_size, bold=True,
                                    color=COLORS["accent"]))
        sub = ("Симулятор государственного управления  ·  2025–2028" if self._wide
               else "Симулятор госуправления  ·  2025–2028")
        title_col.add_widget(WLabel(sub, size=9.5 if self._wide else 8.6,
                                    color=COLORS["muted"]))
        row.add_widget(title_col)
        row.add_widget(Btn("Правила игры", on_press=lambda *_: self.app.show_rules(),
                           kind="secondary", size=8.8, bold=True, height=34, width=dp(104)))
        head.add_widget(row)
        decrees_per_country = len(COMMON_DECREES) + len(next(iter(COUNTRY_DECREES.values())))
        n_templates = len(DOCUMENT_TEMPLATES)
        meta = (f"{len(COUNTRIES)} стран  ·  48 месяцев  ·  {decrees_per_country} указов у страны  ·  "
                f"карта мира и войны  ·  {n_templates} "
                f"{ru_plural(n_templates, 'сюжет', 'сюжета', 'сюжетов')}")
        head.add_widget(WLabel(meta, size=8.2, color=COLORS["dim"]))
        parent.add_widget(head)

    def _build_body(self, lw: float) -> BoxLayout:
        if self._wide:
            body = BoxLayout(orientation="horizontal", size_hint_y=1, spacing=dp(8),
                             padding=[dp(12), dp(0), dp(12), dp(6)])
            self.list_scroll = VScroll(padding=8, spacing=5, bg=COLORS["panel"],
                                       border=COLORS["border"], radius=12,
                                       size_hint=(None, 1), width=dp(self._side_w))
            self._fill_country_list()
            body.add_widget(self.list_scroll)
            self.dossier_scroll = VScroll(padding=12, spacing=8, bg=COLORS["panel"],
                                          border=COLORS["border"], radius=12)
            body.add_widget(self.dossier_scroll)
            self.chip_row = None
        else:
            body = BoxLayout(orientation="vertical", size_hint_y=1, spacing=dp(6),
                             padding=[dp(10), dp(0), dp(10), dp(6)])
            self.chip_row = ChipRow(height=40, spacing=6)
            self._fill_chip_row()
            body.add_widget(self.chip_row)
            self.dossier_scroll = VScroll(padding=12, spacing=8, bg=COLORS["panel"],
                                          border=COLORS["border"], radius=12)
            body.add_widget(self.dossier_scroll)
            self.list_scroll = None
        self._render_dossier()
        return body

    def _fill_chip_row(self):
        row = self.chip_row
        if row is None:
            return
        row.clear_items()
        for c in COUNTRIES:
            active = c["id"] == self.selected_id
            row.add_item(AutoBtn(
                c["name"],
                on_press=lambda cid=c["id"]: self.select_country(cid),
                style=ACTIVE_STYLE if active else INACTIVE_TAB_STYLE,
                size=9, bold=active, min_width=62, height=34,
            ))

    def _fill_country_list(self):
        box = self.list_scroll.content
        from .widgets import clear_box
        clear_box(box)
        box.add_widget(LineLabel("ВЫБЕРИТЕ СТРАНУ", size=8.6, bold=True, color=COLORS["accent"]))
        box.add_widget(LineLabel("коснитесь, чтобы открыть досье", size=8, color=COLORS["dim"]))
        for c in COUNTRIES:
            active = c["id"] == self.selected_id
            diff_color = DIFFICULTY_COLORS.get(c["difficulty"], COLORS["accent"])
            item = TapPanel(
                on_tap=lambda cid=c["id"]: self.select_country(cid),
                bg=COLORS["card"] if active else COLORS["panel2"],
                border=COLORS["accent"] if active else COLORS["border"],
                radius=9, padding=(9, 6, 9, 7), spacing=1,
            )
            top = hbox(spacing=5)
            top.add_widget(WLabel(c["name"], size=10.2, bold=True,
                                  color=COLORS["text"] if active else COLORS["text_soft"]))
            top.add_widget(LineLabel(c["difficulty"], size=8.2, bold=True, color=diff_color,
                                     size_hint_x=None, width=dp(62), align="right"))
            item.add_widget(top)
            bottom = hbox(spacing=5)
            bottom.add_widget(LineLabel(f"ВВП {fmt_money(c['gdp'], digits=2 if c['gdp'] >= 1000 else 0)}",
                                        size=8, color=COLORS["muted"]))
            bottom.add_widget(LineLabel(pop_text(c["population"]), size=8, color=COLORS["muted"],
                                        size_hint_x=None, width=dp(76), align="right"))
            item.add_widget(bottom)
            box.add_widget(item)
        self.list_scroll._sync_layout()
        self.list_scroll.scroll_to_top()

    def _build_footer(self, parent):
        foot = vbox(spacing=5, padding=(12, 4, 12, 10))
        if self.save_info:
            info = self.save_info
            foot.add_widget(WLabel(f"Сохранение: {info['country_name']} · {info['month_label']}",
                                   size=8.2, color=COLORS["muted"]))
        row = hbox(spacing=8)
        row.add_widget(Btn("Начать правление  →", on_press=lambda *_: self._start_selected(),
                           kind="primary", size=10.5, bold=True, height=44, size_hint_x=1))
        if self.save_info:
            row.add_widget(Btn("Продолжить партию", on_press=lambda *_: self.app.continue_game(),
                               kind="secondary", size=9.6, bold=True, height=44, size_hint_x=1))
        foot.add_widget(row)
        if not self.save_info:
            foot.add_widget(WLabel("Одно решение в месяц меняет судьбу страны.",
                                   size=8.3, color=COLORS["dim"], align="center"))
        parent.add_widget(foot)

    # ------------------------------------------------------------------ досье
    def select_country(self, country_id: str):
        if country_id == self.selected_id:
            return
        self.selected_id = country_id
        if self._wide and self.list_scroll is not None:
            self._fill_country_list()
        elif self.chip_row is not None:
            self._fill_chip_row()
        self._render_dossier()

    def _render_dossier(self):
        scroll = self.dossier_scroll
        if scroll is None:
            return
        from .widgets import clear_box
        box = scroll.content
        clear_box(box)
        self._fill_dossier(box, get_country(self.selected_id))
        scroll._sync_layout()
        scroll.scroll_to_top()
        scroll.opacity = 0.35
        Animation(opacity=1.0, d=0.2, t="out_quad").start(scroll)

    def _fill_dossier(self, box, c: dict):
        head = hbox(spacing=10, padding=(0, 2, 0, 0))
        badge = Panel(bg=COLORS["accent"], border=None, radius=8, padding=(9, 5, 9, 5), spacing=0,
                      size_hint=(None, None), width=dp(48), auto_height=True)
        badge.add_widget(WLabel(c["code"], size=12.5, bold=True, color=COLORS["accent_text"],
                                align="center"))
        head.add_widget(badge)
        title_col = vbox(spacing=2)
        title_col.add_widget(WLabel(c["name"], size=19, bold=True, color=COLORS["text"]))
        diff_color = DIFFICULTY_COLORS.get(c["difficulty"], COLORS["accent"])
        meta = hbox(spacing=4)
        meta.add_widget(LineLabel(c["leader_title"], size=8.6, color=COLORS["muted"]))
        meta.add_widget(LineLabel(f"·  сложность: {c['difficulty']}", size=8.6, bold=True,
                                  color=diff_color, size_hint_x=None, width=dp(132), align="right"))
        title_col.add_widget(meta)
        head.add_widget(title_col)
        box.add_widget(head)

        box.add_widget(WLabel(c["description"], size=9.8, color=COLORS["text_soft"]))
        box.add_widget(WLabel("  ·  ".join(c["tags"]), size=8.8, bold=True, color=COLORS["accent"]))
        box.add_widget(divider())

        box.add_widget(LineLabel("СТАРТОВЫЕ ПОКАЗАТЕЛИ", size=8.3, bold=True, color=COLORS["muted"]))
        gdp_pc = c["gdp"] / c["population"] * 1000.0
        stats = [
            ("ВВП", fmt_money(c["gdp"]), COLORS["text"]),
            ("ВВП на душу", fmt_int(gdp_pc) + " $", COLORS["text"]),
            ("Население", pop_text(c["population"]) + " чел.", COLORS["text"]),
            ("Потенциальный рост", ru_number(c["growth_base"], 1, True) + "%", COLORS["green"]),
            ("Инфляция", fmt_pct(c["inflation"], 1),
             COLORS["red"] if c["inflation"] > 10 else (COLORS["orange"] if c["inflation"] > 4.5 else COLORS["green"])),
            ("Безработица", fmt_pct(c["unemployment"], 1),
             COLORS["green"] if c["unemployment"] <= 5 else (COLORS["accent"] if c["unemployment"] <= 7.5 else COLORS["red"])),
            ("Госдолг", fmt_pct(c["debt"], 0) + " ВВП",
             COLORS["green"] if c["debt"] < 60 else (COLORS["accent"] if c["debt"] < 100 else COLORS["orange"])),
            ("Налоги / расходы", f"{ru_number(c['tax_rate'], 0)}% / {ru_number(c['spending_rate'], 1)}% ВВП",
             COLORS["text_soft"]),
            ("Одобрение", fmt_pct(c["approval"], 0),
             COLORS["green"] if c["approval"] >= 55 else (COLORS["accent"] if c["approval"] >= 42 else COLORS["red"])),
            ("Стабильность", fmt_pct(c["stability"], 0),
             COLORS["green"] if c["stability"] >= 60 else (COLORS["accent"] if c["stability"] >= 48 else COLORS["red"])),
        ]
        cols = 2 if not self._wide else (3 if logical_width() >= 1120 else 2)
        grid = grid_container(cols, spacing=5)
        tiles = [stat_tile(label, value, value_color=color, value_size=11.5,
                           padding=(9, 6, 9, 6)) for label, value, color in stats]
        add_grid_tiles(grid, tiles, cols)
        box.add_widget(grid)

        box.add_widget(LineLabel("КАЧЕСТВО ЖИЗНИ И ИНСТИТУТЫ", size=8.3, bold=True,
                                 color=COLORS["muted"], ))
        idx_grid = grid_container(2, spacing=5)
        for key, label in INDEX_LABELS.items():
            val = float(c["indices"][key])
            bar_color = (COLORS["green"] if val >= 65 else
                         (COLORS["accent"] if val >= 50 else COLORS["orange"]))
            cell = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=9,
                         padding=(9, 5, 9, 7), spacing=3)
            top = hbox(spacing=4)
            top.add_widget(LineLabel(label, size=8.8, color=COLORS["text_soft"]))
            top.add_widget(LineLabel(ru_number(val, 0), size=10.5, bold=True, color=COLORS["text"],
                                     size_hint_x=None, width=dp(38), align="right"))
            cell.add_widget(top)
            cell.add_widget(Bar(value=val, color=bar_color, bg=COLORS["panel"], thickness=5,
                                animate=True))
            idx_grid.add_widget(cell)
        box.add_widget(idx_grid)

        adv = Panel(bg=COLORS["card"], border=COLORS["border_light"], radius=11,
                    padding=(10, 8, 10, 9), spacing=6, orientation="horizontal")
        adv.add_widget(Avatar(46, pos_hint={"center_y": 0.5}))
        col = vbox(spacing=2)
        col.add_widget(LineLabel("Марта о стране", size=8.6, bold=True, color=COLORS["accent"]))
        col.add_widget(WLabel(country_tip(c), size=9.5, color=COLORS["text"]))
        adv.add_widget(col)
        box.add_widget(adv)

    # ------------------------------------------------------------------ действия
    def _start_selected(self):
        self.app.start_new_game(self.selected_id)

    def rebuild_for_width(self):
        self._wide = logical_width() >= 680
        self._side_w = min(264.0, max(208.0, logical_width() * 0.27))
        self.chip_row = None
        self.list_scroll = None
        self.dossier_scroll = None
        self.save_info = peek_save(self.app.save_path)
        self._build()
