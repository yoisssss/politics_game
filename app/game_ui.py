"""Игровой экран: шапка, показатели страны, помощница и вкладки."""

from __future__ import annotations

import tkinter as tk

from .countries import MAX_PC, TOTAL_MONTHS
from .dialogs import FinalDialog, MonthReportDialog, ask_confirm
from .engine import GameError
from .theme import COLORS, f, mood_color
from .utils import (
    describe_modifier, fmt_money, fmt_pct, month_label, ru_number,
)
from .widgets import Bar, Btn, ScrollFrame, autowrap, draw_avatar


TAB_DEFS = (("docs", "Документы"), ("decrees", "Указы"), ("economy", "Экономика"))
TAB_TOPIC = {"docs": "docs", "decrees": "decrees", "economy": "economy"}
QUICK_TOPICS = (("docs", "Документы"), ("economy", "Экономика"), ("decrees", "Указы"), ("mood", "Настроение"))
ACTIVE_Q = {"bg": COLORS["accent"], "hover": COLORS["accent_hover"], "fg": COLORS["accent_text"]}
INACTIVE_Q = {"bg": COLORS["card"], "hover": COLORS["card_hover"], "fg": COLORS["text_soft"]}


def _approval_word(v: float) -> str:
    if v >= 60:
        return "высокое"
    if v >= 45:
        return "умеренное"
    if v >= 30:
        return "низкое"
    return "критическое"


def _stability_word(v: float) -> str:
    if v >= 65:
        return "устойчивая"
    if v >= 50:
        return "спокойная"
    if v >= 35:
        return "напряжённая"
    return "критическая"


