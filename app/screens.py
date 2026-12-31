"""Главное окно приложения и экран выбора страны."""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from .anim import blend_hex, replace_tween
from .countries import COUNTRIES, DIFFICULTY_COLORS, get_country
from .decrees import COMMON_DECREES, COUNTRY_DECREES
from .dialogs import RulesDialog, ask_confirm
from .documents import DOCUMENT_TEMPLATES
from .engine import GameError, GameState, peek_save
from .theme import COLORS
from .utils import (
    INDEX_LABELS, fmt_int, fmt_money, fmt_pct, ru_number, ru_plural,
)
from .widgets import Bar, Btn, ScrollFrame, autowrap, draw_avatar, setup_ttk_styles


def resolve_base_dir() -> Path:
    """Папка для saves/ и данных: рядом с .exe в сборке PyInstaller, иначе корень проекта."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = resolve_base_dir()
SAVE_PATH = BASE_DIR / "saves" / "savegame.json"

# Родительный падеж для фразы «Вы — президент Турции».
COUNTRY_GENITIVE = {
    "russia": "России",
    "usa": "Соединённых Штатов",
    "china": "Китая",
    "germany": "Германии",
    "france": "Франции",
    "uk": "Великобритании",
    "japan": "Японии",
    "india": "Индии",
    "brazil": "Бразилии",
    "turkey": "Турции",
    "kazakhstan": "Казахстана",
    "poland": "Польши",
    "korea": "Южной Кореи",
    "canada": "Канады",
    "australia": "Австралии",
    "argentina": "Аргентины",
}


def leader_intro(c: dict) -> str:
    """Фраза-приветствие: «Вы — президент Турции»."""
    title = c["leader_title"].lower()
    # «Председатель КНР Китая» звучит тавтологично — оставляем только должность.
    if c["id"] == "china":
        return f"Вы — {title}."
    return f"Вы — {title} {COUNTRY_GENITIVE.get(c['id'], c['name'])}."


def _pop_text(value: float) -> str:
    if value >= 100:
        return ru_number(value, 0) + " млн"
    return ru_number(value, 1) + " млн"


def _country_tip(c: dict) -> str:
    """Короткий совет Марты о стартовых вызовах страны."""
    tips: list[str] = []
    if c["inflation"] >= 15:
        tips.append(f"инфляция {fmt_pct(c['inflation'], 0)} — главный риск: без доверия к Центробанку рейтинг рухнет")
    elif c["inflation"] > 5:
        tips.append(f"инфляция {fmt_pct(c['inflation'])} выше комфортной — следите за ценами и не разгоняйте спрос")
    if c["approval"] < 42:
        tips.append(f"стартовое одобрение всего {fmt_pct(c['approval'], 0)} — первые месяцы лучше не злить людей")
    if c["debt"] >= 100:
        tips.append(f"долг {fmt_pct(c['debt'], 0)} ВВП — с осторожностью берите новые кредиты")
    if c["unemployment"] > 7:
        tips.append(f"безработица {fmt_pct(c['unemployment'])} — нужны рабочие места и инвестиции")
    if c["tax_rate"] > 40:
        tips.append("высокие налоги давят на экономику — но их снижение ударит по казне")
    if not tips:
        avg = sum(c["indices"].values()) / len(c["indices"])
        tips.append("стартовые показатели сбалансированы — можно действовать смело и не копить проблемы"
                    if avg >= 60 else "экономика стабильна, но качество жизни требует инвестиций")
    return "Мой совет: " + "; ".join(tips[:2]) + "."


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Кабинет министров — симулятор государственного управления")
        self.configure(bg=COLORS["bg"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(1420, max(1200, sw - 80), sw - 20)
        h = min(900, max(680, sh - 110), sh - 70)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 16)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(min(1200, sw - 20), min(680, sh - 60))
        setup_ttk_styles(self)
        self.save_path = SAVE_PATH
        self.state: GameState | None = None
        self.screen: tk.Widget | None = None
        self._toast_label: tk.Label | None = None
        self._toast_after: str | None = None
        self._toast_tween = None
        self._toast_dying: tk.Label | None = None
        self.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._on_mousewheel(e, direction=1), add="+")
        self.bind_all("<Button-5>", lambda e: self._on_mousewheel(e, direction=-1), add="+")
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_country_select()

    # ------------------------------------------------------------------ прокрутка
    def _on_mousewheel(self, event, direction: int | None = None):
        try:
            widget = self.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return None
        w = widget
        while w is not None:
            if isinstance(w, ScrollFrame):
                if direction is not None:
                    delta = direction
                else:
                    delta = -int(event.delta / 120) if event.delta else 0
                if delta:
                    w.on_mousewheel(delta)
                return "break"
            w = getattr(w, "master", None)
        return None

    # ------------------------------------------------------------------ экраны
    def _swap_screen(self, screen: tk.Widget):
        if self.screen is not None:
            try:
                self.screen.destroy()
            except tk.TclError:
                pass
        self.screen = screen
        screen.pack(fill="both", expand=True)

    def show_country_select(self):
        self.state = None
        self.title("Кабинет министров — симулятор государственного управления")
        self._swap_screen(CountrySelectScreen(self))

    def start_new_game(self, country_id: str):
        try:
            state = GameState(country_id)
        except Exception as exc:  # pragma: no cover - защита от неожиданностей
            messagebox.showerror("Ошибка", f"Не удалось начать партию: {exc}")
            return
        self.state = state
        self.save_game()
        self._open_game_screen()
        self.toast(f"{leader_intro(state.country)} Удачи, шеф!", "info")

    def continue_game(self):
        if not self.save_path.exists():
            self.toast("Сохранение не найдено.", "warning")
            return
        try:
            state = GameState.load(self.save_path)
        except GameError as exc:
            messagebox.showerror("Не удалось загрузить", str(exc))
            return
        self.state = state
        self._open_game_screen()
        self.toast("Партия загружена. Продолжаем!", "success")

    def _open_game_screen(self):
        from .game_ui import GameScreen  # локальный импорт, чтобы избежать циклической зависимости
        screen = GameScreen(self, self.state)
        self.title(f"Кабинет министров — {self.state.country['name']}")
        self._swap_screen(screen)

    def save_game(self):
        if self.state is None:
            return
        if self.state.game_over:
            return
        try:
            self.state.save(self.save_path)
        except OSError:
            self.toast("Не удалось сохранить игру: нет доступа к папке saves.", "error")

    def clear_save(self):
        try:
            self.save_path.unlink(missing_ok=True)
        except OSError:
            pass

    def load_from_menu(self):
        if not self.save_path.exists():
            self.toast("Сохранение не найдено.", "warning")
            return
        if not ask_confirm(self, "Загрузить сохранение?",
                           "Текущая партия будет заменена последним сохранением.",
                           yes="Загрузить", no="Отмена"):
            return
        try:
            state = GameState.load(self.save_path)
        except GameError as exc:
            messagebox.showerror("Не удалось загрузить", str(exc))
            return
        self.state = state
        self._open_game_screen()
        self.toast("Партия загружена.", "success")

    def show_rules(self):
        RulesDialog(self)

    # ------------------------------------------------------------------ уведомления
    def toast(self, message: str, kind: str = "info", duration: int = 4200):
        styles = {
            "info": (COLORS["accent"], COLORS["accent_text"]),
            "success": (COLORS["green"], "#062418"),
            "error": (COLORS["red"], "#2a0606"),
            "warning": (COLORS["orange"], "#2a1400"),
        }
        bg, fg = styles.get(kind, styles["info"])
        if self._toast_after is not None:
            try:
                self.after_cancel(self._toast_after)
            except (ValueError, tk.TclError):
                pass
            self._toast_after = None
        if self._toast_tween is not None:
            try:
                self._toast_tween.cancel()
            except Exception:
                pass
            self._toast_tween = None
        if self._toast_dying is not None:
            try:
                self._toast_dying.destroy()
            except tk.TclError:
                pass
            self._toast_dying = None
        if self._toast_label is not None:
            try:
                self._toast_label.destroy()
            except tk.TclError:
                pass
            self._toast_label = None
        start_bg = blend_hex(bg, COLORS["bg"], 0.55)
        start_fg = blend_hex(fg, COLORS["bg"], 0.35)
        lbl = tk.Label(self, text=message, bg=start_bg, fg=start_fg, font=("Segoe UI", 10, "bold"),
                       padx=18, pady=10, wraplength=min(760, self.winfo_width() - 120),
                       justify="center", relief="flat")
        lbl.place(relx=0.5, rely=1.06, anchor="s")
        lbl.lift()
        self._toast_label = lbl

        def frame(t: float, w=lbl, c_bg=start_bg, c_fg=start_fg, t_bg=bg, t_fg=fg):
            try:
                if not w.winfo_exists():
                    return
                w.place_configure(rely=1.06 + (0.975 - 1.06) * t)
                w.configure(bg=blend_hex(c_bg, t_bg, t), fg=blend_hex(c_fg, t_fg, t))
            except tk.TclError:
                pass

        self._toast_tween = replace_tween(self, "_toast_tween", self, 240, frame)
        self._toast_after = self.after(duration, self._hide_toast)

    def _hide_toast(self):
        self._toast_after = None
        lbl = self._toast_label
        self._toast_label = None
        if lbl is None:
            return
        if self._toast_tween is not None:
            try:
                self._toast_tween.cancel()
            except Exception:
                pass
            self._toast_tween = None
        try:
            cur_bg = lbl.cget("bg")
            cur_fg = lbl.cget("fg")
            info = lbl.place_info()
            rely0 = float(info.get("rely", 0.975))
        except (tk.TclError, ValueError):
            try:
                lbl.destroy()
            except tk.TclError:
                pass
            return
        self._toast_dying = lbl

        def frame(t: float, w=lbl, c_bg=cur_bg, c_fg=cur_fg, r0=rely0):
            try:
                if not w.winfo_exists():
                    return
                w.place_configure(rely=r0 + (1.06 - r0) * t)
                w.configure(bg=blend_hex(c_bg, COLORS["bg"], t),
                            fg=blend_hex(c_fg, COLORS["bg"], t))
            except tk.TclError:
                pass

        def done(w=lbl):
            try:
                w.destroy()
            except tk.TclError:
                pass
            if self._toast_dying is w:
                self._toast_dying = None

        self._toast_tween = replace_tween(self, "_toast_tween", self, 160, frame, on_done=done)

    def _on_close(self):
        self.destroy()


class CountrySelectScreen(tk.Frame):
    def __init__(self, app: App):
        super().__init__(app, bg=COLORS["bg"])
        self.app = app
        self.selected_id = "russia"
        self.save_info = peek_save(app.save_path)
        self._build()

    def _build(self):
        tk.Frame(self, bg=COLORS["accent"], height=3).pack(fill="x")
        outer = tk.Frame(self, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=30, pady=(20, 22))

        # Шапка
        header = tk.Frame(outer, bg=COLORS["bg"])
        header.pack(fill="x", pady=(0, 16))
        title_col = tk.Frame(header, bg=COLORS["bg"])
        title_col.pack(side="left")
        tk.Label(title_col, text="КАБИНЕТ МИНИСТРОВ", bg=COLORS["bg"], fg=COLORS["accent"],
                 font=("Georgia", 27, "bold")).pack(anchor="w")
        tk.Label(title_col, text="Симулятор государственного управления  ·  2025–2028",
                 bg=COLORS["bg"], fg=COLORS["muted"], font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))
        right = tk.Frame(header, bg=COLORS["bg"])
        right.pack(side="right", anchor="e")
        decrees_per_country = len(COMMON_DECREES) + len(next(iter(COUNTRY_DECREES.values())))
        tk.Label(right, text=f"{len(COUNTRIES)} стран  ·  48 месяцев  ·  "
                             f"{decrees_per_country} указов у страны  ·  "
                             f"карта мира и войны  ·  "
                             f"{len(DOCUMENT_TEMPLATES)} {ru_plural(len(DOCUMENT_TEMPLATES), 'сюжет', 'сюжета', 'сюжетов')}",
                 bg=COLORS["bg"], fg=COLORS["dim"], font=("Segoe UI", 9)).pack(side="right", padx=(0, 12))
        Btn(right, "Правила игры", self.app.show_rules, kind="secondary", size=9, padx=12, pady=6).pack(side="right")

        # Основная область
        main = tk.Frame(outer, bg=COLORS["bg"])
        main.pack(fill="both", expand=True)
        main.grid_columnconfigure(0, weight=6, uniform="main")
        main.grid_columnconfigure(1, weight=5, uniform="main")
        main.grid_rowconfigure(0, weight=1)

        self._build_list(main)
        self._build_dossier(main)

    def _build_list(self, parent):
        panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"],
                         highlightthickness=1)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        head = tk.Frame(panel, bg=COLORS["panel"])
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        tk.Label(head, text="ВЫБЕРИТЕ СТРАНУ", bg=COLORS["panel"], fg=COLORS["accent"],
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(head, text="нажмите, чтобы открыть досье", bg=COLORS["panel"], fg=COLORS["dim"],
                 font=("Segoe UI", 8)).pack(side="right")

        tree_wrap = tk.Frame(panel, bg=COLORS["panel"])
        tree_wrap.grid(row=1, column=0, sticky="nsew", padx=(12, 8))
        tree_wrap.grid_rowconfigure(0, weight=1)
        tree_wrap.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(tree_wrap, columns=("name", "gdp", "pop", "diff"), show="headings",
                                 style="Countries.Treeview", selectmode="browse", height=15)
        self.tree.heading("name", text="Страна", anchor="w")
        self.tree.heading("gdp", text="ВВП", anchor="e")
        self.tree.heading("pop", text="Население", anchor="e")
        self.tree.heading("diff", text="Сложность", anchor="center")
        self.tree.column("name", width=190, minwidth=130, anchor="w", stretch=True)
        self.tree.column("gdp", width=108, minwidth=85, anchor="e", stretch=False)
        self.tree.column("pop", width=92, minwidth=80, anchor="e", stretch=False)
        self.tree.column("diff", width=86, minwidth=74, anchor="center", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview,
                           style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns")
        for c in COUNTRIES:
            self.tree.insert("", "end", iid=c["id"], values=(
                c["name"], fmt_money(c["gdp"], digits=2 if c["gdp"] >= 1000 else 0),
                _pop_text(c["population"]), c["difficulty"]))
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", lambda _e: self._start_selected())
        self.tree.bind("<Return>", lambda _e: self._start_selected())

        footer = tk.Frame(panel, bg=COLORS["panel"])
        footer.grid(row=2, column=0, sticky="ew", padx=16, pady=(10, 14))
        if self.save_info:
            info = self.save_info
            # Строка о сохранении — отдельной строкой над кнопками, чтобы ничего не обрезалось
            # даже в минимальном размере окна.
            tk.Label(footer, text=f"Сохранение: {info['country_name']} · {info['month_label']}",
                     bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 8),
                     anchor="w").pack(fill="x", pady=(0, 5))
        row = tk.Frame(footer, bg=COLORS["panel"])
        row.pack(fill="x")
        self.start_btn = Btn(row, "Начать правление  →", self._start_selected, kind="primary",
                             size=12, bold=True, padx=20, pady=11)
        self.start_btn.pack(side="left")
        if self.save_info:
            self.continue_btn = Btn(row, "Продолжить партию", self.app.continue_game, kind="secondary",
                                    size=10, bold=True, padx=16, pady=11)
            self.continue_btn.pack(side="left", padx=(10, 0))
        else:
            tk.Label(row, text="Одно решение в месяц меняет судьбу страны.", bg=COLORS["panel"],
                     fg=COLORS["dim"], font=("Segoe UI", 9), anchor="e").pack(side="right")

        self.tree.selection_set(self.selected_id)
        self.tree.focus(self.selected_id)
        self.tree.see(self.selected_id)

    def _build_dossier(self, parent):
        panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"],
                         highlightthickness=1)
        panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.dossier = ScrollFrame(panel, bg=COLORS["panel"])
        self.dossier.pack(fill="both", expand=True)
        self._render_dossier(self.selected_id)

    def _on_tree_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        self.selected_id = sel[0]
        self._render_dossier(self.selected_id)

    def _start_selected(self):
        sel = self.tree.selection()
        country_id = sel[0] if sel else self.selected_id
        self.app.start_new_game(country_id)

    def _render_dossier(self, country_id: str):
        c = get_country(country_id)
        sf = self.dossier
        sf.clear()
        body = sf.inner

        # Шапка досье
        head = tk.Frame(body, bg=COLORS["panel"])
        head.pack(fill="x", padx=18, pady=(16, 0))
        badge = tk.Label(head, text=c["code"], bg=COLORS["accent"], fg=COLORS["accent_text"],
                         font=("Segoe UI", 13, "bold"), padx=10, pady=5)
        badge.pack(side="left", anchor="n")
        title_col = tk.Frame(head, bg=COLORS["panel"])
        title_col.pack(side="left", fill="x", expand=True, padx=(12, 0))
        name_lbl = tk.Label(title_col, text=c["name"], bg=COLORS["panel"], fg=COLORS["text"],
                            font=("Georgia", 21, "bold"), anchor="w", justify="left")
        name_lbl.pack(anchor="w", fill="x")
        autowrap(name_lbl, title_col, padding=0, min_wrap=150)
        diff_color = DIFFICULTY_COLORS.get(c["difficulty"], COLORS["accent"])
        meta = tk.Frame(title_col, bg=COLORS["panel"])
        meta.pack(anchor="w", pady=(3, 0))
        tk.Label(meta, text=c["leader_title"], bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(meta, text="  ·  сложность: ", bg=COLORS["panel"], fg=COLORS["dim"],
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(meta, text=c["difficulty"], bg=COLORS["panel"], fg=diff_color,
                 font=("Segoe UI", 9, "bold")).pack(side="left")

        desc = tk.Label(body, text=c["description"], bg=COLORS["panel"], fg=COLORS["text_soft"],
                        font=("Segoe UI", 10), justify="left", anchor="w")
        desc.pack(fill="x", padx=18, pady=(10, 4))
        autowrap(desc, body, padding=40, min_wrap=240)
        tags_lbl = tk.Label(body, text="  ·  ".join(c["tags"]), bg=COLORS["panel"], fg=COLORS["accent"],
                            font=("Segoe UI", 9, "bold"), justify="left", anchor="w")
        tags_lbl.pack(fill="x", padx=18, pady=(2, 10))
        autowrap(tags_lbl, body, padding=40, min_wrap=240)

        tk.Frame(body, bg=COLORS["border"], height=1).pack(fill="x", padx=18, pady=(0, 8))

        # Стартовые показатели
        tk.Label(body, text="СТАРТОВЫЕ ПОКАЗАТЕЛИ", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=18, pady=(0, 6))
        grid = tk.Frame(body, bg=COLORS["panel"])
        grid.pack(fill="x", padx=14)
        for i in range(2):
            grid.grid_columnconfigure(i, weight=1, uniform="stats")
        gdp_pc = c["gdp"] / c["population"] * 1000.0
        stats = [
            ("ВВП", fmt_money(c["gdp"]), COLORS["text"]),
            ("ВВП на душу", fmt_int(gdp_pc) + " $", COLORS["text"]),
            ("Население", _pop_text(c["population"]) + " чел.", COLORS["text"]),
            ("Потенциальный рост", ru_number(c["growth_base"], 1, True) + "%", COLORS["green"]),
            ("Инфляция", fmt_pct(c["inflation"], 1),
             COLORS["red"] if c["inflation"] > 10 else (COLORS["orange"] if c["inflation"] > 4.5 else COLORS["green"])),
            ("Безработица", fmt_pct(c["unemployment"], 1),
             COLORS["green"] if c["unemployment"] <= 5 else (COLORS["accent"] if c["unemployment"] <= 7.5 else COLORS["red"])),
            ("Госдолг", fmt_pct(c["debt"], 0) + " ВВП",
             COLORS["green"] if c["debt"] < 60 else (COLORS["accent"] if c["debt"] < 100 else COLORS["orange"])),
            ("Бюджет: налоги / расходы", f"{ru_number(c['tax_rate'], 0)}% / {ru_number(c['spending_rate'], 1)}% ВВП", COLORS["text_soft"]),
            ("Одобрение", fmt_pct(c["approval"], 0),
             COLORS["green"] if c["approval"] >= 55 else (COLORS["accent"] if c["approval"] >= 42 else COLORS["red"])),
            ("Стабильность", fmt_pct(c["stability"], 0),
             COLORS["green"] if c["stability"] >= 60 else (COLORS["accent"] if c["stability"] >= 48 else COLORS["red"])),
        ]
        for idx, (label, value, color) in enumerate(stats):
            r, col = divmod(idx, 2)
            box = tk.Frame(grid, bg=COLORS["panel2"], padx=11, pady=7,
                           highlightbackground=COLORS["border"], highlightthickness=1)
            box.grid(row=r, column=col, sticky="nsew", padx=4, pady=4)
            tk.Label(box, text=label, bg=COLORS["panel2"], fg=COLORS["muted"],
                     font=("Segoe UI", 8)).pack(anchor="w")
            tk.Label(box, text=value, bg=COLORS["panel2"], fg=color,
                     font=("Segoe UI", 11, "bold")).pack(anchor="w")

        # Индексы качества жизни
        tk.Label(body, text="КАЧЕСТВО ЖИЗНИ И ИНСТИТУТЫ", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=18, pady=(12, 6))
        idx_grid = tk.Frame(body, bg=COLORS["panel"])
        idx_grid.pack(fill="x", padx=14)
        for i in range(2):
            idx_grid.grid_columnconfigure(i, weight=1, uniform="idx")
        keys = list(INDEX_LABELS.keys())
        for pos, key in enumerate(keys):
            r, col = divmod(pos, 2)
            cell = tk.Frame(idx_grid, bg=COLORS["panel"], padx=4, pady=4)
            cell.grid(row=r, column=col, sticky="ew")
            top = tk.Frame(cell, bg=COLORS["panel"])
            top.pack(fill="x")
            tk.Label(top, text=INDEX_LABELS[key], bg=COLORS["panel"], fg=COLORS["text_soft"],
                     font=("Segoe UI", 8)).pack(side="left")
            val = c["indices"][key]
            tk.Label(top, text=ru_number(val, 0), bg=COLORS["panel"], fg=COLORS["text"],
                     font=("Segoe UI", 8, "bold")).pack(side="right")
            bar = Bar(cell, width=170, height=5, value=val, bg=COLORS["panel"],
                      color=COLORS["green"] if val >= 65 else (COLORS["accent"] if val >= 50 else COLORS["orange"]))
            bar.pack(fill="x", pady=(3, 0))

        # Совет Марты
        adv = tk.Frame(body, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        adv.pack(fill="x", padx=18, pady=(12, 14))
        av = tk.Canvas(adv, width=46, height=46, bg=COLORS["card"], highlightthickness=0, bd=0)
        av.pack(side="left", padx=(10, 6), pady=9)
        draw_avatar(av, 46)
        av.configure(bg=COLORS["card"])
        colf = tk.Frame(adv, bg=COLORS["card"])
        colf.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=8)
        tk.Label(colf, text="Марта о стране", bg=COLORS["card"], fg=COLORS["accent"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tip = tk.Label(colf, text=_country_tip(c), bg=COLORS["card"], fg=COLORS["text"],
                       font=("Segoe UI", 9), justify="left", anchor="w")
        tip.pack(anchor="w", fill="x", pady=(2, 0))
        autowrap(tip, adv, padding=82, min_wrap=200)

        sf.scroll_to_top()
        sf.refresh()
