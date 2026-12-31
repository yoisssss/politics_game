"""Модальные окна: итоги месяца, финал партии, правила, подтверждения."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .anim import fade_window_in
from .theme import COLORS, f, change_color
from .utils import (
    fmt_money, fmt_pct, fmt_pp, ru_number,
)
from .warfare import (
    PEACE_PC, WAR_DECLARE_PC, WAR_DEFEAT_CONTROL, WAR_GROWTH_DRAG,
    WAR_SPEND_PCT, WAR_VICTORY_CONTROL,
)
from .widgets import Bar, Btn, ScrollFrame, autowrap, draw_avatar


def center_window(win: tk.Toplevel, parent: tk.Misc, width: int, height: int) -> None:
    win.update_idletasks()
    root = parent.winfo_toplevel()
    rx, ry = root.winfo_rootx(), root.winfo_rooty()
    rw, rh = root.winfo_width(), root.winfo_height()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    x = rx + (rw - width) // 2
    y = ry + (rh - height) // 2
    x = max(10, min(x, sw - width - 10))
    y = max(10, min(y, sh - height - 50))
    win.geometry(f"{width}x{height}+{x}+{y}")


def _make_modal(parent: tk.Misc, title: str, width: int, height: int, resizable=(False, False)) -> tk.Toplevel:
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=COLORS["bg"])
    win.resizable(*resizable)
    win.transient(parent.winfo_toplevel())
    center_window(win, parent, width, height)
    win.grab_set()
    fade_window_in(win)
    return win


def wrapped_line_count(text: str, font_spec, width_px: int) -> int:
    """Сколько строк займёт текст при переносе по словам в заданной ширине."""
    font = tkfont.Font(font=font_spec)
    total = 0
    for para in text.split("\n"):
        words = para.split(" ")
        lines = 1
        cur = ""
        for word in words:
            trial = word if not cur else cur + " " + word
            if font.measure(trial) <= width_px:
                cur = trial
            else:
                lines += 1
                cur = word
        total += lines
    return max(1, total)


class MonthReportDialog(tk.Toplevel):
    """Окно с итогами завершённого месяца."""

    def __init__(self, parent: tk.Misc, report: dict, state):
        super().__init__(parent)
        self.report = report
        self.state = state
        self.title("Итоги месяца")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self._parent = parent
        self._dialog_height = 670
        self._build()
        center_window(self, parent, 650, self._dialog_height)
        self.grab_set()
        self.bind("<Return>", lambda _e: self._close())
        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        fade_window_in(self)

    def _close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def _build(self):
        d = self.report["deltas"]
        wrap = tk.Frame(self, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=22, pady=18)

        # Заголовок
        head = tk.Frame(wrap, bg=COLORS["bg"])
        head.pack(fill="x")
        tk.Label(head, text="ИТОГИ МЕСЯЦА", bg=COLORS["bg"], fg=COLORS["accent"],
                 font=f(9, "bold")).pack(anchor="w")
        tk.Label(head, text=self.report["month_label"], bg=COLORS["bg"], fg=COLORS["text"],
                 font=f(23, "bold", "Georgia")).pack(anchor="w", pady=(1, 0))

        # Плитки показателей
        tiles = tk.Frame(wrap, bg=COLORS["bg"])
        tiles.pack(fill="x", pady=(12, 10))
        for i in range(4):
            tiles.grid_columnconfigure(i, weight=1, uniform="tiles")

        balance = self.state.last_balance
        bal_color = COLORS["green"] if balance >= 0 else COLORS["red"]
        text = COLORS["text"]
        items = [
            ("Одобрение", fmt_pct(self.state.approval, 1), text, fmt_pp(d["approval"]),
             change_color(d["approval"])),
            ("Стабильность", fmt_pct(self.state.stability, 1), text, fmt_pp(d["stability"]),
             change_color(d["stability"])),
            ("Инфляция", fmt_pct(self.state.inflation, 1), text, fmt_pp(d["inflation"]),
             change_color(d["inflation"], invert=True)),
            ("Безработица", fmt_pct(self.state.unemployment, 1), text, fmt_pp(d["unemployment"]),
             change_color(d["unemployment"], invert=True)),
            ("Госдолг", fmt_pct(self.state.debt_ratio, 1) + " ВВП", text, fmt_pp(d["debt"]),
             change_color(d["debt"], invert=True)),
            ("Баланс бюджета", fmt_money(balance, signed=True), bal_color, "за месяц", COLORS["muted"]),
            ("Полит. капитал", f"{int(round(self.state.pc))}", text, ru_number(d["pc"], 1, signed=True) + " ПК",
             change_color(d["pc"])),
            ("Казна", fmt_money(self.state.treasury, digits=1), text, fmt_money(d["treasury"], signed=True),
             change_color(d["treasury"])),
        ]
        for idx, (label, value, vcolor, delta, color) in enumerate(items):
            r, c = divmod(idx, 4)
            card = tk.Frame(tiles, bg=COLORS["panel"], padx=10, pady=8,
                            highlightbackground=COLORS["border"], highlightthickness=1)
            card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            tk.Label(card, text=label, bg=COLORS["panel"], fg=COLORS["muted"], font=f(8)).pack(anchor="w")
            tk.Label(card, text=value, bg=COLORS["panel"], fg=vcolor, font=f(14, "bold")).pack(anchor="w")
            tk.Label(card, text=delta, bg=COLORS["panel"], fg=color, font=f(8, "bold")).pack(anchor="w")

        # Что произошло. Высота окна подстраивается под длину списка,
        # чтобы короткий отчёт не утопал в пустом поле, а длинный не обрезался.
        tk.Label(wrap, text="ЧТО ПРОИЗОШЛО", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w", pady=(4, 4))
        lines = ["•  " + h for h in self.report["highlights"]]
        full_text = "\n".join(lines)
        body_font = f(9)
        body_metrics = tkfont.Font(font=body_font)
        line_h = body_metrics.metrics("linespace") + 5  # межстрочный интервал Text
        n_text_lines = wrapped_line_count(full_text, body_font, 650 - 44 - 24 - 14)
        text_height = max(3, n_text_lines + 1)
        n_adv_lines = wrapped_line_count(self.report["advisor"], body_font, 650 - 44 - 2 - 54 - 22 - 24)
        text_px = text_height * line_h + 22
        adv_px = 36 + n_adv_lines * (body_metrics.metrics("linespace") + 2) + 16
        needed = 386 + text_px + adv_px
        max_h = max(560, self.winfo_screenheight() - 90)
        dialog_h = max(600, min(needed, max_h))

        box_wrap = tk.Frame(wrap, bg=COLORS["panel"])
        box_wrap.pack(fill="x")
        text_box = tk.Text(box_wrap, height=text_height, bg=COLORS["panel"], fg=COLORS["text_soft"], bd=0,
                           highlightthickness=0, wrap="word", font=body_font, padx=12, pady=9,
                           spacing1=1, spacing3=5, cursor="arrow", relief="flat")
        text_box.insert("1.0", full_text)
        text_box.configure(state="disabled")
        if needed > max_h:
            # На очень низком экране список не помещается целиком — добавляем прокрутку.
            sb = ttk.Scrollbar(box_wrap, orient="vertical", command=text_box.yview,
                               style="Dark.Vertical.TScrollbar")
            text_box.configure(height=max(3, (max_h - 386 - adv_px - 22) // line_h - 1),
                               yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            text_box.pack(side="left", fill="both", expand=True)
        else:
            text_box.pack(fill="x")

        # Комментарий Марты
        adv = tk.Frame(wrap, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        adv.pack(fill="x", pady=(12, 10))
        av_canvas = tk.Canvas(adv, width=54, height=54, bg=COLORS["card"], highlightthickness=0, bd=0)
        av_canvas.pack(side="left", padx=(12, 8), pady=10)
        draw_avatar(av_canvas, 54)
        av_canvas.configure(bg=COLORS["card"])
        text_col = tk.Frame(adv, bg=COLORS["card"])
        text_col.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=8)
        tk.Label(text_col, text="Марта, личная помощница", bg=COLORS["card"], fg=COLORS["accent"],
                 font=f(8, "bold")).pack(anchor="w")
        lbl = tk.Label(text_col, text=self.report["advisor"], bg=COLORS["card"], fg=COLORS["text"],
                       font=body_font, justify="left", anchor="w")
        lbl.pack(anchor="w", fill="x", pady=(2, 0))
        autowrap(lbl, adv, padding=100, min_wrap=260)

        if self.report.get("game_over"):
            caption = "Подвести итоги правления  →"
        else:
            caption = "К следующему месяцу  →"
        Btn(wrap, caption, self._close, kind="primary", size=11, bold=True, pady=10).pack(fill="x")
        self._dialog_height = int(dialog_h)


class FinalDialog(tk.Toplevel):
    """Экран итогов всей партии."""

    def __init__(self, parent: tk.Misc, state):
        super().__init__(parent)
        self.state = state
        self.outcome = state.outcome or {}
        self.action = "menu"
        self.title("Итоги правления")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        center_window(self, parent, 690, 700)
        self.grab_set()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._menu)
        self.bind("<Escape>", lambda _e: self._menu())
        fade_window_in(self)

    def _finish(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def _menu(self):
        self.action = "menu"
        self._finish()

    def _new_game(self):
        self.action = "new"
        self._finish()

    def _exit(self):
        self.action = "exit"
        self._finish()

    def _build(self):
        o = self.outcome
        m = o.get("metrics", {})
        wrap = tk.Frame(self, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=26, pady=20)

        tk.Label(wrap, text=f"ИТОГИ ПРАВЛЕНИЯ  •  {self.state.country['name'].upper()}",
                 bg=COLORS["bg"], fg=COLORS["accent"], font=f(9, "bold")).pack(anchor="w")
        title_color = COLORS["red"] if o.get("reason") != "term_completed" else COLORS["text"]
        title_lbl = tk.Label(wrap, text=o.get("title", ""), bg=COLORS["bg"], fg=title_color,
                             font=f(24, "bold", "Georgia"), justify="left", anchor="w")
        title_lbl.pack(anchor="w", pady=(3, 0), fill="x")
        autowrap(title_lbl, wrap, padding=10, min_wrap=400)
        reason_lbl = tk.Label(wrap, text=o.get("reason_text", ""), bg=COLORS["bg"], fg=COLORS["muted"],
                              font=f(10), justify="left", anchor="w")
        reason_lbl.pack(anchor="w", fill="x", pady=(4, 0))
        autowrap(reason_lbl, wrap, padding=10, min_wrap=400)

        # Оценка
        score_row = tk.Frame(wrap, bg=COLORS["panel"], padx=16, pady=10,
                             highlightbackground=COLORS["border"], highlightthickness=1)
        score_row.pack(fill="x", pady=(12, 8))
        tk.Label(score_row, text=ru_number(o.get("score", 0), 1), bg=COLORS["panel"],
                 fg=COLORS["accent"], font=f(30, "bold", "Georgia")).pack(side="left")
        tk.Label(score_row, text="/ 100", bg=COLORS["panel"], fg=COLORS["dim"],
                 font=f(12, "bold")).pack(side="left", anchor="s", pady=(0, 13), padx=(4, 18))
        bar_col = tk.Frame(score_row, bg=COLORS["panel"])
        bar_col.pack(side="left", fill="both", expand=True)
        tk.Label(bar_col, text="Оценка правления", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=f(8, "bold")).pack(anchor="w")
        score_bar = Bar(bar_col, width=420, height=12, value=float(o.get("score", 0)),
                        color=COLORS["green"] if o.get("score", 0) >= 64 else COLORS["accent"], bg=COLORS["panel"],
                        animate_in=True)
        score_bar.pack(fill="x", pady=(6, 0))

        # Показатели
        tiles = tk.Frame(wrap, bg=COLORS["bg"])
        tiles.pack(fill="x", pady=(4, 8))
        for i in range(4):
            tiles.grid_columnconfigure(i, weight=1, uniform="final_tiles")
        eps = " п.п."
        items = [
            ("Реальный ВВП / чел.", ru_number(m.get("real_gdp_pc_growth", 0), 1, True) + "%", "за каденцию",
             change_color(m.get("real_gdp_pc_growth", 0))),
            ("Одобрение", fmt_pct(m.get("approval", 0), 0),
             ru_number(m.get("approval_delta", 0), 0, True) + eps, change_color(m.get("approval_delta", 0))),
            ("Стабильность", fmt_pct(m.get("stability", 0), 0),
             ru_number(m.get("stability_delta", 0), 0, True) + eps, change_color(m.get("stability_delta", 0))),
            ("Инфляция", fmt_pct(m.get("inflation", 0), 1), f"старт: {fmt_pct(self.state.country['inflation'], 1)}",
             COLORS["muted"]),
            ("Безработица", fmt_pct(m.get("unemployment", 0), 1), f"старт: {fmt_pct(self.state.country['unemployment'], 1)}",
             COLORS["muted"]),
            ("Госдолг", fmt_pct(m.get("debt", 0), 0) + " ВВП", f"старт: {fmt_pct(self.state.country['debt'], 0)} ВВП",
             COLORS["muted"]),
            ("Качество жизни", f"{ru_number(m.get('quality', 0), 1)} / 100", "среднее по индексам", COLORS["muted"]),
            ("Указов издано", str(m.get("decrees", 0)), f"месяцев у власти: {m.get('months_played', 0)}", COLORS["muted"]),
        ]
        for idx, (label, value, sub, color) in enumerate(items):
            r, c = divmod(idx, 4)
            card = tk.Frame(tiles, bg=COLORS["panel"], padx=10, pady=7,
                            highlightbackground=COLORS["border"], highlightthickness=1)
            card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            tk.Label(card, text=label, bg=COLORS["panel"], fg=COLORS["muted"], font=f(8)).pack(anchor="w")
            tk.Label(card, text=value, bg=COLORS["panel"], fg=COLORS["text"], font=f(13, "bold")).pack(anchor="w")
            tk.Label(card, text=sub, bg=COLORS["panel"], fg=color, font=f(8)).pack(anchor="w")

        summary = tk.Label(wrap, text=o.get("summary", ""), bg=COLORS["bg"], fg=COLORS["text_soft"],
                           font=f(9), justify="left", anchor="w")
        summary.pack(fill="x", pady=(2, 8))
        autowrap(summary, wrap, padding=10, min_wrap=400)

        # Прощальные слова Марты
        adv = tk.Frame(wrap, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        adv.pack(fill="x", pady=(0, 12))
        av = tk.Canvas(adv, width=62, height=62, bg=COLORS["card"], highlightthickness=0, bd=0)
        av.pack(side="left", padx=(12, 10), pady=10)
        draw_avatar(av, 62)
        av.configure(bg=COLORS["card"])
        col = tk.Frame(adv, bg=COLORS["card"])
        col.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=8)
        tk.Label(col, text="Марта, личная помощница", bg=COLORS["card"], fg=COLORS["accent"],
                 font=f(8, "bold")).pack(anchor="w")
        adv_lbl = tk.Label(col, text=o.get("advisor", ""), bg=COLORS["card"], fg=COLORS["text"],
                           font=f(9), justify="left", anchor="w")
        adv_lbl.pack(anchor="w", fill="x", pady=(2, 0))
        autowrap(adv_lbl, adv, padding=106, min_wrap=260)

        btns = tk.Frame(wrap, bg=COLORS["bg"])
        btns.pack(fill="x", side="bottom")
        Btn(btns, "В главное меню", self._menu, kind="secondary", size=10, pady=10).pack(side="left")
        Btn(btns, "Выйти из игры", self._exit, kind="ghost", size=10, pady=10).pack(side="left", padx=(8, 0))
        Btn(btns, "Новая партия  →", self._new_game, kind="primary", size=11, bold=True, pady=10).pack(side="right")


class RulesDialog(tk.Toplevel):
    """Окно с правилами игры."""

    def __init__(self, parent: tk.Misc):
        super().__init__(parent)
        self.title("Правила игры")
        self.configure(bg=COLORS["bg"])
        self.resizable(True, True)
        self.transient(parent.winfo_toplevel())
        center_window(self, parent, 780, 720)
        self.minsize(620, 520)
        self.grab_set()
        self._build()
        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        fade_window_in(self)

    def _close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def _build(self):
        head = tk.Frame(self, bg=COLORS["bg"])
        head.pack(fill="x", padx=24, pady=(18, 8))
        tk.Label(head, text="ПРАВИЛА ИГРЫ", bg=COLORS["bg"], fg=COLORS["accent"],
                 font=f(9, "bold")).pack(anchor="w")
        tk.Label(head, text="Как управлять страной", bg=COLORS["bg"], fg=COLORS["text"],
                 font=f(22, "bold", "Georgia")).pack(anchor="w")

        sf = ScrollFrame(self, bg=COLORS["bg"])
        sf.pack(fill="both", expand=True, padx=24, pady=(4, 10))
        body = sf.inner

        sections = [
            ("Цель",
             "Вы — глава государства или правительства одной из 16 реальных стран. В вашем распоряжении 48 месяцев "
             "(январь 2025 — декабрь 2028). Ваша задача — продержаться весь срок и оставить страну в лучшем состоянии, "
             "чем она была. В конце партии вы получите оценку от 0 до 100 и один из политических титулов."),
            ("Каждый месяц",
             "Месяц состоит из трёх шагов. Сначала вы изучаете поступившие документы и принимаете решения. Затем при "
             "желании издаёте указы за политический капитал (ПК) и при необходимости меняете бюджетную политику. "
             "Наконец нажимаете «Завершить месяц»: экономика пересчитывается, а Марта показывает отчёт. "
             "Неразобранные документы сгорают вместе с концом месяца."),
            ("Документы",
             "Каждый месяц на стол ложится три документа: законопроекты, бюджетные запросы, международные соглашения, "
             "кадровые решения и срочные ситуации. У каждого документа 2–3 варианта решения. Эффекты видны сразу под "
             "кнопками, а Марта подсказывает, какой вариант считает лучшим, и объясняет почему. У некоторых решений "
             "есть долгосрочные последствия — они действуют несколько месяцев."),
            ("Указы и политический капитал",
             "Указы — ваши собственные реформы: от дерегулирования и налоговых каникул до судебной реформы и зелёного "
             "перехода. У каждой страны свой каталог из 40 указов: 36 общих плюс 4 национальных, доступных только ей "
             "(например, Северный морской путь у России или спасение NHS у Британии). Каждый указ стоит ПК и "
             "срабатывает сразу. ПК начисляется каждый месяц: база — 8 ПК, плюс бонус за высокие одобрение и "
             "стабильность. Лимита у ПК нет — он копится без ограничений. Часть указов требует выполнения условий, "
             "например высокого делового климата или стабильности. Один указ можно издать только один раз за партию."),
            ("Карта мира и войны",
             "На вкладке «Карта мира» можно кликнуть по любой из 16 стран, изучить её досье и объявить войну "
             f"({WAR_DECLARE_PC} ПК). Война идёт сразу на трёх секторах фронта — левом фланге, центре и правом фланге. "
             "На каждом секторе есть шкала контроля (0–100%, старт — 50%) и приказ: «Оборона» снижает потери, "
             "«Наступление» двигает фронт к столице противника при перевесе в силах. Дивизии из резерва перебрасываются "
             "на секторы и между ними кнопками «+», «−», «◀», «▶». Победа — при среднем контроле "
             f"{ru_number(WAR_VICTORY_CONTROL, 0)}% и выше, поражение — при {ru_number(WAR_DEFEAT_CONTROL, 0)}% и ниже "
             "или если фронт остался без дивизий. В любой момент можно предложить мир "
             f"({PEACE_PC} ПК): условия зависят от текущего контроля фронта. Боеготовность армии растёт вместе с "
             "индексом безопасности. Новая дивизия стоит ПК и денег и приходит в резерв в конце месяца. "
             f"Каждая активная война добавляет {ru_number(WAR_SPEND_PCT, 1)}% ВВП расходов в год, отнимает "
             f"{ru_number(WAR_GROWTH_DRAG, 2)} п.п. потенциального роста и постепенно бьёт по одобрению и стабильности."),
            ("Экономика",
             "В разделе «Экономика» можно менять налоговую ставку и уровень первичных расходов (без обслуживания долга). "
             "Бюджетный манёвр стоит 3 ПК и доступен не чаще, чем раз в два месяца. Повышение налогов и сокращение "
             "расходов бьют по одобрению, снижение налогов — по доходам. Дефицит финансируется за счёт казны, а когда "
             "она пустеет — за счёт новых госзаймов. Если долг превысит 250% ВВП, случится дефолт."),
            ("Ключевые показатели",
             "Одобрение и стабильность — политическая опора власти. Если стабильность упадёт до нуля, правительство "
             "падает; если одобрение три месяца подряд будет ниже 8%, вас отправят в отставку. Инфляция выше 5% "
             "подтачивает рейтинг, безработица выше 8% — тоже. Потенциальный рост ВВП зависит от делового климата, "
             "инфраструктуры, образования и стабильности. Индексы качества жизни (здравоохранение, образование, "
             "инфраструктура, экология, безопасность, деловой климат) влияют на итоговую оценку."),
            ("Марта",
             "Марта — ваша личная помощница. Она всегда на связи в правой панели: подсказывает решения по документам, "
             "предлагает указы, разбирает экономику и настроения в обществе. Её советы основаны на текущей ситуации "
             "в стране, но окончательное решение всегда за вами. Иногда она говорит «спорно» — значит, варианты "
             "близки по полезности."),
            ("Сохранение",
             "Игра автоматически сохраняется после каждого действия в файл saves/savegame.json. Продолжить партию "
             "можно с титульного экрана. После завершения партии сохранение очищается."),
            ("Важное примечание",
             "Стартовые макроэкономические показатели — приближённые данные 2024–2025 годов, адаптированные для "
             "интереса и баланса. Это художественная модель, а не экономический прогноз и не официальная статистика. "
             "Все персонажи, документы и события вымышлены."),
        ]
        for idx, (title, text) in enumerate(sections):
            block = tk.Frame(body, bg=COLORS["panel"], padx=16, pady=12,
                             highlightbackground=COLORS["border"], highlightthickness=1)
            block.pack(fill="x", padx=(0, 8), pady=5)
            tk.Label(block, text=title, bg=COLORS["panel"], fg=COLORS["accent"],
                     font=f(11, "bold")).pack(anchor="w")
            lbl = tk.Label(block, text=text, bg=COLORS["panel"], fg=COLORS["text_soft"], font=f(10),
                           justify="left", anchor="w")
            lbl.pack(anchor="w", fill="x", pady=(4, 0))
            autowrap(lbl, block, padding=34, min_wrap=300)

        footer = tk.Frame(self, bg=COLORS["bg"])
        footer.pack(fill="x", padx=24, pady=(0, 16))
        Btn(footer, "Понятно, за работу", self._close, kind="primary", size=10, bold=True, pady=9).pack(side="right")


def ask_confirm(parent: tk.Misc, title: str, message: str, yes: str = "Подтвердить",
                no: str = "Отмена", danger: bool = False) -> bool:
    """Тёмное модальное окно подтверждения. Возвращает True при согласии."""
    win = _make_modal(parent, title, 470, 250)
    result = {"ok": False}

    def close(ok: bool):
        result["ok"] = ok
        try:
            win.grab_release()
        except tk.TclError:
            pass
        win.destroy()

    body = tk.Frame(win, bg=COLORS["bg"])
    body.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(body, text=title, bg=COLORS["bg"], fg=COLORS["text"], font=f(15, "bold", "Georgia"),
             anchor="w", justify="left").pack(fill="x")
    msg = tk.Label(body, text=message, bg=COLORS["bg"], fg=COLORS["text_soft"], font=f(10),
                   justify="left", anchor="w")
    msg.pack(fill="x", pady=(10, 14))
    autowrap(msg, body, padding=10, min_wrap=260)
    btns = tk.Frame(body, bg=COLORS["bg"])
    btns.pack(side="bottom", fill="x")
    Btn(btns, no, lambda: close(False), kind="secondary", size=10, pady=8).pack(side="right")
    Btn(btns, yes, lambda: close(True), kind=("danger" if danger else "primary"), size=10, bold=True,
        pady=8).pack(side="right", padx=(0, 8))
    win.bind("<Escape>", lambda _e: close(False))
    win.bind("<Return>", lambda _e: close(True))
    win.protocol("WM_DELETE_WINDOW", lambda: close(False))
    parent.wait_window(win)
    return result["ok"]