class GameScreen(tk.Frame):
    def __init__(self, app, state):
        super().__init__(app, bg=COLORS["bg"])
        self.app = app
        self.state = state
        self.active_tab = "docs"
        self.advisor_topic = "docs"
        self.decree_filter = "Все"
        self.chart_metric = "gdp"
        self._build_topbar()
        self._build_content()
        self.refresh_all(preserve_scroll=False)

    # ================================================================== ШАПКА
    def _build_topbar(self):
        st = self.state
        bar = tk.Frame(self, bg=COLORS["panel"], height=64)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Frame(self, bg=COLORS["border"], height=1).pack(fill="x")

        left = tk.Frame(bar, bg=COLORS["panel"])
        left.pack(side="left", fill="y", padx=(16, 0))
        tk.Label(left, text=st.country["code"], bg=COLORS["accent"], fg=COLORS["accent_text"],
                 font=f(13, "bold"), padx=9, pady=5).pack(side="left")
        titles = tk.Frame(left, bg=COLORS["panel"])
        titles.pack(side="left", padx=(10, 0))
        tk.Label(titles, text=st.country["name"], bg=COLORS["panel"], fg=COLORS["text"],
                 font=f(13, "bold")).pack(anchor="w")
        tk.Label(titles, text=f"{st.country['leader_title']}  ·  срок 2025–2028", bg=COLORS["panel"],
                 fg=COLORS["muted"], font=f(8)).pack(anchor="w")

        right = tk.Frame(bar, bg=COLORS["panel"])
        right.pack(side="right", fill="y", padx=(0, 14))
        self.menu_btn = Btn(right, "Меню  ≡", self._post_menu, kind="dark", size=10, padx=12, pady=8)
        self.menu_btn.pack(side="right", padx=(8, 0))
        self.end_btn = Btn(right, "Завершить месяц  →", self.on_end_month, kind="primary",
                           size=10, bold=True, padx=16, pady=9)
        self.end_btn.pack(side="right")

        pill = tk.Frame(right, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        pill.pack(side="right", padx=(0, 12), pady=7)
        pill_in = tk.Frame(pill, bg=COLORS["card"])
        pill_in.pack(padx=12, pady=3)
        self.pc_pill_value = tk.Label(pill_in, text="", bg=COLORS["card"], fg=COLORS["accent"],
                                      font=f(10, "bold"))
        self.pc_pill_value.pack(anchor="w")
        self.pc_pill_sub = tk.Label(pill_in, text="", bg=COLORS["card"], fg=COLORS["muted"], font=f(7))
        self.pc_pill_sub.pack(anchor="w")

        date_col = tk.Frame(bar, bg=COLORS["panel"])
        date_col.pack(side="left", padx=(26, 0))
        self.lbl_month = tk.Label(date_col, text="", bg=COLORS["panel"], fg=COLORS["text"],
                                  font=f(13, "bold", "Georgia"))
        self.lbl_month.pack(anchor="w", pady=(9, 0))
        self.lbl_month_sub = tk.Label(date_col, text="", bg=COLORS["panel"], fg=COLORS["muted"], font=f(8))
        self.lbl_month_sub.pack(anchor="w")
        self.turn_bar = Bar(date_col, width=165, height=4, value=0, color=COLORS["accent"], bg=COLORS["panel"])
        self.turn_bar.pack(anchor="w", pady=(4, 0))

        self.menu = tk.Menu(self, tearoff=0, bg=COLORS["panel2"], fg=COLORS["text"],
                            activebackground=COLORS["card"], activeforeground=COLORS["accent"],
                            disabledforeground=COLORS["dim"], bd=0, font=f(10))
        self.menu.add_command(label="Сохранить игру", command=self.on_save)
        self.menu.add_command(label="Загрузить сохранение", command=self.on_load)
        self.menu.add_separator()
        self.menu.add_command(label="Правила игры", command=self.app.show_rules)
        self.menu.add_separator()
        self.menu.add_command(label="В главное меню", command=self.on_menu_home)
        self.menu.add_command(label="Выход", command=self.on_menu_exit)

    def _post_menu(self):
        try:
            self.menu.tk_popup(self.menu_btn.winfo_rootx(),
                               self.menu_btn.winfo_rooty() + self.menu_btn.winfo_height() + 2)
        finally:
            try:
                self.menu.grab_release()
            except tk.TclError:
                pass

    def on_save(self):
        self.app.save_game()
        self.app.toast("Партия сохранена.", "success")

    def on_load(self):
        self.app.load_from_menu()

    def on_menu_home(self):
        if not ask_confirm(self, "Выйти в главное меню?",
                           "Партия сохранена автоматически. Вы сможете продолжить её с титульного экрана.",
                           yes="В меню", no="Остаться"):
            return
        self.app.save_game()
        self.app.show_country_select()

    def on_menu_exit(self):
        self.app._on_close()

    # ================================================================== КОНТЕНТ
    def _build_content(self):
        content = tk.Frame(self, bg=COLORS["bg"])
        content.pack(fill="both", expand=True, padx=14, pady=12)
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, minsize=256)
        content.grid_columnconfigure(1, weight=1, minsize=420)
        content.grid_columnconfigure(2, minsize=330)

        # Левая колонка
        left = tk.Frame(content, bg=COLORS["panel"], width=256,
                        highlightbackground=COLORS["border"], highlightthickness=1)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_propagate(False)
        left.pack_propagate(False)  # содержимое прокручивается (pack), ширину колонки не распирает
        self.side_scroll = ScrollFrame(left, bg=COLORS["panel"])
        self.side_scroll.pack(fill="both", expand=True)

        # Центр
        center = tk.Frame(content, bg=COLORS["bg"])
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_rowconfigure(1, weight=1)
        center.grid_columnconfigure(0, weight=1)
        self.tabbar = tk.Frame(center, bg=COLORS["bg"])
        self.tabbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.tab_btns: dict[str, Btn] = {}
        self.tab_underlines: dict[str, tk.Frame] = {}
        for key, title in TAB_DEFS:
            tab = tk.Frame(self.tabbar, bg=COLORS["bg"])
            tab.pack(side="left", padx=(0, 6))
            btn = Btn(tab, title, lambda k=key: self.switch_tab(k), kind="ghost",
                      size=10, bold=True, padx=15, pady=9)
            btn.pack(fill="x")
            underline = tk.Frame(tab, bg=COLORS["bg"], height=3)
            underline.pack(fill="x")
            self.tab_btns[key] = btn
            self.tab_underlines[key] = underline
        self.tab_hint = tk.Label(self.tabbar, text="", bg=COLORS["bg"], fg=COLORS["dim"], font=f(8))
        self.tab_hint.pack(side="right", anchor="s", pady=(0, 6))

        wrap = tk.Frame(center, bg=COLORS["bg"])
        wrap.grid(row=1, column=0, sticky="nsew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        self.docs_scroll = ScrollFrame(wrap, bg=COLORS["bg"])
        self.decrees_scroll = ScrollFrame(wrap, bg=COLORS["bg"])
        self.economy_scroll = ScrollFrame(wrap, bg=COLORS["bg"])
        self.tab_scrolls = {"docs": self.docs_scroll, "decrees": self.decrees_scroll,
                            "economy": self.economy_scroll}
        self.tab_frames = {"docs": self.docs_scroll, "decrees": self.decrees_scroll,
                           "economy": self.economy_scroll}
        for fr in self.tab_frames.values():
            fr.grid(row=0, column=0, sticky="nsew")
            fr.grid_remove()

        # Правая колонка — Марта
        self._build_assistant(content)

    def _build_assistant(self, parent):
        panel = tk.Frame(parent, bg=COLORS["panel"], width=330,
                         highlightbackground=COLORS["border"], highlightthickness=1)
        panel.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        panel.grid_propagate(False)
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        top = tk.Frame(panel, bg=COLORS["panel"])
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        avatar = tk.Canvas(top, width=82, height=82, bg=COLORS["panel"], highlightthickness=0, bd=0)
        avatar.pack(side="left")
        draw_avatar(avatar, 82)
        name_col = tk.Frame(top, bg=COLORS["panel"])
        name_col.pack(side="left", padx=(12, 0), fill="y")
        tk.Label(name_col, text="Марта", bg=COLORS["panel"], fg=COLORS["text"],
                 font=f(18, "bold", "Georgia")).pack(anchor="w", pady=(8, 0))
        tk.Label(name_col, text="личная помощница", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(9)).pack(anchor="w")
        status = tk.Frame(name_col, bg=COLORS["panel"])
        status.pack(anchor="w", pady=(6, 0))
        tk.Label(status, text="●", bg=COLORS["panel"], fg=COLORS["green"], font=f(8)).pack(side="left")
        tk.Label(status, text=" на связи 24/7", bg=COLORS["panel"], fg=COLORS["green"],
                 font=f(8, "bold")).pack(side="left")

        sf = ScrollFrame(panel, bg=COLORS["panel"])
        sf.grid(row=1, column=0, sticky="nsew")
        self.assistant_scroll = sf
        body = sf.inner

        bubble = tk.Frame(body, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        bubble.pack(fill="x", padx=14, pady=(4, 10))
        tk.Label(bubble, text="СОВЕТ МАРТЫ", bg=COLORS["card"], fg=COLORS["accent"],
                 font=f(8, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.adv_label = tk.Label(bubble, text="", bg=COLORS["card"], fg=COLORS["text"], font=f(10),
                                  justify="left", anchor="w")
        self.adv_label.pack(fill="x", padx=12, pady=(0, 12))
        autowrap(self.adv_label, bubble, padding=24, min_wrap=210)

        tk.Label(body, text="СПРОСИТЬ МАРТУ", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w", padx=16, pady=(4, 6))
        quick = tk.Frame(body, bg=COLORS["panel"])
        quick.pack(fill="x", padx=12)
        for i in range(2):
            quick.grid_columnconfigure(i, weight=1, uniform="quick")
        self.quick_btns: dict[str, Btn] = {}
        for i, (key, label) in enumerate(QUICK_TOPICS):
            r, c = divmod(i, 2)
            btn = Btn(quick, label, lambda k=key: self.set_advisor_topic(k), kind="secondary",
                      size=9, bold=True, padx=8, pady=8)
            btn.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
            self.quick_btns[key] = btn

        tip = tk.Frame(body, bg=COLORS["panel2"], highlightbackground=COLORS["border"], highlightthickness=1)
        tip.pack(fill="x", padx=14, pady=(12, 4))
        tip_txt = ("Марта анализирует ситуацию и предлагает решения, но окончательный выбор всегда за вами. "
                   "Её совет можно спросить в любой момент.")
        lbl = tk.Label(tip, text=tip_txt, bg=COLORS["panel2"], fg=COLORS["muted"], font=f(8),
                       justify="left", anchor="w")
        lbl.pack(fill="x", padx=10, pady=8)
        autowrap(lbl, tip, padding=20, min_wrap=200)
        self.asst_stats = tk.Label(body, text="", bg=COLORS["panel"], fg=COLORS["dim"], font=f(8),
                                   justify="left", anchor="w")
        self.asst_stats.pack(fill="x", padx=16, pady=(8, 12))
        autowrap(self.asst_stats, body, padding=32, min_wrap=200)

    # ================================================================== ОБНОВЛЕНИЕ
    def refresh_all(self, preserve_scroll: bool = True, update_assistant: bool = True):
        old_y = 0.0
        if preserve_scroll and self.active_tab in self.tab_scrolls:
            old_y = self.tab_scrolls[self.active_tab].canvas.yview()[0]
        self.refresh_topbar()
        self.render_sidebar()
        self.update_tab_labels()
        self._show_only_active_frame()
        self._render_active_tab()
        if preserve_scroll and old_y > 0:
            self.update_idletasks()
            self.tab_scrolls[self.active_tab].canvas.yview_moveto(old_y)
        if update_assistant:
            self.update_assistant()
        else:
            self._update_quick_buttons()

    def refresh_topbar(self):
        st = self.state
        self.lbl_month.configure(text=month_label(st.turn))
        last = st.turn >= TOTAL_MONTHS
        self.lbl_month_sub.configure(
            text=f"Месяц {st.turn} из {TOTAL_MONTHS}  ·  осталось {st.months_left}")
        self.turn_bar.set(st.turn / TOTAL_MONTHS * 100.0)
        self.pc_pill_value.configure(text=f"ПК  {int(round(st.pc))} / {MAX_PC}")
        self.pc_pill_sub.configure(text=f"+{ru_number(st.pc_income(), 1)} ПК в месяц")
        self.end_btn.reset_text("Завершить срок  →" if last else "Завершить месяц  →")
        if st.game_over:
            self.end_btn.set_enabled(False, "Срок завершён")

    def update_tab_labels(self):
        st = self.state
        for key, title in TAB_DEFS:
            text = title
            if key == "docs":
                text = f"Документы  ·  {len(st.inbox)}"
            elif key == "decrees":
                text = "Указы"
            self.tab_btns[key].configure(text=text)
        if self.active_tab == "docs":
            self.tab_hint.configure(text="решения вступают в силу сразу")
        elif self.active_tab == "decrees":
            self.tab_hint.configure(text="указы действуют до конца партии")
        else:
            self.tab_hint.configure(text="налоги, расходы и графики")

    def _update_tab_styles(self):
        for key, btn in self.tab_btns.items():
            active = key == self.active_tab
            if active:
                btn._style = {"bg": COLORS["card"], "hover": COLORS["card"], "fg": COLORS["accent"]}
            else:
                btn._style = {"bg": COLORS["bg"], "hover": COLORS["panel2"], "fg": COLORS["muted"]}
            btn.configure(bg=btn._style["bg"], fg=btn._style["fg"])
            self.tab_underlines[key].configure(bg=COLORS["accent"] if active else COLORS["bg"])

    def _show_only_active_frame(self):
        for key, fr in self.tab_frames.items():
            if key == self.active_tab:
                fr.grid()
            else:
                fr.grid_remove()
        self._update_tab_styles()

    def _render_active_tab(self):
        from . import tabs
        renderers = {"docs": tabs.render_documents, "decrees": tabs.render_decrees,
                     "economy": tabs.render_economy}
        renderers[self.active_tab](self)

    def rerender_current(self, preserve_scroll: bool = True):
        old_y = self.tab_scrolls[self.active_tab].canvas.yview()[0] if preserve_scroll else 0.0
        self._render_active_tab()
        if preserve_scroll and old_y > 0:
            self.update_idletasks()
            self.tab_scrolls[self.active_tab].canvas.yview_moveto(old_y)

    def switch_tab(self, key: str):
        if key not in self.tab_frames:
            return
        self.active_tab = key
        self._show_only_active_frame()
        self.update_tab_labels()
        self.advisor_topic = TAB_TOPIC[key]
        self._render_active_tab()
        self.tab_scrolls[key].scroll_to_top()
        self.update_assistant()

    def set_advisor_topic(self, topic: str):
        self.advisor_topic = topic
        self.update_assistant()

    def set_decree_filter(self, category: str):
        self.decree_filter = category
        self.rerender_current(preserve_scroll=False)
        self.tab_scrolls["decrees"].scroll_to_top()

    def set_chart_metric(self, metric: str):
        self.chart_metric = metric
        self.rerender_current(preserve_scroll=True)

    def _update_quick_buttons(self):
        for key, btn in self.quick_btns.items():
            active = key == self.advisor_topic
            btn._style = ACTIVE_Q if active else INACTIVE_Q
            btn.configure(bg=btn._style["bg"], fg=btn._style["fg"])

    def update_assistant(self):
        st = self.state
        if self.advisor_topic in ("docs", "economy", "decrees", "mood") and not (
                self.advisor_topic == "decrees" and False):
            text = st.advisor_brief(self.advisor_topic)
        else:
            text = st.advisor_brief("auto")
        self.adv_label.configure(text=text)
        self._update_quick_buttons()
        docs_total = len([e for e in st.decisions_log if e["kind"] == "doc"])
        self.asst_stats.configure(
            text=f"Решений по документам: {docs_total}  ·  указов: {len(st.decrees_done)}  ·  "
                 f"активных программ: {len(st.modifiers)}")
        self.assistant_scroll.canvas.yview_moveto(0.0)

    # ================================================================== БОКОВАЯ ПАНЕЛЬ
    def render_sidebar(self):
        st = self.state
        sf = self.side_scroll
        sf.clear()
        body = sf.inner
        tk.Label(body, text="ПОЛОЖЕНИЕ В СТРАНЕ", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w", padx=14, pady=(12, 6))

        # Три ключевых индикатора
        for title, value, color, word, bar_val, sub in (
            ("Одобрение", fmt_pct(st.approval, 0), mood_color(st.approval),
             _approval_word(st.approval), st.approval, "порог отставки — 8% три месяца подряд"),
            ("Стабильность", fmt_pct(st.stability, 0), mood_color(st.stability),
             _stability_word(st.stability), st.stability, "при 0% правительство падает"),
            ("Полит. капитал", f"{int(round(st.pc))} / {MAX_PC}", COLORS["accent"],
             f"+{ru_number(st.pc_income(), 1)} в месяц", st.pc, "валюта для издания указов"),
        ):
            card = tk.Frame(body, bg=COLORS["panel2"], highlightbackground=COLORS["border"],
                            highlightthickness=1)
            card.pack(fill="x", padx=10, pady=4)
            top = tk.Frame(card, bg=COLORS["panel2"])
            top.pack(fill="x", padx=10, pady=(8, 2))
            tk.Label(top, text=title, bg=COLORS["panel2"], fg=COLORS["text_soft"], font=f(9)).pack(side="left")
            tk.Label(top, text=value, bg=COLORS["panel2"], fg=color, font=f(13, "bold")).pack(side="right")
            bar = Bar(card, width=210, height=7, value=bar_val, color=color, bg=COLORS["panel2"])
            bar.pack(fill="x", padx=10, pady=(2, 3))
            sub_lbl = tk.Label(card, text=f"{word}  ·  {sub}", bg=COLORS["panel2"], fg=COLORS["muted"],
                               font=f(8), anchor="w", justify="left")
            sub_lbl.pack(fill="x", padx=10, pady=(0, 7))
            autowrap(sub_lbl, card, padding=26, min_wrap=120)

        # Экономические показатели
        tk.Label(body, text="ЭКОНОМИКА", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w", padx=14, pady=(10, 4))
        grid = tk.Frame(body, bg=COLORS["panel"])
        grid.pack(fill="x", padx=8)
        for i in range(2):
            grid.grid_columnconfigure(i, weight=1, uniform="side")
        bp = st.budget_preview()
        forecast = st.forecast_growth_real()
        inf = st.inflation
        inf_color = COLORS["green"] if inf <= 4 else (COLORS["accent"] if inf <= 10 else COLORS["red"])
        unemp = st.unemployment
        u_color = COLORS["green"] if unemp <= 5 else (COLORS["accent"] if unemp <= 8 else COLORS["red"])
        debt = st.debt_ratio
        d_color = COLORS["green"] if debt < 60 else (COLORS["accent"] if debt < 100 else COLORS["orange"])
        quality = st.quality_index
        growth_color = COLORS["green"] if forecast >= 2 else (COLORS["accent"] if forecast >= 0.8 else COLORS["red"])
        stat_items = [
            ("ВВП", fmt_money(st.gdp), COLORS["text"], f"{fmt_int_local(st.gdp_per_capita)} $ на человека"),
            ("Рост ВВП", fmt_pct(forecast, 1, True), growth_color, "реальный, прогноз"),
            ("Инфляция", fmt_pct(inf, 1), inf_color, "цель — 3%"),
            ("Безработица", fmt_pct(unemp, 1), u_color, f"структурная {fmt_pct(st.unemployment_struct, 1)}"),
            ("Казна", fmt_money(st.treasury, digits=1), COLORS["text"],
             f"баланс {fmt_money(bp['balance'], signed=True)}/мес"),
            ("Госдолг", fmt_pct(debt, 0) + " ВВП", d_color, f"ставка {fmt_pct(st.interest_rate(), 1)}"),
            ("Качество жизни", ru_number(quality, 1), COLORS["blue"], "средний индекс"),
            ("Деловой климат", ru_number(st.indices["business"], 0), COLORS["purple"], "индекс 0–100"),
        ]
        for idx, (label, value, color, sub) in enumerate(stat_items):
            r, c = divmod(idx, 2)
            box = tk.Frame(grid, bg=COLORS["panel2"], highlightbackground=COLORS["border"],
                           highlightthickness=1)
            box.grid(row=r, column=c, sticky="nsew", padx=2, pady=2)
            tk.Label(box, text=label, bg=COLORS["panel2"], fg=COLORS["muted"],
                     font=f(8), anchor="w").pack(fill="x", padx=8, pady=(6, 0))
            tk.Label(box, text=value, bg=COLORS["panel2"], fg=color,
                     font=f(11, "bold"), anchor="w").pack(fill="x", padx=8)
            tk.Label(box, text=sub, bg=COLORS["panel2"], fg=COLORS["dim"], font=f(7),
                     anchor="w").pack(fill="x", padx=8, pady=(0, 6))

        # Активные программы
        tk.Label(body, text="АКТИВНЫЕ ПРОГРАММЫ", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        if not st.modifiers:
            lbl = tk.Label(body, text="Пока нет долгосрочных программ. Они появляются после указов и решений с отложенным эффектом.",
                           bg=COLORS["panel"], fg=COLORS["dim"], font=f(8), justify="left", anchor="w")
            lbl.pack(fill="x", padx=14, pady=(0, 10))
            autowrap(lbl, body, padding=28, min_wrap=170)
        else:
            for mod in st.modifiers[:6]:
                card = tk.Frame(body, bg=COLORS["panel2"], highlightbackground=COLORS["border"],
                                highlightthickness=1)
                card.pack(fill="x", padx=10, pady=3)
                top = tk.Frame(card, bg=COLORS["panel2"])
                top.pack(fill="x", padx=9, pady=(6, 0))
                name = tk.Label(top, text=mod["label"], bg=COLORS["panel2"], fg=COLORS["text"],
                                font=f(8, "bold"), anchor="w", justify="left")
                name.pack(side="left", fill="x", expand=True)
                tk.Label(top, text=f"{mod['months']} мес.", bg=COLORS["panel2"], fg=COLORS["accent"],
                         font=f(8, "bold")).pack(side="right", padx=(6, 0))
                desc = describe_modifier(mod, st.gdp).replace("В течение", "Ещё")
                lbl = tk.Label(card, text=desc, bg=COLORS["panel2"], fg=COLORS["muted"], font=f(7),
                               justify="left", anchor="w")
                lbl.pack(fill="x", padx=9, pady=(1, 6))
            if len(st.modifiers) > 6:
                tk.Label(body, text=f"и ещё {len(st.modifiers) - 6} программ…", bg=COLORS["panel"],
                         fg=COLORS["dim"], font=f(8)).pack(anchor="w", padx=14, pady=(2, 8))
        tk.Frame(body, bg=COLORS["panel"], height=8).pack(fill="x")
        sf.canvas.yview_moveto(0.0)

    # ================================================================== ДЕЙСТВИЯ
    def on_choose_document(self, uid: int, option_index: int):
        try:
            entry = self.state.choose_document(uid, option_index)
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(entry["result"], "info", 5600)

    def on_issue_decree(self, decree_id: str):
        try:
            entry = self.state.issue_decree(decree_id)
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(f"{entry['title']} — указ вступил в силу.", "success", 4600)

    def on_apply_fiscal(self, tax: float, spend: float):
        try:
            entry = self.state.apply_fiscal_policy(tax, spend)
        except GameError as exc:
            self.app.toast(str(exc), "warning")
            return
        self.app.save_game()
        self.refresh_all(preserve_scroll=True)
        self.app.toast(f"{entry['choice']} Манёвр оплачен: 3 ПК.", "success", 5200)

    def on_end_month(self):
        st = self.state
        if st.game_over:
            return
        pending = len(st.inbox)
        if pending:
            if not ask_confirm(self, "Завершить месяц?",
                               f"На столе осталось нерешённых документов: {pending}. Они будут списаны в архив, "
                               "а их возможные эффекты не сработают. Завершить месяц?",
                               yes="Завершить месяц", no="Вернуться к бумагам"):
                return
        try:
            report = st.end_month()
        except GameError as exc:
            self.app.toast(str(exc), "error")
            return
        if st.game_over:
            self.app.clear_save()
        else:
            self.app.save_game()
        dlg = MonthReportDialog(self, report, st)
        self.wait_window(dlg)
        if st.game_over:
            final = FinalDialog(self, st)
            self.wait_window(final)
            action = final.action
            if action == "exit":
                self.app._on_close()
            else:
                self.app.show_country_select()
            return
        # Новый месяц — возвращаемся к документам.
        self.active_tab = "docs"
        self.advisor_topic = "docs"
        self._show_only_active_frame()
        self.update_tab_labels()
        self.refresh_all(preserve_scroll=False)
        self.tab_scrolls["docs"].scroll_to_top()


def fmt_int_local(value: float) -> str:
    return f"{int(round(value)):,}".replace(",", " ")
