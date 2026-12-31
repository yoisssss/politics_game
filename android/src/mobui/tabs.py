"""Содержимое вкладок мобильного игрового экрана: документы, указы, экономика."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.slider import Slider

from app.countries import FISCAL_COOLDOWN, FISCAL_PC_COST
from app.decrees import DECREE_CATEGORIES
from app.documents import DOC_TYPES
from app.engine import MAX_SPEND, MAX_TAX, MIN_SPEND, MIN_TAX
from app.theme import COLORS, change_color
from app.utils import (
    INDEX_KEYS, INDEX_LABELS, effect_amount_text,
    fmt_int, fmt_money, fmt_pct, ru_number,
)
from .charts import CHART_INFO, CHART_METRICS, ChartWidget
from .texts import docs_word
from .theme import CATEGORY_COLORS, rgba
from .widgets import (
    AutoBtn, Bar, Btn, Chip, ChipRow, LineLabel, Panel, WLabel, add_grid_tiles,
    build_effects, card, divider, effect_quality, grid_container, hbox,
    info_tile, section_head, vbox,
)


def _chip_style(active: bool) -> dict:
    if active:
        return {"bg": COLORS["accent"], "hover": COLORS["accent_hover"],
                "fg": COLORS["accent_text"], "disabled_bg": "#5a4a25", "disabled_fg": "#b8a57c"}
    return {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
            "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]}


# ====================================================================== ДОКУМЕНТЫ
def render_documents(screen) -> None:
    st = screen.state
    box = screen.box
    box.add_widget(section_head("Повестка дня", f"{len(st.inbox)} {docs_word(len(st.inbox))} на подпись  ·  "
                                                 "решения вступают в силу сразу"))
    if not st.inbox:
        _render_docs_empty(screen)
        return
    for idx, doc in enumerate(st.inbox):
        _doc_card(screen, doc, idx + 1)
    box.add_widget(WLabel("Нерешённые документы сгорают в конце месяца. Марта помечает вариант, "
                          "который считает лучшим, — но окончательный выбор за вами.",
                          size=8.5, color=COLORS["dim"]))


def _doc_card(screen, doc: dict, number: int) -> None:
    st = screen.state
    gdp = st.gdp
    type_color = DOC_TYPES.get(doc["type"], COLORS["accent"])
    adv = st.doc_advice(doc)

    panel = card(bg=COLORS["card"], border=COLORS["border_light"], padding=(11, 9, 11, 11), spacing=6)
    top = hbox(spacing=6)
    top.add_widget(Chip(doc["type"].upper(), fg=type_color, bg=COLORS["card2"], size=8, pad_h=8, pad_v=3))
    from kivy.uix.widget import Widget
    top.add_widget(Widget(size_hint_x=1))
    top.add_widget(LineLabel(f"Документ {number} из {len(st.inbox)}", size=8,
                             color=COLORS["dim"], size_hint_x=None, width=dp(102), align="right"))
    panel.add_widget(top)

    panel.add_widget(WLabel(doc["title"], size=13.5, bold=True, color=COLORS["text"]))
    panel.add_widget(WLabel(doc["text"], size=9.8, color=COLORS["text_soft"]))
    panel.add_widget(divider())
    panel.add_widget(LineLabel("ВАШЕ РЕШЕНИЕ", size=8.2, bold=True, color=COLORS["muted"]))

    for opt_idx, opt in enumerate(doc["options"]):
        recommended = opt_idx == adv["index"]
        uncertain = bool(adv.get("uncertain")) and recommended
        opt_bg = COLORS["card2"] if recommended else COLORS["panel2"]
        opt_border = (COLORS["accent"] if recommended and not uncertain
                      else (COLORS["border_light"] if recommended else COLORS["border"]))
        opt_box = Panel(bg=opt_bg, border=opt_border, radius=10, padding=(10, 8, 10, 9), spacing=5)
        opt_box.add_widget(AutoBtn(
            opt["label"],
            on_press=lambda u=doc["uid"], i=opt_idx: screen.on_choose_document(u, i),
            kind=("primary" if recommended else "secondary"),
            size=9.5, bold=recommended, min_width=90, height=38,
        ))
        if recommended:
            badge_text = "Совет Марты: спорно" if uncertain else "★  Совет Марты"
            badge_fg = COLORS["orange"] if uncertain else COLORS["accent"]
            opt_box.add_widget(LineLabel(badge_text, size=8.8, bold=True, color=badge_fg))
        elif uncertain:
            opt_box.add_widget(LineLabel("Варианты почти равнозначны", size=8.5, color=COLORS["dim"]))
        opt_box.add_widget(build_effects(opt["effects"], gdp, opt.get("modifier"),
                                         size=9.8, columns=2))
        panel.add_widget(opt_box)

    screen.box.add_widget(panel)


def _render_docs_empty(screen) -> None:
    st = screen.state
    box = screen.box
    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(14, 12, 14, 14), spacing=6)
    panel.add_widget(LineLabel("✓", size=26, bold=True, color=COLORS["green"]))
    panel.add_widget(WLabel("Все документы разобраны", size=17, bold=True, color=COLORS["text"]))
    panel.add_widget(WLabel("На столе порядок. Можно издать указ за политический капитал, "
                            "скорректировать бюджет или сразу завершить месяц.",
                            size=10, color=COLORS["text_soft"]))
    panel.add_widget(Btn("Завершить месяц  →", on_press=lambda *_: screen.on_end_month(),
                         kind="primary", size=11, bold=True, height=44))
    row = hbox(spacing=8)
    row.add_widget(Btn("К указам", on_press=lambda *_: screen.switch_tab("decrees"),
                       kind="secondary", size=9.5, height=38, size_hint_x=1))
    row.add_widget(Btn("Бюджет", on_press=lambda *_: screen.switch_tab("economy"),
                       kind="ghost", size=9.5, height=38, size_hint_x=1))
    panel.add_widget(row)
    best = st.best_decree()
    if best:
        tip = card(bg=COLORS["card"], border=COLORS["border"], padding=(11, 8, 11, 9), spacing=3)
        tip.add_widget(LineLabel("Совет Марты", size=8.5, bold=True, color=COLORS["accent"]))
        tip.add_widget(WLabel(f"Если остался свободный политический капитал, я бы издала указ "
                              f"«{best['title']}» за {best['cost']} ПК.",
                              size=9.5, color=COLORS["text"]))
        panel.add_widget(tip)
    box.add_widget(panel)


# ====================================================================== УКАЗЫ
def render_decrees(screen) -> None:
    st = screen.state
    box = screen.box
    catalog = st.decrees_catalog()
    box.add_widget(section_head(
        "Каталог указов",
        f"Общие и национальные указы: {len(catalog)}. Действуют сразу и до конца партии. "
        f"У вас {int(round(st.pc))} ПК, прибавка — {ru_number(st.pc_income(), 1)} ПК в месяц."))

    statuses = {d["id"]: st.decree_status(d) for d in catalog}
    done_count = sum(1 for s, _ in statuses.values() if s == "done")
    avail_count = sum(1 for s, _ in statuses.values() if s == "available")
    locked_count = sum(1 for s, _ in statuses.values() if s == "locked")
    stat_row = ChipRow(height=30, spacing=6, items=[
        Chip(f"Издано: {done_count} из {len(catalog)}", fg=COLORS["text_soft"], bg=COLORS["panel2"], size=8),
        Chip(f"Доступно сейчас: {avail_count}", fg=COLORS["green"], bg=COLORS["panel2"], size=8),
        Chip(f"Ждут условий: {locked_count}", fg=COLORS["orange"], bg=COLORS["panel2"], size=8),
    ])
    box.add_widget(stat_row)

    entries = ["Все", *DECREE_CATEGORIES]
    filter_items = [
        AutoBtn(category, on_press=lambda c=category: screen.set_decree_filter(c),
                style=_chip_style(screen.decree_filter == category),
                size=9, bold=screen.decree_filter == category, min_width=52, height=32)
        for category in entries
    ]
    box.add_widget(ChipRow(height=36, spacing=6, items=filter_items))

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
            if status in ("available", "no_pc"):
                return (group_order[status], -score_map.get(d["id"], -999.0), order_index[d["id"]])
            return (group_order[status], 0.0, order_index[d["id"]])
        return (group_order[status], 0.0, order_index[d["id"]])

    shown.sort(key=sort_key)
    if not shown:
        box.add_widget(WLabel("В этой категории пока нет указов.", size=10, color=COLORS["muted"]))
        return
    for decree in shown:
        _decree_card(screen, decree, statuses[decree["id"]], decree["id"] == best_id)


def _decree_card(screen, decree: dict, status_info: tuple[str, str], recommended: bool) -> None:
    from kivy.uix.widget import Widget
    st = screen.state
    status, reason = status_info
    cat_color = CATEGORY_COLORS.get(decree["category"], COLORS["accent"])
    is_done = status == "done"
    bg = COLORS["panel"] if is_done else COLORS["card"]
    border = COLORS["accent"] if recommended else (COLORS["border"] if is_done else COLORS["border_light"])

    panel = card(bg=bg, border=border, padding=(11, 8, 11, 10), spacing=5)
    top = hbox(spacing=6)
    top.add_widget(Chip(decree["category"].upper(), fg=cat_color,
                        bg=(COLORS["panel2"] if is_done else COLORS["card2"]),
                        size=7.8, pad_h=7, pad_v=3))
    top.add_widget(Widget(size_hint_x=1))
    if recommended:
        top.add_widget(LineLabel("★ Совет Марты", size=8.5, bold=True, color=COLORS["accent"],
                                 size_hint_x=None, width=dp(104), align="left"))
    elif is_done:
        top.add_widget(LineLabel("✓ Издан", size=8.5, bold=True, color=COLORS["green"],
                                 size_hint_x=None, width=dp(104), align="left"))
    cost_fg = COLORS["dim"] if is_done else (COLORS["accent"] if st.pc >= decree["cost"] else COLORS["orange"])
    top.add_widget(LineLabel(f"{decree['cost']} ПК", size=10, bold=True, color=cost_fg,
                             size_hint_x=None, width=dp(42), align="right"))
    panel.add_widget(top)
    if decree.get("country"):
        panel.add_widget(LineLabel("НАЦИОНАЛЬНЫЙ УКАЗ", size=8, bold=True, color=COLORS["accent"]))

    panel.add_widget(WLabel(decree["title"], size=12.8, bold=True,
                            color=COLORS["text_soft"] if is_done else COLORS["text"]))
    panel.add_widget(WLabel(decree["description"], size=9.5,
                            color=COLORS["muted"] if is_done else COLORS["text_soft"]))
    panel.add_widget(build_effects(decree["effects"], st.gdp, decree.get("modifier"),
                                   size=9.8, columns=2))

    if is_done:
        btn = AutoBtn("✓  Указ уже издан", kind="secondary", size=9, min_width=120, height=36)
        btn.set_enabled(False)
        panel.add_widget(btn)
        note = "Действует до конца партии" if decree.get("modifier") else "Результат уже учтён в показателях"
        panel.add_widget(LineLabel(note, size=8.3, color=COLORS["dim"]))
    elif status == "available":
        btn = AutoBtn(f"Издать указ  ·  {decree['cost']} ПК",
                      on_press=lambda d=decree["id"]: screen.on_issue_decree(d),
                      kind=("primary" if recommended else "blue"),
                      size=9.5, bold=recommended, min_width=120, height=38)
        panel.add_widget(btn)
        note = ("Лучший выбор с учётом текущей ситуации" if recommended
                else "Указ вступит в силу немедленно")
        panel.add_widget(LineLabel(note, size=8.3,
                                   color=(COLORS["muted"] if recommended else COLORS["dim"])))
    else:
        btn = AutoBtn(f"Издать указ  ·  {decree['cost']} ПК", kind="secondary",
                      size=9, min_width=120, height=36)
        btn.set_enabled(False)
        panel.add_widget(btn)
        if status == "locked":
            note = f"Условие: {reason.lower()}" if reason else "Условия пока не выполнены"
            color = COLORS["orange"]
        else:
            note = reason
            color = COLORS["muted"]
        panel.add_widget(WLabel(note, size=8.5, bold=True, color=color))
    screen.box.add_widget(panel)


# ====================================================================== ЭКОНОМИКА
def render_economy(screen) -> None:
    st = screen.state
    box = screen.box
    box.add_widget(section_head("Экономика страны",
                                f"Прогноз роста, бюджет и качество жизни. {st.current_month_label}."))
    _economy_kpis(screen)
    _economy_chart(screen)
    _economy_fiscal(screen)
    _economy_indices(screen)


def _economy_kpis(screen) -> None:
    st = screen.state
    box = screen.box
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
    cols = 4 if getattr(screen, "kpi_cols", 2) >= 4 else 2
    grid = grid_container(cols, spacing=5)
    tiles = [info_tile(label, value, sub, value_color=color, value_size=12.5,
                       padding=(9, 6, 9, 7)) for label, value, color, sub in cards]
    add_grid_tiles(grid, tiles, cols)
    box.add_widget(grid)


def _economy_chart(screen) -> None:
    st = screen.state
    metric = screen.chart_metric if screen.chart_metric in CHART_INFO else "gdp"
    title, unit, color, digits = CHART_INFO[metric]
    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(10, 8, 10, 8), spacing=5)
    panel.add_widget(LineLabel("Динамика за каденцию", size=12, bold=True, color=COLORS["text"]))
    hist = st.history
    last_val = float(hist[-1].get(metric, 0.0))
    first_val = float(hist[0].get(metric, 0.0))
    delta = last_val - first_val
    delta_color = ((COLORS["green"] if delta >= 0 else COLORS["red"])
                   if metric != "inflation" else change_color(delta, invert=True))
    panel.add_widget(WLabel(
        f"{title}: {ru_number(last_val, digits)} {unit}  ({ru_number(delta, digits, True)})",
        size=9, bold=True, color=delta_color))

    selector = ChipRow(height=34, spacing=5, items=[
        AutoBtn(label, on_press=lambda k=key: screen.set_chart_metric(k),
                style=_chip_style(key == metric), size=8.8, bold=key == metric,
                min_width=48, height=31)
        for key, label in CHART_METRICS
    ])
    panel.add_widget(selector)
    panel.add_widget(ChartWidget([dict(row) for row in hist], metric=metric))
    screen.box.add_widget(panel)


def _live_tile(label: str, sub: str = "") -> Panel:
    return info_tile(label, "—", sub, value_color=COLORS["text"], sub_color=COLORS["dim"],
                     value_size=11.5, bg=COLORS["panel2"], border=COLORS["border"],
                     padding=(8, 6, 8, 6), sub_size=8)


def _economy_fiscal(screen) -> None:
    st = screen.state
    box = screen.box
    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(10, 8, 10, 10), spacing=6)

    head = hbox(spacing=6)
    head.add_widget(LineLabel("Бюджетный манёвр", size=12, bold=True, color=COLORS["text"]))
    head.add_widget(WLabel("", size=8.5, bold=True, color=COLORS["green"],
                           size_hint_x=1, halign="right"))
    # Бейдж доступности
    ok_now, why = st.can_change_fiscal()
    badge = "Доступен" if ok_now else "Недоступен"
    bcolor = COLORS["green"] if ok_now else COLORS["orange"]
    head.add_widget(LineLabel(badge, size=8.5, bold=True, color=bcolor,
                              size_hint_x=None, width=dp(84), align="right"))
    panel.add_widget(head)

    panel.add_widget(WLabel(
        f"Налоговая ставка и первичные расходы в % ВВП (без обслуживания долга). "
        f"Изменение стоит {FISCAL_PC_COST} ПК и доступно не чаще, чем раз в "
        f"{FISCAL_COOLDOWN} месяца. Новые ставки начинают действовать со следующего месяца.",
        size=8.8, color=COLORS["muted"]))

    cur_tax, cur_spend = st.tax_rate, st.spending_rate
    raw_tax = screen._eco_tax if getattr(screen, "_eco_tax", None) is not None else cur_tax
    raw_spend = screen._eco_spend if getattr(screen, "_eco_spend", None) is not None else cur_spend
    screen._eco_tax = min(MAX_TAX, max(MIN_TAX, round(float(raw_tax) * 2) / 2.0))
    screen._eco_spend = min(MAX_SPEND, max(MIN_SPEND, round(float(raw_spend) * 2) / 2.0))

    sliders = grid_container(2, spacing=8)

    tax_col = vbox(spacing=2)
    tax_lbl = WLabel("", size=10, bold=True, color=COLORS["text"])
    tax_col.add_widget(tax_lbl)
    tax_col.add_widget(WLabel("сколько государство собирает с экономики", size=8, color=COLORS["dim"]))
    tax_slider = Slider(min=MIN_TAX, max=MAX_TAX, step=0.5, value=screen._eco_tax,
                        size_hint_y=None, height=dp(36), cursor_size=(dp(24), dp(24)),
                        value_track=True, value_track_color=rgba(COLORS["accent"]),
                        value_track_width=dp(3))
    tax_col.add_widget(tax_slider)
    sliders.add_widget(tax_col)

    spend_col = vbox(spacing=2)
    spend_lbl = WLabel("", size=10, bold=True, color=COLORS["text"])
    spend_col.add_widget(spend_lbl)
    spend_col.add_widget(WLabel("первичные расходы бюджета", size=8, color=COLORS["dim"]))
    spend_slider = Slider(min=MIN_SPEND, max=MAX_SPEND, step=0.5, value=screen._eco_spend,
                          size_hint_y=None, height=dp(36), cursor_size=(dp(24), dp(24)),
                          value_track=True, value_track_color=rgba(COLORS["accent"]),
                          value_track_width=dp(3))
    spend_col.add_widget(spend_slider)
    sliders.add_widget(spend_col)
    panel.add_widget(sliders)

    # Предпросмотр параметров бюджета.
    preview = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=9,
                    padding=(8, 6, 8, 6), spacing=4)
    pgrid = grid_container(2, spacing=5)
    t_rev = _live_tile("Доходы", "в месяц")
    t_exp = _live_tile("Расходы", "первичные, в месяц")
    t_int = _live_tile("Обслуживание долга", "ставка —")
    t_bal = _live_tile("Баланс", "текущий курс")
    add_grid_tiles(pgrid, [t_rev, t_exp, t_int, t_bal], 2)
    preview.add_widget(pgrid)
    panel.add_widget(preview)

    fx_label = WLabel("", size=8.8, bold=True, color=COLORS["text_soft"])
    panel.add_widget(fx_label)

    base = st.budget_preview()
    actions = hbox(spacing=8)
    apply_btn = Btn(f"Применить манёвр · {FISCAL_PC_COST} ПК",
                    on_press=lambda *_: screen.on_apply_fiscal(
                        round(screen._eco_tax * 2) / 2.0, round(screen._eco_spend * 2) / 2.0),
                    kind="primary", size=9.3, bold=True, height=38, width=dp(172))
    actions.add_widget(apply_btn)
    actions.add_widget(Btn("Сбросить", on_press=lambda *_: _reset_fiscal(screen),
                           kind="secondary", size=9.3, height=38, width=dp(78)))
    panel.add_widget(actions)
    status_lbl = WLabel("", size=8.5, color=COLORS["muted"])
    panel.add_widget(status_lbl)

    def update(*_args):
        tax = min(MAX_TAX, max(MIN_TAX, round(float(tax_slider.value) * 2) / 2.0))
        spend = min(MAX_SPEND, max(MIN_SPEND, round(float(spend_slider.value) * 2) / 2.0))
        screen._eco_tax, screen._eco_spend = tax, spend
        changed = abs(tax - cur_tax) > 1e-9 or abs(spend - cur_spend) > 1e-9

        tax_lbl.set_text(f"Налоги: {ru_number(cur_tax, 1)}%  →  {ru_number(tax, 1)}%")
        tax_lbl.color = rgba(COLORS["accent"] if abs(tax - cur_tax) > 1e-9 else COLORS["text"])
        spend_lbl.set_text(f"Расходы: {ru_number(cur_spend, 1)}%  →  {ru_number(spend, 1)}% ВВП")
        spend_lbl.color = rgba(COLORS["accent"] if abs(spend - cur_spend) > 1e-9 else COLORS["text"])

        bp = st.budget_preview(tax, spend)
        d_balance = bp["balance"] - base["balance"]
        t_rev.value_label.set_text(fmt_money(bp["revenue"]))
        t_rev.value_label.color = rgba(COLORS["green"] if bp["revenue"] >= base["revenue"] else COLORS["red"])
        t_rev.sub_label.set_text("в месяц")
        t_exp.value_label.set_text(fmt_money(bp["expenses"]))
        t_exp.value_label.color = rgba(COLORS["green"] if bp["expenses"] <= base["expenses"] else COLORS["orange"])
        t_exp.sub_label.set_text("первичные, в месяц")
        t_int.value_label.set_text(fmt_money(bp["interest"]))
        t_int.value_label.color = rgba(COLORS["text_soft"])
        t_int.sub_label.set_text(f"ставка {fmt_pct(bp['interest_rate'], 1)}")
        t_bal.value_label.set_text(fmt_money(bp["balance"], signed=True))
        t_bal.value_label.color = rgba(COLORS["green"] if bp["balance"] >= 0 else COLORS["red"])
        t_bal.sub_label.set_text(
            f"{ru_number(d_balance, 2, True)} млрд $ к текущему" if changed else "текущий курс")

        effects = st.fiscal_preview_effects(tax, spend)
        if effects:
            parts = []
            for key, val in effects.items():
                q = effect_quality(key, float(val))
                mark = "▲" if q > 0 else ("▼" if q < 0 else "•")
                text = effect_amount_text(key, float(val), st.gdp)
                parts.append(f"{mark} {text}")
            fx_label.set_text("Сразу после манёвра:   " + "   ·   ".join(parts))
            fx_label.color = rgba(COLORS["text_soft"])
        else:
            fx_label.set_text("Ползунки стоят на текущих ставках. Сдвиньте их, чтобы увидеть эффект.")
            fx_label.color = rgba(COLORS["dim"])

        can_now, reason_now = st.can_change_fiscal()
        apply_btn.set_enabled(can_now and changed)
        if not can_now:
            status_lbl.set_text(reason_now)
            status_lbl.color = rgba(COLORS["orange"])
        elif not changed:
            status_lbl.set_text("Ставки не изменены")
            status_lbl.color = rgba(COLORS["dim"])
        else:
            status_lbl.set_text(f"Манёвр спишет {FISCAL_PC_COST} ПК. Одобрение и деловой климат "
                                f"отреагируют сразу.")
            status_lbl.color = rgba(COLORS["muted"])

    tax_slider.bind(value=update)
    spend_slider.bind(value=update)
    update()

    screen.box.add_widget(panel)


def _reset_fiscal(screen) -> None:
    screen._eco_tax = round(screen.state.tax_rate * 2) / 2.0
    screen._eco_spend = round(screen.state.spending_rate * 2) / 2.0
    screen.rerender_current(preserve_scroll=True)


def _economy_indices(screen) -> None:
    st = screen.state
    box = screen.box
    panel = card(bg=COLORS["panel"], border=COLORS["border"], padding=(10, 8, 10, 10), spacing=6)
    head = hbox(spacing=6)
    head.add_widget(LineLabel("Качество жизни и институты", size=12, bold=True, color=COLORS["text"]))
    head.add_widget(LineLabel("0–100 · влияют на оценку", size=8, color=COLORS["dim"],
                              size_hint_x=None, width=dp(132), align="right"))
    panel.add_widget(head)

    cols = 2 if getattr(screen, "kpi_cols", 2) < 4 else 3
    grid = grid_container(cols, spacing=5)
    for idx, key in enumerate(INDEX_KEYS):
        val = float(st.indices[key])
        start = float(st.country["indices"].get(key, val))
        delta = val - start
        color = (COLORS["green"] if val >= 70 else COLORS["accent"] if val >= 55
                 else COLORS["orange"] if val >= 40 else COLORS["red"])
        cell = Panel(bg=COLORS["panel2"], border=COLORS["border"], radius=9,
                     padding=(9, 6, 9, 7), spacing=3)
        top = hbox(spacing=4)
        top.add_widget(LineLabel(INDEX_LABELS[key], size=9, color=COLORS["text_soft"], size_hint_x=1))
        top.add_widget(LineLabel(ru_number(val, 1), size=11.5, bold=True, color=color,
                                 size_hint_x=None, width=dp(46), align="right"))
        cell.add_widget(top)
        cell.add_widget(Bar(value=val, color=color, bg=COLORS["panel2"], thickness=5,
                            animate=True))
        if abs(delta) < 0.05:
            delta_text = "без изменений"
            dcolor = COLORS["dim"]
        else:
            delta_text = f"{ru_number(delta, 1, True)} к старту ({ru_number(start, 0)})"
            dcolor = change_color(delta)
        cell.add_widget(WLabel(delta_text, size=8, color=dcolor))
        grid.add_widget(cell)
    rem = len(INDEX_KEYS) % cols
    if rem:
        from kivy.uix.widget import Widget
        for _ in range(cols - rem):
            grid.add_widget(Widget(size_hint_y=None, height=dp(1)))
    panel.add_widget(grid)
    screen.box.add_widget(panel)
