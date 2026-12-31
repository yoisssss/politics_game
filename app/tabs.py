"""Содержимое трёх вкладок игрового экрана: документы, указы, экономика."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .countries import FISCAL_COOLDOWN, FISCAL_PC_COST
from .decrees import DECREE_CATEGORIES
from .documents import DOC_TYPES
from .engine import MAX_SPEND, MAX_TAX, MIN_SPEND, MIN_TAX
from .theme import COLORS, change_color, f
from .utils import (
    INDEX_KEYS, INDEX_LABELS, describe_modifier, effect_amount_text,
    fmt_int, fmt_money, fmt_pct, ru_number, short_month_label,
)
from .widgets import Bar, Btn, autowrap, chip

# Порядок эффектов в карточках: сначала то, что важнее для игрока.
EFFECT_ORDER = (
    "approval", "stability", "growth_base", "inflation", "unemployment",
    "treasury_pct", "debt_pp", "pc", "tax_rate", "spending_rate",
    "healthcare", "education", "infrastructure", "ecology", "security", "business",
)

NEGATIVE_GOOD = {"inflation", "unemployment", "debt_pp"}
NEUTRAL = {"tax_rate", "spending_rate"}

CATEGORY_COLORS = {
    "Экономика": "#5cb8ff",
    "Социальная сфера": "#ff8fb3",
    "Инфраструктура": "#34d6c2",
    "Безопасность": "#b99cff",
    "Экология": "#3ddc97",
    "Институты": "#f5b642",
}

CHART_METRICS = (
    ("gdp", "ВВП"),
    ("approval", "Одобрение"),
    ("stability", "Стабильность"),
    ("debt", "Долг"),
    ("inflation", "Инфляция"),
)

CHART_INFO = {
    "gdp": ("ВВП", "млрд $", "#5cb8ff", 1),
    "approval": ("Одобрение", "%", "#3ddc97", 0),
    "stability": ("Стабильность", "%", "#f5b642", 0),
    "debt": ("Госдолг", "% ВВП", "#ffa24a", 0),
    "inflation": ("Инфляция", "%", "#ff6f6f", 1),
}


# ====================================================================== общие утилиты
def _blend(color_a: str, color_b: str, t: float) -> str:
    """Смешивает два hex-цвета: t=0 — color_a, t=1 — color_b."""
    a = tuple(int(color_a[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(color_b[i:i + 2], 16) for i in (1, 3, 5))
    mixed = tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
    return "#{:02x}{:02x}{:02x}".format(*mixed)


def _effect_quality(key: str, value: float) -> int:
    """1 — хорошо, -1 — плохо, 0 — нейтрально."""
    if key in NEUTRAL or abs(value) < 1e-9:
        return 0
    good = value < 0 if key in NEGATIVE_GOOD else value > 0
    return 1 if good else -1


def _effect_color(key: str, value: float) -> str:
    q = _effect_quality(key, value)
    if q > 0:
        return COLORS["green"]
    if q < 0:
        return COLORS["red"]
    return COLORS["text_soft"]


def _effect_positions(parent: tk.Frame, effects: dict, gdp: float, bg: str,
                      modifier: dict | None = None, columns: int = 2) -> None:
    """Рисует сетку эффектов и, при наличии, строку долгосрочной программы."""
    keys = [k for k in EFFECT_ORDER if k in effects]
    keys += [k for k in effects if k not in EFFECT_ORDER]
    shown = [k for k in keys if abs(float(effects[k])) >= 1e-9]
    for col in range(columns):
        parent.grid_columnconfigure(col, weight=1, uniform="fx")
    row = 0
    for idx, key in enumerate(shown):
        value = float(effects[key])
        text = effect_amount_text(key, value, gdp)
        q = _effect_quality(key, value)
        mark = "▲" if q > 0 else ("▼" if q < 0 else "•")
        lbl = tk.Label(parent, text=f"{mark}  {text}", bg=bg, fg=_effect_color(key, value),
                       font=f(8, "bold" if q != 0 else "normal"), anchor="w", justify="left")
        r, c = divmod(idx, columns)
        lbl.grid(row=r, column=c, sticky="w", padx=(0, 8), pady=1)
        autowrap(lbl, parent, padding=8, min_wrap=120)
        row = max(row, r + 1)
    if modifier:
        mod_lbl = tk.Label(parent, text=describe_modifier(modifier, gdp), bg=bg, fg=COLORS["blue"],
                           font=f(8, "bold"), anchor="w", justify="left")
        mod_lbl.grid(row=row, column=0, columnspan=columns, sticky="ew", pady=(4, 0))
        autowrap(mod_lbl, parent, padding=4, min_wrap=180)
    if not shown and not modifier:
        tk.Label(parent, text="Без немедленных эффектов", bg=bg, fg=COLORS["dim"],
                 font=f(8)).grid(row=0, column=0, sticky="w")


def _section_title(parent: tk.Frame, title: str, subtitle: str = "", bg: str = COLORS["bg"]) -> tk.Frame:
    row = tk.Frame(parent, bg=bg)
    row.pack(fill="x", pady=(2, 8))
    tk.Label(row, text=title, bg=bg, fg=COLORS["text"], font=f(16, "bold", "Georgia"),
             anchor="w").pack(side="left")
    if subtitle:
        sub = tk.Label(row, text=subtitle, bg=bg, fg=COLORS["muted"], font=f(8), anchor="w",
                       justify="left")
        sub.pack(side="left", padx=(10, 0), pady=(6, 0))
        autowrap(sub, row, padding=170, min_wrap=130)
    return row


# ====================================================================== ДОКУМЕНТЫ
def render_documents(screen) -> None:
    st = screen.state
    sf = screen.docs_scroll
    sf.clear()
    body = sf.inner
    content = tk.Frame(body, bg=COLORS["bg"])
    content.pack(fill="x", padx=(0, 10), pady=(0, 18))

    if not st.inbox:
        _render_docs_empty(screen, content)
        sf.refresh()
        return

    # Небольшая шапка-сводка над карточками.
    head = tk.Frame(content, bg=COLORS["bg"])
    head.pack(fill="x", pady=(0, 8))
    n = len(st.inbox)
    tk.Label(head, text="Повестка дня", bg=COLORS["bg"], fg=COLORS["text"],
             font=f(16, "bold", "Georgia")).pack(side="left")
    tk.Label(head, text=f"{n} {_docs_word(n)} на подпись  ·  решения вступают в силу сразу",
             bg=COLORS["bg"], fg=COLORS["muted"], font=f(8)).pack(side="left", padx=(10, 0), pady=(6, 0))

    for idx, doc in enumerate(st.inbox):
        _doc_card(screen, content, doc, idx + 1)

    note = tk.Label(content, text="Нерешённые документы сгорают в конце месяца. Марта помечает вариант, "
                                  "который считает лучшим, — но окончательный выбор за вами.",
                    bg=COLORS["bg"], fg=COLORS["dim"], font=f(8), justify="left", anchor="w")
    note.pack(fill="x", pady=(8, 0), padx=2)
    autowrap(note, content, padding=4, min_wrap=260)
    sf.refresh()


def _docs_word(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "документ"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "документа"
    return "документов"


def _doc_card(screen, parent: tk.Frame, doc: dict, number: int) -> None:
    st = screen.state
    gdp = st.gdp
    type_color = DOC_TYPES.get(doc["type"], COLORS["accent"])
    adv = st.doc_advice(doc)

    card = tk.Frame(parent, bg=COLORS["card"], highlightbackground=COLORS["border_light"],
                    highlightthickness=1)
    card.pack(fill="x", pady=(0, 12))

    # Цветная полоса типа документа сверху.
    tk.Frame(card, bg=type_color, height=3).pack(fill="x")

    inner = tk.Frame(card, bg=COLORS["card"])
    inner.pack(fill="x", padx=16, pady=(12, 14))

    top = tk.Frame(inner, bg=COLORS["card"])
    top.pack(fill="x")
    chip(top, doc["type"].upper(), fg=type_color, bg=COLORS["card2"], size=8, padx=9, pady=3).pack(side="left")
    tk.Label(top, text=f"Документ {number} из {len(st.inbox)}", bg=COLORS["card"], fg=COLORS["dim"],
             font=f(8)).pack(side="right")

    title = tk.Label(inner, text=doc["title"], bg=COLORS["card"], fg=COLORS["text"],
                     font=f(14, "bold"), anchor="w", justify="left")
    title.pack(fill="x", pady=(8, 4))
    autowrap(title, inner, padding=4, min_wrap=240)

    text = tk.Label(inner, text=doc["text"], bg=COLORS["card"], fg=COLORS["text_soft"],
                    font=f(9), anchor="w", justify="left")
    text.pack(fill="x", pady=(0, 10))
    autowrap(text, inner, padding=4, min_wrap=260)

    tk.Frame(inner, bg=COLORS["border"], height=1).pack(fill="x", pady=(0, 10))

    tk.Label(inner, text="ВАШЕ РЕШЕНИЕ", bg=COLORS["card"], fg=COLORS["muted"],
             font=f(8, "bold")).pack(anchor="w", pady=(0, 6))

    for opt_idx, opt in enumerate(doc["options"]):
        recommended = opt_idx == adv["index"]
        uncertain = bool(adv.get("uncertain")) and recommended
        opt_bg = COLORS["card2"] if recommended else COLORS["panel2"]
        opt_border = COLORS["accent"] if recommended and not uncertain else (
            COLORS["border_light"] if recommended else COLORS["border"])
        box = tk.Frame(inner, bg=opt_bg, highlightbackground=opt_border, highlightthickness=1)
        box.pack(fill="x", pady=(0, 7))

        row = tk.Frame(box, bg=opt_bg)
        row.pack(fill="x", padx=10, pady=(9, 4))
        btn = Btn(row, opt["label"],
                  lambda u=doc["uid"], i=opt_idx: screen.on_choose_document(u, i),
                  kind=("primary" if recommended else "secondary"), size=9, bold=recommended,
                  padx=13, pady=7)
        btn.pack(side="left")

        if recommended:
            badge_text = "Совет Марты: спорно" if uncertain else "★  Совет Марты"
            badge_fg = COLORS["orange"] if uncertain else COLORS["accent"]
            tk.Label(row, text=badge_text, bg=opt_bg, fg=badge_fg, font=f(8, "bold")).pack(
                side="left", padx=(10, 0))
        elif uncertain:
            tk.Label(row, text="Варианты почти равнозначны", bg=opt_bg, fg=COLORS["dim"],
                     font=f(8)).pack(side="left", padx=(10, 0))

        fx = tk.Frame(box, bg=opt_bg)
        fx.pack(fill="x", padx=10, pady=(0, 8))
        _effect_positions(fx, opt["effects"], gdp, opt_bg, opt.get("modifier"))


def _render_docs_empty(screen, parent: tk.Frame) -> None:
    st = screen.state
    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
    panel.pack(fill="x", pady=(0, 12))
    inside = tk.Frame(panel, bg=COLORS["panel"])
    inside.pack(fill="x", padx=28, pady=30)

    tk.Label(inside, text="✓", bg=COLORS["panel"], fg=COLORS["green"],
             font=f(30, "bold")).pack(anchor="w")
    tk.Label(inside, text="Все документы разобраны", bg=COLORS["panel"], fg=COLORS["text"],
             font=f(20, "bold", "Georgia")).pack(anchor="w", pady=(4, 4))
    msg = tk.Label(inside, text="На столе порядок. Можно издать указ за политический капитал, "
                                "скорректировать бюджет или сразу завершить месяц.",
                   bg=COLORS["panel"], fg=COLORS["text_soft"], font=f(10), justify="left", anchor="w")
    msg.pack(fill="x", pady=(0, 16))
    autowrap(msg, inside, padding=4, min_wrap=260)

    btns = tk.Frame(inside, bg=COLORS["panel"])
    btns.pack(anchor="w")
    Btn(btns, "Завершить месяц  →", screen.on_end_month, kind="primary", size=11, bold=True,
        padx=18, pady=10).pack(side="left")
    Btn(btns, "К указам", lambda: screen.switch_tab("decrees"), kind="secondary", size=10,
        pady=10).pack(side="left", padx=(8, 0))
    Btn(btns, "Бюджет", lambda: screen.switch_tab("economy"), kind="ghost", size=10,
        pady=10).pack(side="left", padx=(6, 0))

    best = st.best_decree()
    if best:
        tip = tk.Frame(inside, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        tip.pack(fill="x", pady=(18, 0))
        tk.Label(tip, text="Совет Марты", bg=COLORS["card"], fg=COLORS["accent"],
                 font=f(8, "bold")).pack(anchor="w", padx=12, pady=(9, 1))
        lbl = tk.Label(tip, text=f"Если остался свободный политический капитал, я бы издала указ "
                                 f"«{best['title']}» за {best['cost']} ПК.",
                       bg=COLORS["card"], fg=COLORS["text"], font=f(9), justify="left", anchor="w")
        lbl.pack(fill="x", padx=12, pady=(0, 10))
        autowrap(lbl, tip, padding=24, min_wrap=240)


# ====================================================================== УКАЗЫ
def render_decrees(screen) -> None:
    st = screen.state
    sf = screen.decrees_scroll
    sf.clear()
    body = sf.inner
    content = tk.Frame(body, bg=COLORS["bg"])
    content.pack(fill="x", padx=(0, 10), pady=(0, 18))

    catalog = st.decrees_catalog()
    _section_title(content, "Каталог указов",
                   f"Общие и национальные указы: {len(catalog)}. Действуют сразу и до конца партии. "
                   f"У вас {int(round(st.pc))} ПК, прибавка — {ru_number(st.pc_income(), 1)} ПК в месяц.")

    statuses = {d["id"]: st.decree_status(d) for d in catalog}
    done_count = sum(1 for s, _ in statuses.values() if s == "done")
    avail_count = sum(1 for s, _ in statuses.values() if s == "available")
    stat_row = tk.Frame(content, bg=COLORS["bg"])
    stat_row.pack(fill="x", pady=(0, 10))
    for text, color in (
        (f"Издано: {done_count} из {len(catalog)}", COLORS["text_soft"]),
        (f"Доступно сейчас: {avail_count}", COLORS["green"]),
        (f"Ждут условий: {sum(1 for s, _ in statuses.values() if s == 'locked')}", COLORS["orange"]),
    ):
        tk.Label(stat_row, text=text, bg=COLORS["panel2"], fg=color, font=f(8, "bold"),
                 padx=9, pady=4).pack(side="left", padx=(0, 6))

    # Фильтр по категориям.
    filters = tk.Frame(content, bg=COLORS["bg"])
    filters.pack(fill="x", pady=(2, 12))
    for col in range(4):
        filters.grid_columnconfigure(col, weight=1, uniform="filters")
    entries = ["Все", *DECREE_CATEGORIES]
    for i, category in enumerate(entries):
        active = screen.decree_filter == category
        btn = Btn(filters, category, lambda c=category: screen.set_decree_filter(c),
                  kind="secondary", size=9, bold=active, padx=8, pady=6)
        btn._style = ({"bg": COLORS["accent"], "hover": COLORS["accent_hover"], "fg": COLORS["accent_text"]}
                      if active else {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"]})
        btn.configure(bg=btn._style["bg"], fg=btn._style["fg"])
        r, c = divmod(i, 4)
        btn.grid(row=r, column=c, sticky="ew", padx=3, pady=3)

    best = st.best_decree()
    best_id = best["id"] if best else None
    score_map = {d["id"]: score for score, d in st.ranked_decrees(affordable=False)}
    order_index = {d["id"]: i for i, d in enumerate(catalog)}

    if screen.decree_filter == "Все":
        shown = list(catalog)
    else:
        shown = [d for d in catalog if d["category"] == screen.decree_filter]

    group_order = {"available": 0, "no_pc": 1, "locked": 2, "done": 3}

    def sort_key(d):
        status = statuses[d["id"]][0]
        if screen.decree_filter == "Все":
            if status == "available":
                return (0, -score_map.get(d["id"], -999.0), order_index[d["id"]])
            if status == "no_pc":
                return (1, -score_map.get(d["id"], -999.0), order_index[d["id"]])
            return (group_order[status], 0.0, order_index[d["id"]])
        return (group_order[status], 0.0, order_index[d["id"]])

    shown.sort(key=sort_key)

    if not shown:
        tk.Label(content, text="В этой категории пока нет указов.", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=f(10)).pack(anchor="w", pady=20)
        sf.refresh()
        return

    for decree in shown:
        _decree_card(screen, content, decree, statuses[decree["id"]], decree["id"] == best_id)
    sf.refresh()


def _decree_card(screen, parent: tk.Frame, decree: dict, status_info: tuple[str, str],
                 recommended: bool) -> None:
    st = screen.state
    status, reason = status_info
    cat_color = CATEGORY_COLORS.get(decree["category"], COLORS["accent"])
    is_done = status == "done"
    bg = COLORS["panel"] if is_done else COLORS["card"]
    border = COLORS["accent"] if recommended else (COLORS["border"] if is_done else COLORS["border_light"])

    card = tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1)
    card.pack(fill="x", pady=(0, 10))
    inner = tk.Frame(card, bg=bg)
    inner.pack(fill="x", padx=15, pady=(11, 12))

    top = tk.Frame(inner, bg=bg)
    top.pack(fill="x")
    chip(top, decree["category"].upper(), fg=cat_color, bg=COLORS["card2"] if not is_done else COLORS["panel2"],
         size=8, padx=8, pady=3).pack(side="left")
    if decree.get("country"):
        chip(top, "НАЦИОНАЛЬНЫЙ УКАЗ", fg=COLORS["accent"],
             bg=COLORS["card2"] if not is_done else COLORS["panel2"],
             size=8, padx=8, pady=3).pack(side="left", padx=(6, 0))

    cost_fg = COLORS["dim"] if is_done else (COLORS["accent"] if st.pc >= decree["cost"] else COLORS["orange"])
    tk.Label(top, text=f"{decree['cost']} ПК", bg=bg, fg=cost_fg,
             font=f(10, "bold")).pack(side="right")
    if recommended:
        tk.Label(top, text="★  Совет Марты", bg=bg, fg=COLORS["accent"],
                 font=f(8, "bold")).pack(side="right", padx=(0, 12))
    elif is_done:
        tk.Label(top, text="✓  Издан", bg=bg, fg=COLORS["green"],
                 font=f(8, "bold")).pack(side="right", padx=(0, 12))

    title_fg = COLORS["text_soft"] if is_done else COLORS["text"]
    title = tk.Label(inner, text=decree["title"], bg=bg, fg=title_fg, font=f(13, "bold"),
                     anchor="w", justify="left")
    title.pack(fill="x", pady=(7, 3))
    autowrap(title, inner, padding=4, min_wrap=240)

    desc = tk.Label(inner, text=decree["description"], bg=bg,
                    fg=COLORS["muted"] if is_done else COLORS["text_soft"],
                    font=f(9), anchor="w", justify="left")
    desc.pack(fill="x", pady=(0, 8))
    autowrap(desc, inner, padding=4, min_wrap=260)

    fx = tk.Frame(inner, bg=bg)
    fx.pack(fill="x", pady=(0, 9))
    _effect_positions(fx, decree["effects"], st.gdp, bg, decree.get("modifier"))

    action = tk.Frame(inner, bg=bg)
    action.pack(fill="x", pady=(2, 0))

    if is_done:
        btn = Btn(action, "✓  Указ уже издан", kind="secondary", size=9, padx=14, pady=8)
        btn.set_enabled(False)
        btn.pack(side="left")
        note = "Действует до конца партии" if decree.get("modifier") else "Результат уже учтён в показателях"
        tk.Label(action, text=note, bg=bg, fg=COLORS["dim"], font=f(8)).pack(side="left", padx=(10, 0))
    elif status == "available":
        btn = Btn(action, f"Издать указ  ·  {decree['cost']} ПК",
                  lambda d=decree["id"]: screen.on_issue_decree(d),
                  kind=("primary" if recommended else "blue"), size=9, bold=recommended,
                  padx=16, pady=8)
        btn.pack(side="left")
        if recommended:
            tk.Label(action, text="Лучший выбор с учётом текущей ситуации", bg=bg, fg=COLORS["muted"],
                     font=f(8)).pack(side="left", padx=(10, 0))
        else:
            tk.Label(action, text="Указ вступит в силу немедленно", bg=bg, fg=COLORS["dim"],
                     font=f(8)).pack(side="left", padx=(10, 0))
    else:
        btn = Btn(action, f"Издать указ  ·  {decree['cost']} ПК", kind="secondary", size=9,
                  padx=16, pady=8)
        btn.set_enabled(False)
        btn.pack(side="left")
        if status == "locked":
            note = f"Условие: {reason.lower()}" if reason else "Условия пока не выполнены"
            color = COLORS["orange"]
        else:
            note = reason
            color = COLORS["muted"]
        lbl = tk.Label(action, text=note, bg=bg, fg=color, font=f(8, "bold"), anchor="w", justify="left")
        lbl.pack(side="left", padx=(10, 0), fill="x", expand=True)
        autowrap(lbl, action, padding=220, min_wrap=140)


# ====================================================================== ЭКОНОМИКА
def render_economy(screen) -> None:
    st = screen.state
    sf = screen.economy_scroll
    sf.clear()
    body = sf.inner
    content = tk.Frame(body, bg=COLORS["bg"])
    content.pack(fill="x", padx=(0, 10), pady=(0, 20))

    _section_title(content, "Экономика страны",
                   f"Прогноз роста, бюджет и качество жизни. {screen.state.current_month_label}.")

    _economy_kpis(screen, content)
    _economy_chart(screen, content)
    _economy_fiscal(screen, content)
    _economy_indices(screen, content)
    sf.refresh()


def _economy_kpis(screen, parent: tk.Frame) -> None:
    st = screen.state
    bp = st.budget_preview()
    forecast = st.forecast_growth_real()
    growth_delta = forecast - st.growth_base
    balance = bp["balance"]
    deficit_pct = bp["deficit_pct"]

    inf = st.inflation
    inf_color = COLORS["green"] if inf <= 4 else (COLORS["accent"] if inf <= 8 else COLORS["red"])
    unemp = st.unemployment
    u_color = COLORS["green"] if unemp <= 5 else (COLORS["accent"] if unemp <= 8 else COLORS["red"])
    debt = st.debt_ratio
    d_color = COLORS["green"] if debt < 60 else (COLORS["accent"] if debt < 100 else COLORS["orange"])
    g_color = COLORS["green"] if forecast >= 2 else (COLORS["accent"] if forecast >= 0.8 else COLORS["red"])
    q_color = COLORS["green"] if st.quality_index >= 65 else (COLORS["blue"] if st.quality_index >= 50 else COLORS["orange"])
    bal_color = COLORS["green"] if balance >= 0 else COLORS["red"]

    cards = [
        ("ВВП (номинал)", fmt_money(st.gdp), COLORS["text"],
         f"{fmt_int(st.gdp_per_capita)} $ на душу"),
        ("Реальный рост", fmt_pct(forecast, 1, True), g_color,
         f"потенциал {fmt_pct(st.growth_base, 1, True)}  ·  {ru_number(growth_delta, 1, True)} п.п."),
        ("Инфляция", fmt_pct(inf, 1), inf_color,
         f"цель 3%  ·  {ru_number(inf - 3.0, 1, True)} п.п. к цели"),
        ("Безработица", fmt_pct(unemp, 1), u_color,
         f"структурная {fmt_pct(st.unemployment_struct, 1)}"),
        ("Госдолг", fmt_pct(debt, 0) + " ВВП", d_color,
         f"обслуживание {fmt_pct(bp['debt_service_pct'], 1)} ВВП в год"),
        ("Баланс бюджета", fmt_money(balance, signed=True), bal_color,
         ("профицит " if deficit_pct <= 0 else "дефицит ") + fmt_pct(abs(deficit_pct), 1) + " ВВП"),
        ("Казна", fmt_money(st.treasury, digits=1), COLORS["text"],
         f"процент по долгу {fmt_pct(bp['interest_rate'], 1)}"),
        ("Качество жизни", f"{ru_number(st.quality_index, 1)} / 100", q_color,
         "среднее шести индексов"),
    ]
    grid = tk.Frame(parent, bg=COLORS["bg"])
    grid.pack(fill="x", pady=(0, 14))
    for col in range(4):
        grid.grid_columnconfigure(col, weight=1, uniform="kpi")
    for idx, (label, value, color, sub) in enumerate(cards):
        r, c = divmod(idx, 4)
        card = tk.Frame(grid, bg=COLORS["panel"], padx=11, pady=9,
                        highlightbackground=COLORS["border"], highlightthickness=1)
        card.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
        tk.Label(card, text=label, bg=COLORS["panel"], fg=COLORS["muted"], font=f(8),
                 anchor="w").pack(fill="x")
        val_size = 15 if len(value) <= 9 else 13
        tk.Label(card, text=value, bg=COLORS["panel"], fg=color, font=f(val_size, "bold"),
                 anchor="w").pack(fill="x", pady=(2, 1))
        sub_lbl = tk.Label(card, text=sub, bg=COLORS["panel"], fg=COLORS["dim"], font=f(7),
                           anchor="w", justify="left")
        sub_lbl.pack(fill="x", pady=(1, 0))
        autowrap(sub_lbl, card, padding=22, min_wrap=90)


def _economy_chart(screen, parent: tk.Frame) -> None:
    st = screen.state
    metric = screen.chart_metric if screen.chart_metric in CHART_INFO else "gdp"
    title, unit, color, digits = CHART_INFO[metric]

    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
    panel.pack(fill="x", pady=(0, 14))
    inner = tk.Frame(panel, bg=COLORS["panel"])
    inner.pack(fill="x", padx=14, pady=(11, 10))

    head = tk.Frame(inner, bg=COLORS["panel"])
    head.pack(fill="x")
    tk.Label(head, text="Динамика за каденцию", bg=COLORS["panel"], fg=COLORS["text"],
             font=f(12, "bold")).pack(side="left")
    hist = st.history
    last_val = float(hist[-1].get(metric, 0.0))
    first_val = float(hist[0].get(metric, 0.0))
    delta = last_val - first_val
    delta_color = (COLORS["green"] if delta >= 0 else COLORS["red"]) if metric != "inflation" else change_color(delta, invert=True)
    tk.Label(head, text=f"{title}: {ru_number(last_val, digits)} {unit}  ({ru_number(delta, digits, True)})",
             bg=COLORS["panel"], fg=delta_color, font=f(9, "bold")).pack(side="right")

    # Кнопки выбора показателя.
    selector = tk.Frame(inner, bg=COLORS["panel"])
    selector.pack(fill="x", pady=(8, 4))
    for i, (key, label) in enumerate(CHART_METRICS):
        active = key == metric
        btn = Btn(selector, label, lambda k=key: screen.set_chart_metric(k), kind="dark",
                  size=8, bold=active, padx=10, pady=5)
        btn._style = ({"bg": COLORS["accent"], "hover": COLORS["accent_hover"], "fg": COLORS["accent_text"]}
                      if active else {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"]})
        btn.configure(bg=btn._style["bg"], fg=btn._style["fg"])
        btn.pack(side="left", padx=(0, 5))

    canvas = tk.Canvas(inner, bg=COLORS["panel"], highlightthickness=0, bd=0, height=228)
    canvas.pack(fill="x", pady=(4, 0))
    history = [dict(row) for row in hist]
    canvas.bind("<Configure>", lambda _e, c=canvas, h=history, m=metric: _draw_chart(c, h, m))


def _draw_chart(canvas: tk.Canvas, history: list[dict], metric: str) -> None:
    w = canvas.winfo_width()
    h = canvas.winfo_height()
    if w < 60 or h < 60:
        return
    canvas.delete("all")
    _, unit, color, digits = CHART_INFO.get(metric, CHART_INFO["gdp"])
    values = [float(row.get(metric, 0.0)) for row in history]
    n = len(values)

    left, right, top, bottom = 58, 16, 16, 28
    plot_w = max(10, w - left - right)
    plot_h = max(10, h - top - bottom)

    vmin, vmax = min(values), max(values)
    if metric in ("approval", "stability"):
        lo, hi = 0.0, 100.0
    else:
        span = max(vmax - vmin, abs(vmax) * 0.04, 1.0)
        lo = vmin - span * 0.22
        hi = vmax + span * 0.22
        if metric in ("debt", "gdp") and vmin > 0:
            lo = max(0.0, min(lo, vmin * 0.92))
        if metric == "inflation" and vmin >= 0:
            lo = max(0.0, lo)
    if abs(hi - lo) < 1e-9:
        hi = lo + 1.0

    def ypos(v: float) -> float:
        return top + plot_h * (hi - v) / (hi - lo)

    def xpos(i: int) -> float:
        if n <= 1:
            return left + plot_w / 2.0
        return left + plot_w * i / (n - 1)

    grid_color = "#22344f"
    # Горизонтальная сетка и подписи оси Y.
    for k in range(4):
        val = lo + (hi - lo) * k / 3.0
        y = ypos(val)
        canvas.create_line(left, y, w - right, y, fill=grid_color, width=1)
        label_val = f"{val:.0f}" if (hi - lo) >= 8 or metric in ("approval", "stability") else f"{val:.1f}"
        canvas.create_text(left - 7, y, text=label_val, anchor="e", fill=COLORS["dim"], font=f(7))

    # Вертикальные линии у начала годов и подписи оси X.
    tick_indices = sorted(set([0, n - 1] + [i for i, row in enumerate(history)
                                           if row["turn"] in (12, 24, 36)]))
    if n > 1:
        for i in tick_indices:
            x = xpos(i)
            row = history[i]
            if row["turn"] in (12, 24, 36):
                canvas.create_line(x, top, x, top + plot_h, fill=grid_color, width=1, dash=(2, 3))
            label = short_month_label(row["turn"]) if row["turn"] > 0 else "Старт"
            anchor = "w" if i == 0 else ("e" if i == n - 1 else "center")
            if i == 0:
                x += 2
            elif i == n - 1:
                x -= 2
            canvas.create_text(x, h - bottom + 13, text=label, anchor=anchor,
                               fill=COLORS["muted"] if i in (0, n - 1) else COLORS["dim"], font=f(7))

    if n == 1:
        cx, cy = xpos(0), ypos(values[0])
        canvas.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill=color, outline=COLORS["text"])
        canvas.create_text(cx, cy - 18, text="Старт. Завершите месяц, чтобы увидеть динамику",
                           fill=COLORS["muted"], font=f(8))
        return

    points = [(xpos(i), ypos(v)) for i, v in enumerate(values)]
    fill_color = _blend(COLORS["panel"], color, 0.16)
    polygon = [left, top + plot_h] + [coord for point in points for coord in point] + [points[-1][0], top + plot_h]
    # Заливка только под линией, начиная от первой точки (не от левого края).
    polygon = [points[0][0], top + plot_h] + [coord for point in points for coord in point] + [points[-1][0], top + plot_h]
    canvas.create_polygon(polygon, fill=fill_color, outline="")
    canvas.create_line([coord for point in points for coord in point], fill=color, width=2,
                       joinstyle="round", capstyle="round")
    step = max(1, n // 16)
    for i, (x, y) in enumerate(points):
        if i % step == 0 or i == n - 1:
            r = 3.5 if i == n - 1 else 2.2
            outline = COLORS["text"] if i == n - 1 else ""
            canvas.create_oval(x - r, y - r, x + r, y + r, fill=color, outline=outline, width=1)

    # Последнее значение — плашкой в правом верхнем углу графика.
    last_text = f"{ru_number(values[-1], digits)} {unit}"
    tx, ty = w - right, top + 2
    text_id = canvas.create_text(tx, ty, text=last_text, anchor="ne", fill=color, font=f(9, "bold"))
    bbox = canvas.bbox(text_id)
    if bbox:
        bg_id = canvas.create_rectangle(bbox[0] - 6, bbox[1] - 3, bbox[2] + 6, bbox[3] + 3,
                                        fill=COLORS["panel"], outline=COLORS["border"])
        canvas.tag_lower(bg_id, text_id)


def _economy_fiscal(screen, parent: tk.Frame) -> None:
    st = screen.state
    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
    panel.pack(fill="x", pady=(0, 14))
    inner = tk.Frame(panel, bg=COLORS["panel"])
    inner.pack(fill="x", padx=14, pady=(11, 12))

    head = tk.Frame(inner, bg=COLORS["panel"])
    head.pack(fill="x")
    tk.Label(head, text="Бюджетный манёвр", bg=COLORS["panel"], fg=COLORS["text"],
             font=f(12, "bold")).pack(side="left")
    ok_now, why = st.can_change_fiscal()
    badge = "Доступен" if ok_now else "Недоступен"
    bcolor = COLORS["green"] if ok_now else COLORS["orange"]
    tk.Label(head, text=badge, bg=COLORS["panel"], fg=bcolor, font=f(8, "bold")).pack(side="right")

    expl = tk.Label(inner, text=f"Налоговая ставка и первичные расходы в % ВВП (без обслуживания долга). "
                                f"Изменение стоит {FISCAL_PC_COST} ПК и доступно не чаще, чем раз в "
                                f"{FISCAL_COOLDOWN} месяца. Новые ставки начинают действовать со следующего месяца.",
                    bg=COLORS["panel"], fg=COLORS["muted"], font=f(8), justify="left", anchor="w")
    expl.pack(fill="x", pady=(3, 10))
    autowrap(expl, inner, padding=4, min_wrap=260)

    # Предлагаемые значения живут на игровом экране, чтобы не сбрасываться при перерисовке.
    if not hasattr(screen, "_eco_tax"):
        screen._eco_tax = round(st.tax_rate * 2) / 2.0
    if not hasattr(screen, "_eco_spend"):
        screen._eco_spend = round(st.spending_rate * 2) / 2.0
    screen._eco_tax = min(MAX_TAX, max(MIN_TAX, float(screen._eco_tax)))
    screen._eco_spend = min(MAX_SPEND, max(MIN_SPEND, float(screen._eco_spend)))

    sliders = tk.Frame(inner, bg=COLORS["panel"])
    sliders.pack(fill="x")
    for col in range(2):
        sliders.grid_columnconfigure(col, weight=1, uniform="sliders")

    tax_var = tk.DoubleVar(master=screen, value=screen._eco_tax)
    spend_var = tk.DoubleVar(master=screen, value=screen._eco_spend)

    tax_col = tk.Frame(sliders, bg=COLORS["panel"])
    tax_col.grid(row=0, column=0, sticky="ew", padx=(0, 9))
    spend_col = tk.Frame(sliders, bg=COLORS["panel"])
    spend_col.grid(row=0, column=1, sticky="ew", padx=(9, 0))

    tax_now = tk.Label(tax_col, text="", bg=COLORS["panel"], fg=COLORS["text"], font=f(10, "bold"),
                       anchor="w")
    tax_now.pack(fill="x")
    tax_sub = tk.Label(tax_col, text="сколько государство собирает с экономики", bg=COLORS["panel"],
                       fg=COLORS["dim"], font=f(7), anchor="w")
    tax_sub.pack(fill="x", pady=(0, 3))
    tax_scale = ttk.Scale(tax_col, from_=MIN_TAX, to=MAX_TAX, orient="horizontal", variable=tax_var,
                          style="Budget.Horizontal.TScale")
    tax_scale.pack(fill="x")

    spend_now = tk.Label(spend_col, text="", bg=COLORS["panel"], fg=COLORS["text"], font=f(10, "bold"),
                         anchor="w")
    spend_now.pack(fill="x")
    spend_sub = tk.Label(spend_col, text="первичные расходы бюджета", bg=COLORS["panel"],
                         fg=COLORS["dim"], font=f(7), anchor="w")
    spend_sub.pack(fill="x", pady=(0, 3))
    spend_scale = ttk.Scale(spend_col, from_=MIN_SPEND, to=MAX_SPEND, orient="horizontal",
                            variable=spend_var, style="Budget.Horizontal.TScale")
    spend_scale.pack(fill="x")

    # Предпросмотр параметров бюджета.
    preview = tk.Frame(inner, bg=COLORS["panel2"], highlightbackground=COLORS["border"], highlightthickness=1)
    preview.pack(fill="x", pady=(12, 8))
    pgrid = tk.Frame(preview, bg=COLORS["panel2"])
    pgrid.pack(fill="x", padx=10, pady=8)
    for c in range(4):
        pgrid.grid_columnconfigure(c, weight=1, uniform="budget_prev")

    prev_labels: dict[str, tk.Label] = {}
    prev_subs: dict[str, tk.Label] = {}
    for i, (key, label) in enumerate((("revenue", "Доходы"), ("expenses", "Расходы"),
                                      ("interest", "Обслуживание долга"), ("balance", "Баланс"))):
        tk.Label(pgrid, text=label, bg=COLORS["panel2"], fg=COLORS["muted"], font=f(7),
                 anchor="w").grid(row=0, column=i, sticky="w", padx=(0, 4))
        val_lbl = tk.Label(pgrid, text="", bg=COLORS["panel2"], fg=COLORS["text"], font=f(11, "bold"),
                           anchor="w")
        val_lbl.grid(row=1, column=i, sticky="w")
        sub_lbl = tk.Label(pgrid, text="", bg=COLORS["panel2"], fg=COLORS["dim"], font=f(7),
                           anchor="w", justify="left")
        sub_lbl.grid(row=2, column=i, sticky="w")
        autowrap(sub_lbl, pgrid, padding=4, min_wrap=70)
        prev_labels[key] = val_lbl
        prev_subs[key] = sub_lbl

    fx_label = tk.Label(inner, text="", bg=COLORS["panel"], fg=COLORS["text_soft"], font=f(8, "bold"),
                        justify="left", anchor="w")
    fx_label.pack(fill="x", pady=(0, 8))
    autowrap(fx_label, inner, padding=4, min_wrap=260)

    actions = tk.Frame(inner, bg=COLORS["panel"])
    actions.pack(fill="x")
    apply_btn = Btn(actions, f"Применить манёвр  ·  {FISCAL_PC_COST} ПК",
                    lambda: screen.on_apply_fiscal(round(screen._eco_tax * 2) / 2.0,
                                                   round(screen._eco_spend * 2) / 2.0),
                    kind="primary", size=10, bold=True, padx=16, pady=9)
    apply_btn.pack(side="left")
    reset_btn = Btn(actions, "Сбросить", lambda: _reset_fiscal(screen), kind="secondary", size=9,
                    padx=13, pady=9)
    reset_btn.pack(side="left", padx=(8, 0))
    status_lbl = tk.Label(actions, text="", bg=COLORS["panel"], fg=COLORS["muted"], font=f(8),
                          anchor="w", justify="left")
    status_lbl.pack(side="left", padx=(12, 0), fill="x", expand=True)
    autowrap(status_lbl, actions, padding=260, min_wrap=130)

    base = st.budget_preview()
    cur_tax, cur_spend = st.tax_rate, st.spending_rate

    def update(*_args):
        tax = round(float(tax_var.get()) * 2) / 2.0
        spend = round(float(spend_var.get()) * 2) / 2.0
        # Привязываем ползунки к сетке 0,5 п.п.
        if abs(tax_var.get() - tax) > 1e-9:
            tax_var.set(tax)
        if abs(spend_var.get() - spend) > 1e-9:
            spend_var.set(spend)
        screen._eco_tax, screen._eco_spend = tax, spend
        changed = abs(tax - cur_tax) > 1e-9 or abs(spend - cur_spend) > 1e-9

        tax_now.configure(text=f"Налоги: {ru_number(cur_tax, 1)}%  →  {ru_number(tax, 1)}%",
                          fg=COLORS["accent"] if abs(tax - cur_tax) > 1e-9 else COLORS["text"])
        spend_now.configure(text=f"Расходы: {ru_number(cur_spend, 1)}%  →  {ru_number(spend, 1)}% ВВП",
                            fg=COLORS["accent"] if abs(spend - cur_spend) > 1e-9 else COLORS["text"])

        bp = st.budget_preview(tax, spend)
        d_balance = bp["balance"] - base["balance"]
        prev_labels["revenue"].configure(text=fmt_money(bp["revenue"]),
                                         fg=COLORS["green"] if bp["revenue"] >= base["revenue"] else COLORS["red"])
        prev_subs["revenue"].configure(text="в месяц")
        prev_labels["expenses"].configure(text=fmt_money(bp["expenses"]),
                                          fg=COLORS["green"] if bp["expenses"] <= base["expenses"] else COLORS["orange"])
        prev_subs["expenses"].configure(text="первичные, в месяц")
        prev_labels["interest"].configure(text=fmt_money(bp["interest"]), fg=COLORS["text_soft"])
        prev_subs["interest"].configure(text=f"ставка {fmt_pct(bp['interest_rate'], 1)}")
        prev_labels["balance"].configure(text=fmt_money(bp["balance"], signed=True),
                                         fg=COLORS["green"] if bp["balance"] >= 0 else COLORS["red"])
        prev_subs["balance"].configure(
            text=f"{ru_number(d_balance, 2, True)} млрд $ к текущему" if changed else "текущий курс")

        effects = st.fiscal_preview_effects(tax, spend)
        if effects:
            parts = []
            for key, val in effects.items():
                q = _effect_quality(key, float(val))
                mark = "▲" if q > 0 else ("▼" if q < 0 else "•")
                text = effect_amount_text(key, float(val), st.gdp)
                parts.append(f"{mark} {text}")
            fx_label.configure(text="Сразу после манёвра:   " + "   ·   ".join(parts),
                               fg=COLORS["text_soft"])
        else:
            fx_label.configure(text="Ползунки стоят на текущих ставках. Сдвиньте их, чтобы увидеть эффект.",
                               fg=COLORS["dim"])

        can_now, reason_now = st.can_change_fiscal()
        apply_btn.set_enabled(can_now and changed)
        if not can_now:
            status_lbl.configure(text=reason_now, fg=COLORS["orange"])
        elif not changed:
            status_lbl.configure(text="Ставки не изменены", fg=COLORS["dim"])
        else:
            status_lbl.configure(text=f"Манёвр спишет {FISCAL_PC_COST} ПК. Одобрение и деловой климат "
                                      f"отреагируют сразу.", fg=COLORS["muted"])

    tax_scale.configure(command=update)
    spend_scale.configure(command=update)
    update()


def _reset_fiscal(screen) -> None:
    screen._eco_tax = round(screen.state.tax_rate * 2) / 2.0
    screen._eco_spend = round(screen.state.spending_rate * 2) / 2.0
    screen.rerender_current(preserve_scroll=True)


def _economy_indices(screen, parent: tk.Frame) -> None:
    st = screen.state
    panel = tk.Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
    panel.pack(fill="x", pady=(0, 4))
    inner = tk.Frame(panel, bg=COLORS["panel"])
    inner.pack(fill="x", padx=14, pady=(11, 12))

    head = tk.Frame(inner, bg=COLORS["panel"])
    head.pack(fill="x", pady=(0, 8))
    tk.Label(head, text="Качество жизни и институты", bg=COLORS["panel"], fg=COLORS["text"],
             font=f(12, "bold")).pack(side="left")
    tk.Label(head, text="0–100, влияют на итоговую оценку", bg=COLORS["panel"], fg=COLORS["dim"],
             font=f(8)).pack(side="right")

    grid = tk.Frame(inner, bg=COLORS["panel"])
    grid.pack(fill="x")
    for col in range(2):
        grid.grid_columnconfigure(col, weight=1, uniform="idx_econ")

    for idx, key in enumerate(INDEX_KEYS):
        val = float(st.indices[key])
        start = float(st.country["indices"].get(key, val))
        delta = val - start
        color = (COLORS["green"] if val >= 70 else COLORS["accent"] if val >= 55
                 else COLORS["orange"] if val >= 40 else COLORS["red"])
        cell = tk.Frame(grid, bg=COLORS["panel2"], highlightbackground=COLORS["border"], highlightthickness=1)
        r, c = divmod(idx, 2)
        cell.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)

        top = tk.Frame(cell, bg=COLORS["panel2"])
        top.pack(fill="x", padx=10, pady=(7, 2))
        tk.Label(top, text=INDEX_LABELS[key], bg=COLORS["panel2"], fg=COLORS["text_soft"],
                 font=f(9)).pack(side="left")
        tk.Label(top, text=ru_number(val, 1), bg=COLORS["panel2"], fg=color,
                 font=f(12, "bold")).pack(side="right")
        Bar(cell, width=200, height=6, value=val, color=color, bg=COLORS["panel2"]).pack(
            fill="x", padx=10, pady=(2, 3))
        delta_text = ("без изменений" if abs(delta) < 0.05 else
                      f"{ru_number(delta, 1, True)} к старту ({ru_number(start, 0)})")
        tk.Label(cell, text=delta_text, bg=COLORS["panel2"], fg=change_color(delta) if abs(delta) >= 0.05 else COLORS["dim"],
                 font=f(7), anchor="w").pack(fill="x", padx=10, pady=(0, 6))
