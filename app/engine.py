"""Игровой движок: экономика, документы, указы, помощница, сохранения."""

from __future__ import annotations

import copy
import json
import math
import random
from pathlib import Path
from typing import Any

from .countries import (
    FISCAL_COOLDOWN, FISCAL_PC_COST, PC_BASE_INCOME,
    START_PC, TOTAL_MONTHS, get_country,
)
from .decrees import DECREES_BY_ID, get_country_decrees
from .documents import DOCUMENT_TEMPLATES
from .geo import SECTOR_NAMES
from .utils import (
    INDEX_KEYS, clamp, describe_effects, describe_modifier,
    fmt_money, fmt_pct, month_label, ru_number, ru_plural,
)
from .warfare import (
    ARMY_BASE, ENEMY_SUPPORT_BASE, ORDER_LABELS, PEACE_BAD_EFFECTS, PEACE_BAD_LINE,
    PEACE_GOOD_EFFECTS, PEACE_GOOD_LINE, PEACE_PC, PEACE_STATUS_EFFECTS,
    RECRUIT_GDP_SHARE, RECRUIT_MONTHS, RECRUIT_PC, RESULT_LABELS, SECTOR_COUNT,
    WAR_DECLARE_EFFECTS, WAR_DECLARE_PC, WAR_DEFEAT_CONTROL, WAR_DEFEAT_EFFECTS,
    WAR_GROWTH_DRAG, WAR_SPEND_PCT, WAR_VICTORY_CONTROL, WAR_VICTORY_EFFECTS,
    enemy_army_total, plan_enemy_attacks, quality_factor, quality_from_security,
    redistribute_enemy, resolve_sector, split_enemy_army, support_factor,
)

SAVE_VERSION = 2
INBOX_SIZE = 3
MIN_TAX, MAX_TAX = 8.0, 60.0
MIN_SPEND, MAX_SPEND = 10.0, 70.0


class GameError(Exception):
    """Ошибка игрового действия (показывается игроку)."""


class GameState:
    def __init__(self, country_id: str, seed: int | None = None,
                 rng: random.Random | None = None) -> None:
        country = get_country(country_id)
        self.country_id = country_id
        self.country = country
        self.seed = int(seed if seed is not None else random.randrange(1, 2_000_000_000))
        self.rng = rng if rng is not None else random.Random(self.seed)

        self.turn = 1
        self.gdp = float(country["gdp"])
        self.real_gdp = float(country["gdp"])
        self.population = float(country["population"])
        self.growth_base = float(country["growth_base"])
        self.inflation = float(country["inflation"])
        self.unemployment = float(country["unemployment"])
        self.unemployment_struct = float(country["unemployment_struct"])
        self.tax_rate = float(country["tax_rate"])
        self.tax_base = float(country["tax_rate"])
        self.spending_rate = float(country["spending_rate"])
        self.spending_base = float(country["spending_rate"])
        self.debt_stock = self.gdp * float(country["debt"]) / 100.0
        self.treasury = float(country["treasury"])
        self.approval = float(country["approval"])
        self.stability = float(country["stability"])
        self.pc = float(START_PC)
        self.indices: dict[str, float] = {k: float(v) for k, v in country["indices"].items()}

        self.modifiers: list[dict] = []
        self.inbox: list[dict] = []
        self.decrees_done: list[str] = []
        self.doc_cooldowns: dict[str, int] = {}
        self.uid_counter = 0
        self.decisions_log: list[dict] = []
        self.last_fiscal_turn = -99
        self.army_reserve = int(ARMY_BASE.get(country_id, 10))
        self.recruits: list[dict] = []
        self.wars: list[dict] = []
        self.wars_finished: list[dict] = []
        self.low_approval_streak = 0
        self.last_real_growth = self.forecast_growth_real()
        self.last_balance = self.budget_preview()["balance"]
        self.game_over = False
        self.game_over_reason = ""
        self.outcome: dict | None = None
        self.last_report: dict | None = None
        self.history: list[dict] = [self._snapshot(0, "Старт")]
        self.inbox = self._generate_inbox(INBOX_SIZE)

    # ------------------------------------------------------------------ свойства
    @property
    def debt_ratio(self) -> float:
        return self.debt_stock / self.gdp * 100.0 if self.gdp > 0 else 0.0

    @property
    def gdp_per_capita(self) -> float:
        return self.gdp / self.population * 1000.0 if self.population > 0 else 0.0

    @property
    def initial_gdp_per_capita(self) -> float:
        c = self.country
        return float(c["gdp"]) / float(c["population"]) * 1000.0

    @property
    def quality_index(self) -> float:
        return sum(self.indices[k] for k in INDEX_KEYS) / len(INDEX_KEYS)

    @property
    def current_month_label(self) -> str:
        return month_label(self.turn)

    @property
    def months_left(self) -> int:
        return max(0, TOTAL_MONTHS - self.turn + 1)

    def real_growth_total_pct(self) -> float:
        return (self.real_gdp / float(self.country["gdp"]) - 1.0) * 100.0

    def _snapshot(self, turn: int, label: str) -> dict:
        return {
            "turn": turn, "label": label, "gdp": round(self.gdp, 4), "gdp_pc": round(self.gdp_per_capita, 2),
            "approval": round(self.approval, 3), "stability": round(self.stability, 3),
            "inflation": round(self.inflation, 3), "unemployment": round(self.unemployment, 3),
            "debt": round(self.debt_ratio, 3), "deficit": round(self.spending_rate - self.tax_rate, 3),
            "treasury": round(self.treasury, 3), "quality": round(self.quality_index, 3),
            "real_gdp": round(self.real_gdp, 4), "pc": round(self.pc, 2),
        }

    def _next_uid(self) -> int:
        self.uid_counter += 1
        return self.uid_counter

    # ------------------------------------------------------------------ экономика
    def forecast_growth_real(self) -> float:
        """Прогноз реального роста ВВП на год вперёд (в %)."""
        g = self.growth_base
        ind = self.indices
        g += 0.015 * (ind["business"] - 50)
        g += 0.010 * (ind["infrastructure"] - 50)
        g += 0.008 * (ind["education"] - 50)
        g += 0.020 * (self.stability - 50)
        g -= 0.025 * (self.tax_rate - self.tax_base)
        g += 0.012 * (self.spending_rate - self.spending_base)
        deficit = self.spending_rate - self.tax_rate
        if deficit > 6.0:
            g -= 0.05 * (deficit - 6.0)
        for mod in self.modifiers:
            g += float(mod.get("per_month", {}).get("growth", 0.0))
        g -= WAR_GROWTH_DRAG * len(self.wars)
        return clamp(g, -10.0, 12.0)

    def interest_rate(self) -> float:
        rate = 2.5 + 0.10 * (self.inflation - 2.0) + 0.01 * max(0.0, self.debt_ratio - 60.0)
        return clamp(rate, 1.5, 18.0)

    def budget_preview(self, tax_rate: float | None = None, spending_rate: float | None = None) -> dict:
        tax = self.tax_rate if tax_rate is None else float(tax_rate)
        spend = self.spending_rate if spending_rate is None else float(spending_rate)
        revenue = self.gdp * tax / 100.0 / 12.0
        war_spend = self.gdp * WAR_SPEND_PCT * len(self.wars) / 100.0 / 12.0
        expenses = self.gdp * spend / 100.0 / 12.0 + war_spend
        rate = self.interest_rate()
        interest = self.debt_stock * rate / 100.0 / 12.0
        balance = revenue - expenses - interest
        deficit_pct = (expenses + interest - revenue) / self.gdp * 12.0 * 100.0 if self.gdp > 0 else 0.0
        return {
            "revenue": revenue, "expenses": expenses, "interest": interest, "balance": balance,
            "deficit_pct": deficit_pct, "interest_rate": rate,
            "debt_service_pct": interest * 12.0 / self.gdp * 100.0,
            "war_spend": war_spend,
        }

    def pc_income(self) -> float:
        income = PC_BASE_INCOME + (self.approval - 50.0) * 0.04 + (self.stability - 50.0) * 0.03
        for mod in self.modifiers:
            income += float(mod.get("per_month", {}).get("pc", 0.0))
        return clamp(income, 3.0, 20.0)

    def can_change_fiscal(self) -> tuple[bool, str]:
        wait = FISCAL_COOLDOWN - (self.turn - self.last_fiscal_turn)
        if wait > 0:
            return False, f"Бюджетный манёвр будет доступен через {wait} мес."
        if self.pc < FISCAL_PC_COST:
            return False, f"Нужно {FISCAL_PC_COST} ПК"
        return True, ""

    def fiscal_preview_effects(self, new_tax: float, new_spend: float) -> dict:
        new_tax = clamp(float(new_tax), MIN_TAX, MAX_TAX)
        new_spend = clamp(float(new_spend), MIN_SPEND, MAX_SPEND)
        d_tax = new_tax - self.tax_rate
        d_spend = new_spend - self.spending_rate
        if abs(d_tax) < 1e-9 and abs(d_spend) < 1e-9:
            return {}
        return {
            "approval": -0.55 * d_tax + 0.35 * d_spend,
            "stability": -0.10 * d_tax + 0.08 * d_spend,
            "business": -0.35 * d_tax + 0.15 * d_spend,
            "pc": -FISCAL_PC_COST,
        }

    def apply_fiscal_policy(self, new_tax: float, new_spend: float) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        new_tax = round(clamp(float(new_tax), MIN_TAX, MAX_TAX) * 2) / 2.0
        new_spend = round(clamp(float(new_spend), MIN_SPEND, MAX_SPEND) * 2) / 2.0
        if abs(new_tax - self.tax_rate) < 1e-9 and abs(new_spend - self.spending_rate) < 1e-9:
            raise GameError("Ставки не изменились. Передвиньте ползунки.")
        ok, reason = self.can_change_fiscal()
        if not ok:
            raise GameError(reason)
        effects = self.fiscal_preview_effects(new_tax, new_spend)
        old_tax, old_spend = self.tax_rate, self.spending_rate
        self.pc = max(0.0, self.pc - FISCAL_PC_COST)
        self.tax_rate, self.spending_rate = new_tax, new_spend
        self.apply_effects({"approval": effects["approval"], "stability": effects["stability"],
                            "business": effects["business"]})
        self.last_fiscal_turn = self.turn
        text = (f"Налоги: {ru_number(old_tax, 1)}% → {ru_number(new_tax, 1)}%, "
                f"расходы: {ru_number(old_spend, 1)}% → {ru_number(new_spend, 1)}% ВВП.")
        entry = {
            "turn": self.turn, "month": month_label(self.turn), "kind": "fiscal",
            "title": "Бюджетный манёвр", "choice": text,
            "result": "Новые параметры бюджета вступят в силу со следующего месяца.",
        }
        self.decisions_log.append(entry)
        return entry

    # ------------------------------------------------------------------ эффекты
    def apply_effects(self, effects: dict[str, Any], source: str = "") -> None:
        if not effects:
            return
        for key, raw in effects.items():
            value = float(raw)
            if key == "treasury_pct":
                self._change_treasury(self.gdp * value / 100.0)
            elif key == "debt_pp":
                self.debt_stock = max(0.0, self.debt_stock + self.gdp * value / 100.0)
            elif key == "approval":
                if value > 0 and self.approval > 50.0:
                    value *= clamp((100.0 - self.approval) / 50.0, 0.15, 1.0)
                self.approval = clamp(self.approval + value, 0.0, 100.0)
            elif key == "stability":
                if value > 0 and self.stability > 50.0:
                    value *= clamp((100.0 - self.stability) / 50.0, 0.15, 1.0)
                self.stability = clamp(self.stability + value, 0.0, 100.0)
            elif key == "pc":
                self.pc = max(0.0, self.pc + value)
            elif key == "inflation":
                self.inflation = clamp(self.inflation + value, -2.0, 300.0)
            elif key == "unemployment":
                self.unemployment = clamp(self.unemployment + value, 0.5, 45.0)
            elif key == "growth_base":
                self.growth_base = clamp(self.growth_base + value, -3.0, 10.0)
            elif key == "tax_rate":
                self.tax_rate = clamp(self.tax_rate + value, MIN_TAX, MAX_TAX)
            elif key == "spending_rate":
                self.spending_rate = clamp(self.spending_rate + value, MIN_SPEND, MAX_SPEND)
            elif key in self.indices:
                self.indices[key] = clamp(self.indices[key] + value, 0.0, 100.0)

    def _change_treasury(self, amount: float) -> float:
        """Меняет казну; при нехватке денег автоматически занимает. Возвращает объём займа."""
        borrowed = 0.0
        self.treasury += amount
        if self.treasury < 0.0:
            borrowed = -self.treasury
            self.debt_stock += borrowed
            self.treasury = 0.0
        return borrowed

    def _add_modifier(self, modifier: dict | None, mid: str | None = None) -> None:
        if not modifier:
            return
        per = {k: float(v) for k, v in modifier.get("per_month", {}).items() if abs(float(v)) > 1e-12}
        months = int(modifier.get("months", 0))
        if months <= 0 or not per:
            return
        mid = mid or f"mod_{self._next_uid()}"
        for mod in self.modifiers:
            if mod["id"] == mid:
                mod["months"] = max(int(mod["months"]), months)
                mod["per_month"] = per
                mod["label"] = modifier.get("label", mod.get("label", "Эффект"))
                return
        self.modifiers.append({
            "id": mid, "label": modifier.get("label", "Эффект"),
            "months": months, "per_month": per,
        })

    # ------------------------------------------------------------------ оценка и советы
    def _metric_weights(self) -> dict[str, float]:
        w: dict[str, float] = {}
        w["approval"] = 0.50 + (0.25 if self.approval < 35 else 0.0) + (0.12 if self.turn >= 41 else 0.0)
        w["stability"] = 0.55 + (0.25 if self.stability < 48 else 0.0)
        w["growth_base"] = 9.0
        w["inflation"] = -(0.75 if self.inflation > 6 else 0.35) - (0.35 if self.inflation > 14 else 0.0)
        w["unemployment"] = -(0.55 + (0.25 if self.unemployment > 8 else 0.0))
        w["treasury_pct"] = 0.75 + (0.15 if self.debt_ratio > 100 else 0.0)
        w["debt_pp"] = -(0.50 + (0.35 if self.debt_ratio > 110 else 0.0) + (0.30 if self.debt_ratio > 170 else 0.0))
        w["pc"] = 0.22
        w["spending_rate"] = -(0.50 + (0.15 if self.debt_ratio > 100 else 0.0))
        w["tax_rate"] = -(0.45 + (0.15 if self.debt_ratio > 100 else 0.0))
        idx = {"healthcare": 0.11, "education": 0.10, "infrastructure": 0.12,
               "ecology": 0.08, "security": 0.10, "business": 0.13}
        for k, base in idx.items():
            w[k] = base + (0.04 if self.indices[k] < 45 else 0.0)
        return w

    def _score_breakdown(self, effects: dict | None, modifier: dict | None = None) -> tuple[float, list[tuple[str, float]]]:
        weights = self._metric_weights()
        total = 0.0
        items: list[tuple[str, float]] = []
        for key, raw in (effects or {}).items():
            contribution = float(raw) * weights.get(key, 0.0)
            total += contribution
            items.append((key, contribution))
        if modifier:
            months = float(modifier.get("months", 0))
            for key, raw in modifier.get("per_month", {}).items():
                wkey = "growth_base" if key == "growth" else key
                total += float(raw) * months * weights.get(wkey, 0.0) * 0.35
        return total, items

    def _score_effects(self, effects: dict | None, modifier: dict | None = None) -> float:
        return self._score_breakdown(effects, modifier)[0]

    def _advise_doc(self, doc: dict) -> dict:
        scored = []
        for idx, opt in enumerate(doc["options"]):
            scored.append((self._score_effects(opt["effects"], opt.get("modifier")), idx))
        scored.sort(key=lambda x: x[0], reverse=True)
        best_score, best_idx = scored[0]
        uncertain = len(scored) > 1 and (best_score - scored[1][0]) < 0.35
        return {"index": best_idx, "uncertain": bool(uncertain), "score": round(best_score, 3)}

    def doc_advice(self, doc: dict) -> dict:
        adv = doc.get("advice")
        if not isinstance(adv, dict) or "index" not in adv:
            adv = self._advise_doc(doc)
            doc["advice"] = adv
        if not (0 <= int(adv["index"]) < len(doc["options"])):
            adv = self._advise_doc(doc)
            doc["advice"] = adv
        return adv

    def _advice_gap(self, doc: dict) -> float:
        scores = [self._score_effects(o["effects"], o.get("modifier")) for o in doc["options"]]
        scores.sort(reverse=True)
        return scores[0] - scores[1] if len(scores) > 1 else abs(scores[0]) + 1.0

    def decrees_catalog(self) -> list[dict]:
        """Каталог указов для страны игрока: общие плюс национальные."""
        return get_country_decrees(self.country_id)

    def ranked_decrees(self, affordable: bool = True) -> list[tuple[float, dict]]:
        ranked: list[tuple[float, dict]] = []
        for decree in self.decrees_catalog():
            if decree["id"] in self.decrees_done:
                continue
            req = decree.get("requires")
            if req is not None and not req(self):
                continue
            if affordable and self.pc < decree["cost"]:
                continue
            score = self._score_effects(decree["effects"], decree.get("modifier")) - 0.10 * decree["cost"]
            ranked.append((score, decree))
        ranked.sort(key=lambda x: x[0], reverse=True)
        return ranked

    def best_decree(self) -> dict | None:
        for score, decree in self.ranked_decrees(affordable=True):
            if score > 0:
                return decree
        return None

    # ------------------------------------------------------------------ помощница
    def _short(self, text: str, limit: int = 40) -> str:
        return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"

    def advisor_brief(self, topic: str = "auto") -> str:
        if self.game_over and self.outcome:
            return self.outcome.get("advisor", "Партия завершена.")
        if topic == "auto":
            topic = "docs" if self.inbox else "economy"
        if topic == "docs":
            return self._advice_docs()
        if topic == "decrees":
            return self._advice_decrees()
        if topic == "mood":
            return self._advice_mood()
        if topic == "war":
            return self._advice_war()
        return self._advice_economy()

    def _advice_docs(self) -> str:
        if not self.inbox:
            best = self.best_decree()
            tail = f" Если есть свободный ПК, обратите внимание на указ «{best['title']}»." if best else ""
            return ("Шеф, все документы на сегодня разобраны. Можно завершить месяц или издать указ." + tail)
        lines = ["Шеф, на столе бумаги. Я бы поступила так:"]
        for doc in self.inbox:
            adv = self.doc_advice(doc)
            label = doc["options"][adv["index"]]["label"]
            mark = " (спорно)" if adv.get("uncertain") else ""
            lines.append(f"• «{self._short(doc['title'], 34)}» — {label}{mark}")
        key_doc = max(self.inbox, key=self._advice_gap)
        adv = self.doc_advice(key_doc)
        opt = key_doc["options"][adv["index"]]
        effects = opt["effects"]
        parts = describe_effects(effects, self.gdp, limit=2)
        if not parts and opt.get("modifier"):
            parts = [describe_modifier(opt["modifier"], self.gdp)]
        reason = f" Главное сейчас — «{self._short(key_doc['title'], 38)}»: {', '.join(parts).lower()}." if parts else ""
        return "\n".join(lines) + reason

    def _advice_decrees(self) -> str:
        ranked = [(s, d) for s, d in self.ranked_decrees(affordable=True) if s > 0]
        if not ranked:
            all_ranked = self.ranked_decrees(affordable=False)
            if not all_ranked:
                return ("Шеф, все указы из каталога уже изданы. Сосредоточимся на документах и бюджете.")
            cost = min(d["cost"] for _, d in all_ranked)
            return (f"Шеф, на полезные указы не хватает политического капитала. "
                    f"Сейчас у нас {int(self.pc)} ПК, а ближайший стоящий указ стоит {cost} ПК. "
                    f"Каждый месяц приходит около {int(self.pc_income())} ПК — подождём или поднимем рейтинг.")
        lines = ["Шеф, вот что я советую издать в первую очередь:"]
        for score, decree in ranked[:3]:
            desc = ", ".join(describe_effects(decree["effects"], self.gdp, limit=2)).lower()
            if decree.get("modifier") and len(lines) <= 3:
                desc += "; " + describe_modifier(decree["modifier"], self.gdp).lower()
            lines.append(f"• «{decree['title']}» — {decree['cost']} ПК: {desc}")
        lines.append(f"Сейчас у нас {int(self.pc)} ПК и +{int(round(self.pc_income()))} ПК в месяц.")
        return "\n".join(lines)

    def _advice_economy(self) -> str:
        tips: list[str] = []
        if self.inflation > 12:
            tips.append(f"Инфляция {fmt_pct(self.inflation)} — главный риск. Поддержите независимость Центробанка и избегайте стимулирования спроса.")
        elif self.inflation > 5:
            tips.append(f"Инфляция {fmt_pct(self.inflation)} выше комфортной. Сдержите расходы и не печатайте деньги.")
        if self.approval < 38:
            tips.append(f"Одобрение всего {fmt_pct(self.approval, 0)}. Срочно нужны популярные меры: соцпакет, жильё или поддержка бюджета.")
        if self.stability < 48:
            tips.append(f"Стабильность {fmt_pct(self.stability, 0)} — общество на нервах. Помогут резервы, порядок или переговоры.")
        if self.debt_ratio > 110:
            tips.append(f"Долг {fmt_pct(self.debt_ratio, 0)} ВВП. Стоит притормозить новые заимствования или найти доходы.")
        elif self.debt_ratio > 70:
            tips.append(f"Долг {fmt_pct(self.debt_ratio, 0)} ВВП — терпимо, но следите за дефицитом.")
        if self.unemployment > 7:
            tips.append(f"Безработица {fmt_pct(self.unemployment)}. Инвестиции в инфраструктуру и малый бизнес дадут рабочие места.")
        forecast = self.forecast_growth_real()
        if forecast < 1.5:
            tips.append(f"Прогноз роста всего {fmt_pct(forecast)}. Нужны инвестиции и дерегулирование.")
        budget = self.budget_preview()
        if budget["deficit_pct"] > 5:
            tips.append(f"Дефицит бюджета {fmt_pct(budget['deficit_pct'])} ВВП — высоковат. Манёвр ползунками в разделе «Экономика».")
        if not tips:
            tips.append(f"Экономика в тонусе: рост {fmt_pct(forecast)}, инфляция {fmt_pct(self.inflation)}. Можно копить резервы или вкладываться в развитие.")
        best = self.best_decree()
        if best:
            tips.append(f"Из указов сейчас советую «{best['title']}» ({best['cost']} ПК).")
        return "Шеф, коротко по экономике:\n" + "\n".join("• " + t for t in tips[:5])

    def _advice_mood(self) -> str:
        if self.approval >= 60 and self.stability >= 65:
            mood = "Общество довольно и спокойно. Можно использовать кредит доверия для смелых реформ."
        elif self.approval >= 45 and self.stability >= 50:
            mood = "Настроение ровное: поддержка есть, но эйфории нет. Держите темп."
        elif self.approval < 35 or self.stability < 45:
            mood = "Общество на взводе. Каждое непопулярное решение сейчас бьёт вдвойне."
        else:
            mood = "Настроение неоднозначное: часть избирателей разочарована, часть ещё с нами."
        lines = [f"Одобрение {fmt_pct(self.approval, 0)}, стабильность {fmt_pct(self.stability, 0)}.", mood]
        if self.inflation > 8:
            lines.append(f"Людей злит рост цен: инфляция {fmt_pct(self.inflation)}.")
        if self.unemployment > 7:
            lines.append(f"Безработица {fmt_pct(self.unemployment)} тревожит работающих.")
        if self.quality_index < 52:
            lines.append("Качество жизни — слабое место: без больниц, школ и инфраструктуры рейтинг не удержать.")
        active = len(self.modifiers)
        if active:
            lines.append(f"Сейчас действует {active} долгосрочных программ; следите, когда они закончатся.")
        return "\n".join(lines[:6])

    def _advice_war(self) -> str:
        if self.wars:
            lines = ["Шеф, сводка с фронтов:"]
            for war in self.wars:
                enemy = get_country(war["enemy_id"])
                avg = self.war_sector_avg(war)
                ours, theirs = self.war_sector_totals(war)
                lines.append(
                    f"• {enemy['name']}: контроль {ru_number(avg, 0)}%, наши {ours} / противник {theirs}, "
                    f"поддержка войны {ru_number(war.get('support', 50.0), 0)}%."
                )
                best_idx = max(range(len(war["sectors"])),
                               key=lambda i: int(war["sectors"][i]["player"])
                               - int(war["sectors"][i]["enemy"]))
                sec = war["sectors"][best_idx]
                if int(sec["player"]) > int(sec["enemy"]) and sec.get("order") != "attack":
                    lines.append(f"  На секторе «{SECTOR_NAMES[best_idx]}» у нас перевес — переведите приказ в наступление.")
                elif int(sec["player"]) == 0:
                    lines.append(f"  Сектор «{SECTOR_NAMES[best_idx]}» без войск — перебросьте туда дивизии из резерва.")
                if avg >= PEACE_GOOD_LINE and self.pc >= PEACE_PC:
                    lines.append(f"  Можно предложить почётный мир за {PEACE_PC} ПК.")
                elif avg <= PEACE_BAD_LINE:
                    lines.append("  Дела плохи: срочно усильте фронт или договаривайтесь о мире, пока условия не стали хуже.")
            if self.army_reserve > 0:
                lines.append(
                    f"В резерве {self.army_reserve} "
                    f"{ru_plural(self.army_reserve, 'дивизия', 'дивизии', 'дивизий')} — их можно перебросить на фронт."
                )
            return "\n".join(lines[:7])
        if self.army_reserve < 3:
            return ("Шеф, сейчас мы ни с кем не воюем, но армия почти пуста. "
                    f"Наймите дивизии на вкладке «Карта мира» ({RECRUIT_PC} ПК за дивизию), чтобы иметь запас прочности.")
        return ("Шеф, сейчас мы ни с кем не воюем. На вкладке «Карта мира» выберите страну и при необходимости "
                f"объявите войну ({WAR_DECLARE_PC} ПК), но помните: война бьёт по бюджету, росту и рейтингу. "
                f"В резерве {self.army_reserve} {ru_plural(self.army_reserve, 'дивизия', 'дивизии', 'дивизий')}.")

    # ------------------------------------------------------------------ документы
    def _eligible_docs(self, include_cooldown: bool = False) -> list[dict]:
        result = []
        for tpl in DOCUMENT_TEMPLATES:
            cond = tpl.get("cond")
            if cond is not None:
                try:
                    if not cond(self):
                        continue
                except Exception:
                    continue
            if not include_cooldown and self.doc_cooldowns.get(tpl["id"], 0) > self.turn:
                continue
            result.append(tpl)
        return result

    def _doc_weight(self, tpl: dict) -> float:
        weight = tpl.get("weight", 1.0)
        if callable(weight):
            try:
                weight = weight(self)
            except Exception:
                weight = 1.0
        return max(0.01, float(weight))

    def _generate_inbox(self, count: int = INBOX_SIZE) -> list[dict]:
        fresh = self._eligible_docs(include_cooldown=False)
        extra = [t for t in self._eligible_docs(include_cooldown=True) if t not in fresh]
        pool = list(fresh)
        if len(pool) < count:
            pool.extend(extra)
        chosen: list[dict] = []
        crisis_taken = False
        while pool and len(chosen) < count:
            weighted: list[tuple[dict, float]] = []
            for tpl in pool:
                if crisis_taken and tpl.get("crisis"):
                    continue
                w = self._doc_weight(tpl)
                if any(c["type"] == tpl["type"] for c in chosen):
                    w *= 0.55
                if tpl in extra and tpl not in fresh:
                    w *= 0.5
                weighted.append((tpl, w))
            if not weighted:
                break
            total = sum(w for _, w in weighted)
            roll = self.rng.random() * total
            acc = 0.0
            picked = weighted[-1][0]
            for tpl, w in weighted:
                acc += w
                if roll <= acc:
                    picked = tpl
                    break
            chosen.append(picked)
            pool.remove(picked)
            extra = [t for t in extra if t is not picked]
            if picked.get("crisis"):
                crisis_taken = True
        docs: list[dict] = []
        for tpl in chosen:
            doc = self._instantiate_doc(tpl)
            docs.append(doc)
            self.doc_cooldowns[tpl["id"]] = self.turn + int(tpl.get("cooldown", 8))
        return docs

    def _instantiate_doc(self, tpl: dict) -> dict:
        options = []
        for opt in tpl["options"]:
            raw_eff = opt["effects"]
            eff = raw_eff(self) if callable(raw_eff) else dict(raw_eff)
            raw_mod = opt.get("modifier")
            mod = raw_mod(self) if callable(raw_mod) else (copy.deepcopy(raw_mod) if raw_mod else None)
            options.append({
                "label": opt["label"], "effects": {k: float(v) for k, v in eff.items()},
                "modifier": mod, "result": opt["result"],
            })
        text = tpl["text"](self) if callable(tpl["text"]) else tpl["text"]
        doc = {
            "uid": self._next_uid(), "template_id": tpl["id"], "type": tpl["type"],
            "title": tpl["title"], "text": text, "options": options,
        }
        doc["advice"] = self._advise_doc(doc)
        return doc

    def choose_document(self, uid: int, option_index: int) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        doc = next((d for d in self.inbox if int(d["uid"]) == int(uid)), None)
        if doc is None:
            raise GameError("Этот документ уже не на столе.")
        if not (0 <= int(option_index) < len(doc["options"])):
            raise GameError("Неверный вариант решения.")
        option = doc["options"][int(option_index)]
        self.inbox = [d for d in self.inbox if int(d["uid"]) != int(uid)]
        self.apply_effects(option["effects"], source=doc["title"])
        if option.get("modifier"):
            self._add_modifier(option["modifier"], mid=f"doc_{doc['template_id']}_{uid}")
        entry = {
            "turn": self.turn, "month": month_label(self.turn), "kind": "doc",
            "template_id": doc["template_id"], "title": doc["title"],
            "choice": option["label"], "result": option["result"],
        }
        self.decisions_log.append(entry)
        return entry

    # ------------------------------------------------------------------ указы
    def decree_status(self, decree: dict) -> tuple[str, str]:
        if decree["id"] in self.decrees_done:
            return "done", "Указ уже издан"
        req = decree.get("requires")
        if req is not None and not req(self):
            return "locked", decree.get("req_text") or "Условия не выполнены"
        if self.pc + 1e-9 < decree["cost"]:
            return "no_pc", f"Не хватает {int(math.ceil(decree['cost'] - self.pc))} ПК"
        return "available", ""

    def issue_decree(self, decree_id: str) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        decree = DECREES_BY_ID.get(decree_id)
        if decree is None or decree.get("country") not in (None, self.country_id):
            raise GameError("Такого указа нет в каталоге вашей страны.")
        status, reason = self.decree_status(decree)
        if status != "available":
            raise GameError(reason)
        self.pc = max(0.0, self.pc - decree["cost"])
        self.decrees_done.append(decree_id)
        self.apply_effects(decree["effects"], source=decree["title"])
        if decree.get("modifier"):
            self._add_modifier(decree["modifier"], mid=f"decree_{decree_id}")
        entry = {
            "turn": self.turn, "month": month_label(self.turn), "kind": "decree",
            "title": f"Указ «{decree['title']}»", "choice": f"Издан за {decree['cost']} ПК",
            "result": "Указ вступил в силу немедленно.",
        }
        self.decisions_log.append(entry)
        return entry

    # ------------------------------------------------------------------ армия и войны
    def army_quality(self) -> float:
        return quality_from_security(self.indices.get("security", 50.0))

    def army_total(self) -> int:
        deployed = sum(int(sec.get("player", 0)) for war in self.wars for sec in war["sectors"])
        return int(self.army_reserve) + deployed

    def division_cost(self) -> float:
        return self.gdp * RECRUIT_GDP_SHARE

    def war_with(self, country_id: str) -> dict | None:
        for war in self.wars:
            if war["enemy_id"] == country_id:
                return war
        return None

    def war_by_id(self, war_id) -> dict | None:
        for war in self.wars:
            if int(war["id"]) == int(war_id):
                return war
        return None

    def _require_war(self, war_id) -> dict:
        war = self.war_by_id(war_id)
        if war is None:
            raise GameError("Эта война уже завершена.")
        return war

    def war_sector_avg(self, war: dict) -> float:
        sectors = war["sectors"]
        return sum(float(sec["control"]) for sec in sectors) / max(1, len(sectors))

    def war_sector_totals(self, war: dict) -> tuple[int, int]:
        ours = sum(int(sec.get("player", 0)) for sec in war["sectors"])
        theirs = sum(int(sec.get("enemy", 0)) for sec in war["sectors"])
        return ours, theirs

    def war_peace_result(self, war: dict) -> str:
        avg = self.war_sector_avg(war)
        if avg >= PEACE_GOOD_LINE:
            return "peace_good"
        if avg <= PEACE_BAD_LINE:
            return "peace_bad"
        return "peace_status"

    def declare_war(self, enemy_id: str) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        if enemy_id == self.country_id:
            raise GameError("Нельзя объявить войну самому себе.")
        enemy = get_country(enemy_id)
        if self.war_with(enemy_id) is not None:
            raise GameError(f"Вы уже воюете с {enemy['name']}.")
        if self.pc + 1e-9 < WAR_DECLARE_PC:
            raise GameError(f"Для объявления войны нужно {WAR_DECLARE_PC} ПК.")
        self.pc = max(0.0, self.pc - WAR_DECLARE_PC)
        total = enemy_army_total(enemy_id, self.rng)
        parts = split_enemy_army(total, self.rng)
        sectors = [
            {"player": 0, "enemy": int(parts[i]), "control": 50.0, "order": "defend"}
            for i in range(SECTOR_COUNT)
        ]
        war = {
            "id": self._next_uid(), "enemy_id": enemy_id, "started_turn": self.turn,
            "months": 0, "support": clamp(self.approval * 0.5 + 25.0, 25.0, 70.0),
            "sectors": sectors,
        }
        self.wars.append(war)
        self.apply_effects(WAR_DECLARE_EFFECTS, source=f"Война с {enemy['name']}")
        text = (f"Война объявлена: {enemy['name']}. Противник выставил {total} "
                f"{ru_plural(total, 'дивизию', 'дивизии', 'дивизий')} на трёх секторах фронта.")
        entry = {
            "turn": self.turn, "month": month_label(self.turn), "kind": "war",
            "title": f"Объявление войны ({enemy['name']})",
            "choice": f"Война объявлена за {WAR_DECLARE_PC} ПК", "result": text,
        }
        self.decisions_log.append(entry)
        return entry

    def set_sector_order(self, war_id, sector_idx: int, order: str) -> None:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        if order not in ORDER_LABELS:
            raise GameError("Неизвестный приказ войскам.")
        war = self._require_war(war_id)
        idx = int(sector_idx)
        if not (0 <= idx < len(war["sectors"])):
            raise GameError("Неверный сектор фронта.")
        war["sectors"][idx]["order"] = order

    def transfer_division(self, war_id, src: int, dst: int) -> None:
        """Перебрасывает одну дивизию: -1 — резерв, 0..2 — секторы фронта."""
        if self.game_over:
            raise GameError("Партия уже завершена.")
        war = self._require_war(war_id)
        src, dst = int(src), int(dst)
        if src == dst:
            raise GameError("Дивизия уже находится в этом месте.")
        sectors = war["sectors"]
        for idx in (src, dst):
            if idx != -1 and not (0 <= idx < len(sectors)):
                raise GameError("Неверный сектор фронта.")
        if src == -1:
            if self.army_reserve <= 0:
                raise GameError("В резерве нет свободных дивизий.")
            self.army_reserve -= 1
        else:
            sec = sectors[src]
            if int(sec.get("player", 0)) <= 0:
                raise GameError("В этом секторе нет ваших дивизий.")
            sec["player"] = int(sec["player"]) - 1
        if dst == -1:
            self.army_reserve += 1
        else:
            sectors[dst]["player"] = int(sectors[dst].get("player", 0)) + 1

    def recruit_division(self) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        if self.pc + 1e-9 < RECRUIT_PC:
            raise GameError(f"Для найма дивизии нужно {RECRUIT_PC} ПК.")
        cost = self.division_cost()
        self.pc = max(0.0, self.pc - RECRUIT_PC)
        borrowed = self._change_treasury(-cost)
        ready_turn = self.turn + RECRUIT_MONTHS - 1
        self.recruits.append({"ready_turn": int(ready_turn)})
        return {"cost": cost, "borrowed": borrowed, "ready_turn": ready_turn}

    def _finish_war(self, war: dict, result: str, turn: int) -> dict:
        enemy = get_country(war["enemy_id"])
        label = RESULT_LABELS.get(result, result)
        effects = {
            "victory": WAR_VICTORY_EFFECTS,
            "defeat": WAR_DEFEAT_EFFECTS,
            "peace_good": PEACE_GOOD_EFFECTS,
            "peace_bad": PEACE_BAD_EFFECTS,
            "peace_status": PEACE_STATUS_EFFECTS,
        }.get(result, {})
        for sec in war["sectors"]:
            self.army_reserve += int(sec.get("player", 0))
            sec["player"] = 0
        if effects:
            self.apply_effects(effects, source=f"Война с {enemy['name']}")
        record = {
            "enemy_id": war["enemy_id"], "enemy_name": enemy["name"], "result": result,
            "result_label": label, "started_turn": int(war.get("started_turn", turn)),
            "ended_turn": int(turn), "months": int(war.get("months", 0)),
        }
        self.wars_finished.append(record)
        self.wars = [w for w in self.wars if w is not war]
        months = record["months"]
        months_text = f"{months} {ru_plural(months, 'месяц', 'месяца', 'месяцев')}"
        if result == "victory":
            result_text = (f"Война с {enemy['name']} завершена победой за {months_text}! "
                           "Противник капитулировал, уцелевшие дивизии вернулись в резерв.")
        elif result == "defeat":
            result_text = (f"Война с {enemy['name']} проиграна за {months_text}. "
                           "Армия отведена в резерв, страна платит по счетам.")
        elif result == "peace_good":
            result_text = f"С {enemy['name']} заключён почётный мир на выгодных для нас условиях."
        elif result == "peace_bad":
            result_text = f"С {enemy['name']} подписан мир на условиях противника — придётся уступить."
        else:
            result_text = (f"С {enemy['name']} заключено перемирие: "
                           "никто не добился решающего перевеса.")
        entry = {
            "turn": int(turn), "month": month_label(turn), "kind": "war",
            "title": f"Война с {enemy['name']}: {label}", "choice": f"Итог: {label}",
            "result": result_text, "war_result": result, "enemy_id": enemy["id"],
        }
        self.decisions_log.append(entry)
        return entry

    def offer_peace(self, war_id) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        war = self._require_war(war_id)
        if self.pc + 1e-9 < PEACE_PC:
            raise GameError(f"На мирные переговоры нужно {PEACE_PC} ПК.")
        self.pc = max(0.0, self.pc - PEACE_PC)
        result = self.war_peace_result(war)
        return self._finish_war(war, result, self.turn)

    def _process_wars(self, completed_turn: int, highlights: list[str]) -> dict:
        """Проводит бои на всех фронтах за месяц; возвращает влияние на рейтинг и заметки."""
        notes: list[str] = []
        # Прибытие новобранцев в резерв.
        arrived = 0
        remaining: list[dict] = []
        for rec in self.recruits:
            if int(rec.get("ready_turn", completed_turn)) <= int(completed_turn):
                arrived += int(rec.get("count", 1))
            else:
                remaining.append(rec)
        self.recruits = remaining
        if arrived:
            self.army_reserve += arrived
            highlights.append(
                f"В резерв прибыло пополнение: {arrived} "
                f"{ru_plural(arrived, 'дивизия', 'дивизии', 'дивизий')}."
            )
            notes.append(f"В резерве новые дивизии: +{arrived}.")

        for war in list(self.wars):
            if war not in self.wars:
                continue
            enemy = get_country(war["enemy_id"])
            p_qf = quality_factor(self.army_quality())
            e_qf = quality_factor(quality_from_security(enemy["indices"].get("security", 50.0)))
            p_sf = support_factor(float(war.get("support", 50.0)))
            e_sf = support_factor(ENEMY_SUPPORT_BASE)
            rng = self.rng
            sectors = war["sectors"]
            redistribute_enemy(sectors, rng)
            flags = plan_enemy_attacks(sectors, p_qf, e_qf, p_sf, e_sf, rng)
            total_delta = 0.0
            p_losses = 0
            e_losses = 0
            for sec, enemy_attacks in zip(sectors, flags):
                p_div = max(0, int(sec.get("player", 0)))
                e_div = max(0, int(sec.get("enemy", 0)))
                player_attacks = sec.get("order") == "attack"
                res = resolve_sector(p_div, e_div, player_attacks, bool(enemy_attacks),
                                     p_qf, e_qf, p_sf, e_sf, rng)
                sec["control"] = clamp(float(sec.get("control", 50.0)) + float(res["delta"]),
                                       0.0, 100.0)
                sec["player"] = max(0, p_div - int(res["player_losses"]))
                sec["enemy"] = max(0, e_div - int(res["enemy_losses"]))
                total_delta += float(res["delta"])
                p_losses += int(res["player_losses"])
                e_losses += int(res["enemy_losses"])
            war["months"] = int(war.get("months", 0)) + 1
            avg_delta = total_delta / max(1, SECTOR_COUNT)
            support = float(war.get("support", 50.0))
            support += avg_delta * 0.30 - 0.55 - 0.35 * p_losses + 0.15 * e_losses
            war["support"] = clamp(support, 0.0, 100.0)
            avg_control = self.war_sector_avg(war)
            p_front, e_front = self.war_sector_totals(war)
            loss_text = ""
            if p_losses or e_losses:
                loss_text = f", потери: {p_losses} наших / {e_losses} противника"
            part = (f"Фронт с {enemy['name']}: контроль {ru_number(avg_control, 0)}% "
                    f"({ru_number(avg_delta, 1, True)} за месяц){loss_text}.")
            highlights.append(part)
            notes.append(part)

            result = ""
            if avg_control >= WAR_VICTORY_CONTROL:
                result = "victory"
            elif avg_control <= WAR_DEFEAT_CONTROL or (
                    p_front == 0 and self.army_reserve == 0 and avg_control <= 30.0):
                result = "defeat"
            if result:
                entry = self._finish_war(war, result, completed_turn)
                highlights.append(entry["result"])
                notes.append(entry["result"])

        approval_drag = 0.0
        stability_drag = 0.0
        for war in self.wars:
            months = min(12, int(war.get("months", 0)))
            approval_drag -= 0.12 + 0.02 * months
            stability_drag -= 0.07 + 0.01 * months
        return {"approval": approval_drag, "stability": stability_drag, "notes": notes}

    # ------------------------------------------------------------------ конец месяца
    def end_month(self) -> dict:
        if self.game_over:
            raise GameError("Партия уже завершена.")
        completed_turn = self.turn
        label = month_label(completed_turn)
        stability_collapsed = self.stability <= 0.0
        old = {
            "gdp": self.gdp, "real_gdp": self.real_gdp, "approval": self.approval, "stability": self.stability,
            "inflation": self.inflation, "unemployment": self.unemployment, "debt": self.debt_ratio,
            "treasury": self.treasury, "pc": self.pc, "quality": self.quality_index,
        }
        auto_borrowed = 0.0
        highlights: list[str] = []

        # 1. Реальный рост и номинальный ВВП.
        g_real = self.forecast_growth_real()
        self.real_gdp *= (1.0 + g_real / 100.0) ** (1.0 / 12.0)
        self.gdp *= ((1.0 + g_real / 100.0) * (1.0 + self.inflation / 100.0)) ** (1.0 / 12.0)
        self.last_real_growth = g_real

        # 2. Бюджет, обслуживание долга и автоматические заимствования.
        budget = self.budget_preview()
        balance = budget["balance"]
        self.last_balance = balance
        self.treasury += balance
        if self.treasury < 0.0:
            auto_borrowed = -self.treasury
            self.debt_stock += auto_borrowed
            self.treasury = 0.0

        # 3. Сбор ежемесячных эффектов действующих программ.
        mod_totals: dict[str, float] = {}
        for mod in self.modifiers:
            for key, raw in mod.get("per_month", {}).items():
                if key == "growth":
                    continue
                value = float(raw)
                if key == "treasury_pct":
                    auto_borrowed += self._change_treasury(self.gdp * value / 100.0)
                else:
                    mod_totals[key] = mod_totals.get(key, 0.0) + value

        # 3.5. Войны: бои на фронтах, пополнение, исходы.
        war_fx = self._process_wars(completed_turn, highlights)

        # 4. Инфляция.
        gap = clamp(g_real - self.growth_base, -4.0, 4.0)
        d_inf = (3.0 - self.inflation) * 0.028
        d_inf += 0.10 * gap
        d_inf += 0.012 * max(0.0, budget["deficit_pct"] - 3.0)
        d_inf += mod_totals.get("inflation", 0.0)
        d_inf = clamp(d_inf, -2.5, 2.5)
        self.inflation = clamp(self.inflation + d_inf, -2.0, 300.0)

        # 5. Безработица (закон Оукена в упрощённом виде).
        du = (self.unemployment_struct - self.unemployment) * 0.04 - 0.12 * gap
        du += mod_totals.get("unemployment", 0.0)
        du = clamp(du, -1.5, 1.5)
        self.unemployment = clamp(self.unemployment + du, 0.5, 45.0)

        # 6. Индексы качества жизни.
        for key in INDEX_KEYS:
            if key in mod_totals:
                self.indices[key] = clamp(self.indices[key] + mod_totals[key], 0.0, 100.0)
        quality = self.quality_index

        # 7. Одобрение.
        target_approval = (42.0 + 0.25 * (quality - 50.0)
                           - 0.5 * (self.tax_rate - self.tax_base)
                           + 0.35 * (self.spending_rate - self.spending_base))
        d_app = 0.035 * (target_approval - self.approval)
        d_app += 0.16 * clamp(g_real - 1.5, -4.0, 4.0)
        d_app -= 0.12 * min(25.0, max(0.0, self.inflation - 5.0))
        d_app -= 0.20 * max(0.0, self.unemployment - 5.0)
        d_app += 0.08 * max(0.0, 5.0 - self.unemployment)
        d_app += mod_totals.get("approval", 0.0)
        d_app += war_fx["approval"]
        self.approval = clamp(self.approval + clamp(d_app, -6.0, 6.0), 0.0, 100.0)

        # 8. Стабильность.
        target_stab = (60.0 + 0.30 * (self.approval - 45.0) + 0.15 * (self.indices["security"] - 50.0)
                       + 0.08 * (quality - 50.0) + 0.15 * (g_real - 1.5)
                       - 0.10 * min(20.0, max(0.0, self.inflation - 10.0)))
        d_stab = 0.05 * (target_stab - self.stability) + mod_totals.get("stability", 0.0)
        d_stab += war_fx["stability"]
        self.stability = clamp(self.stability + clamp(d_stab, -5.0, 5.0), 0.0, 100.0)

        # 9. Политический капитал.
        income = self.pc_income()
        self.pc = max(0.0, self.pc + income)
        self.last_real_growth = g_real

        # 10. Тикают модификаторы.
        expired: list[str] = []
        for mod in self.modifiers:
            mod["months"] = int(mod["months"]) - 1
            if mod["months"] <= 0:
                expired.append(mod.get("label", "Программа"))
        self.modifiers = [m for m in self.modifiers if int(m["months"]) > 0]

        # 11. Проверка условий завершения партии.
        if self.approval <= 8.0:
            self.low_approval_streak += 1
        else:
            self.low_approval_streak = 0
        reason = ""
        if stability_collapsed or self.stability <= 0.0:
            reason = "collapse"
        elif self.low_approval_streak >= 3:
            reason = "resignation"
        elif self.debt_ratio >= 250.0:
            reason = "default"
        elif completed_turn >= TOTAL_MONTHS:
            reason = "term_completed"
        if reason:
            self.game_over = True
            self.game_over_reason = reason
            self.outcome = self._compute_outcome(reason, completed_turn)

        # 12. История и отчёт.
        self.history.append(self._snapshot(completed_turn, label))
        deltas = {
            "approval": self.approval - old["approval"],
            "stability": self.stability - old["stability"],
            "inflation": self.inflation - old["inflation"],
            "unemployment": self.unemployment - old["unemployment"],
            "debt": self.debt_ratio - old["debt"],
            "treasury": self.treasury - old["treasury"],
            "pc": self.pc - old["pc"],
            "growth_real": g_real,
            "gdp_month_pct": (self.gdp / old["gdp"] - 1.0) * 100.0,
        }

        # 13. Пояснения к отчёту.
        highlights.append(
            f"Реальный рост ВВП: {ru_number(g_real, 1, signed=True)}% в годовых; "
            f"номинальный ВВП — {fmt_money(self.gdp)}."
        )
        if abs(deltas["inflation"]) >= 0.05:
            word = "снизилась" if deltas["inflation"] < 0 else "выросла"
            highlights.append(
                f"Инфляция {word} до {fmt_pct(self.inflation)} ({ru_number(deltas['inflation'], 1, True)} п.п.)."
            )
        else:
            highlights.append(f"Инфляция осталась на уровне {fmt_pct(self.inflation)}.")
        if balance >= 0:
            highlights.append(
                f"Бюджет сведён с профицитом {fmt_money(balance)}: доходы {fmt_money(budget['revenue'])}, "
                f"расходы {fmt_money(budget['expenses'])}, обслуживание долга {fmt_money(budget['interest'])}."
            )
        else:
            highlights.append(
                f"Дефицит бюджета — {fmt_money(-balance)}: доходы {fmt_money(budget['revenue'])}, "
                f"расходы {fmt_money(budget['expenses'])}, обслуживание долга {fmt_money(budget['interest'])}."
            )
        if auto_borrowed > 0.005:
            highlights.append(f"Для покрытия нехватки средств размещены гособлигации на {fmt_money(auto_borrowed)}.")
        if expired:
            shown = ", ".join(f"«{name}»" for name in expired[:3])
            if len(expired) > 3:
                shown += f" и ещё {len(expired) - 3}"
            highlights.append(f"Завершили действие программы: {shown}.")
        if self.debt_ratio > 150:
            highlights.append(f"Внимание: госдолг достиг {fmt_pct(self.debt_ratio, 0)} ВВП.")
        if self.inflation > 20:
            highlights.append(f"Внимание: инфляция {fmt_pct(self.inflation)} — цены выходят из-под контроля.")
        if self.approval < 25:
            highlights.append(f"Внимание: одобрение упало до {fmt_pct(self.approval, 0)}.")
        if self.stability < 35:
            highlights.append(f"Внимание: стабильность {fmt_pct(self.stability, 0)} — власть теряет контроль.")
        if self.treasury <= 0.001 and balance < 0:
            highlights.append("Казна пуста: расходы финансируются только за счёт новых займов.")

        report = {
            "turn": completed_turn, "month_label": label, "deltas": deltas, "highlights": highlights,
            "advisor": self._month_comment(deltas, war_fx["notes"]), "game_over": self.game_over,
            "reason": self.game_over_reason,
        }
        self.last_report = report

        if self.game_over:
            self.inbox = []
            self.turn = completed_turn
        else:
            self.turn = completed_turn + 1
            self.inbox = self._generate_inbox(INBOX_SIZE)
        return report

    def _month_comment(self, deltas: dict, war_notes: list[str] | None = None) -> str:
        if self.game_over and self.outcome:
            return "Шеф, месяц закрыт, и это финиш. Давайте посмотрим на итоги правления."
        if war_notes:
            return "Шеф, главное событие месяца — фронт. " + war_notes[-1]
        if deltas["approval"] >= 0.7 and deltas["stability"] >= -0.2:
            return "Отличный месяц, шеф! Рейтинг растёт — продолжаем в том же духе."
        if deltas["approval"] <= -1.0 or deltas["stability"] <= -0.8:
            return "Месяц выдался тяжёлым, шеф. Советую внимательнее выбирать документы и не копить недовольство."
        if self.inflation > 15:
            return f"Шеф, инфляция {fmt_pct(self.inflation)} съедает доверие быстрее любых реформ. Это наш приоритет номер один."
        if self.debt_ratio > 140:
            return "Шеф, долг растёт слишком быстро. Пора либо увеличивать доходы, либо урезать аппетиты бюджета."
        if self.approval < 35:
            return "Шеф, рейтинг опасно низкий. Предлагаю срочно заняться тем, что волнует людей: ценами, зарплатами и жильём."
        return f"Месяц закрыт. Рейтинг {fmt_pct(self.approval, 0)}, стабильность {fmt_pct(self.stability, 0)}. Я на связи."

    # ------------------------------------------------------------------ итоги
    def _compute_outcome(self, reason: str, months_played: int | None = None) -> dict:
        init_gdp_pc = self.initial_gdp_per_capita
        real_gdp_pc_growth = ((self.real_gdp / self.population) / (float(self.country["gdp"]) / float(self.country["population"])) - 1.0) * 100.0
        raw = 0.0
        raw += 24.0 * clamp(self.approval, 0.0, 100.0) / 100.0
        raw += 20.0 * clamp(self.stability, 0.0, 100.0) / 100.0
        raw += 15.0 * clamp(real_gdp_pc_growth / 15.0, 0.0, 1.0)
        raw += 15.0 * clamp((22.0 - self.inflation) / 19.0, 0.0, 1.0)
        raw += 8.0 * clamp((12.0 - self.unemployment) / 8.0, 0.0, 1.0)
        raw += 6.0 * clamp((180.0 - self.debt_ratio) / 120.0, 0.0, 1.0)
        raw += 6.0 * clamp((self.quality_index - 50.0) / 35.0, 0.0, 1.0)
        score = raw / 94.0 * 100.0

        if reason == "collapse":
            title = "Правительство пало"
            reason_text = "Стабильность упала до нуля: власть потеряла контроль над страной."
        elif reason == "resignation":
            title = "Отставка под давлением улицы"
            reason_text = "Одобрение три месяца держалось ниже 8% — вас вынудили уйти."
        elif reason == "default":
            title = "Дефолт"
            reason_text = "Государственный долг превысил 250% ВВП, и кредиторы потеряли доверие."
        else:
            reason_text = "Вы доработали полный срок и передали страну преемнику."
            if score >= 91:
                title = "Легенда государственного управления"
            elif score >= 80:
                title = "Успешный реформатор"
            elif score >= 64:
                title = "Крепкий хозяйственник"
            elif score >= 45:
                title = "Выживший в кабинете"
            else:
                title = "Политический камикадзе"
        score = round(clamp(score, 0.0, 100.0), 1)
        if reason in ("collapse", "resignation", "default"):
            score = min(score, 25.0)

        approval_delta = self.approval - float(self.country["approval"])
        stability_delta = self.stability - float(self.country["stability"])
        metrics = {
            "real_gdp_pc_growth": round(real_gdp_pc_growth, 2),
            "gdp_pc": round(self.gdp_per_capita, 1),
            "init_gdp_pc": round(init_gdp_pc, 1),
            "approval": round(self.approval, 1), "approval_delta": round(approval_delta, 1),
            "stability": round(self.stability, 1), "stability_delta": round(stability_delta, 1),
            "inflation": round(self.inflation, 1), "unemployment": round(self.unemployment, 1),
            "debt": round(self.debt_ratio, 1), "quality": round(self.quality_index, 1),
            "decrees": len(self.decrees_done),
            "wars_won": sum(1 for r in self.wars_finished if r["result"] == "victory"),
            "wars_lost": sum(1 for r in self.wars_finished if r["result"] == "defeat"),
            "wars_peace": sum(1 for r in self.wars_finished if r["result"].startswith("peace")),
            "months_played": int(months_played if months_played is not None else self.history[-1]["turn"]),
        }
        summary = (
            f"Реальный ВВП на душу населения изменился на {ru_number(real_gdp_pc_growth, 1, True)}%. "
            f"Одобрение: {fmt_pct(self.approval, 0)} ({ru_number(approval_delta, 0, True)} п.п. к старту), "
            f"стабильность: {fmt_pct(self.stability, 0)} ({ru_number(stability_delta, 0, True)} п.п.). "
            f"Инфляция {fmt_pct(self.inflation)}, безработица {fmt_pct(self.unemployment)}, "
            f"долг {fmt_pct(self.debt_ratio, 0)} ВВП."
        )
        if self.wars_finished:
            summary += (f" Войн: побед — {metrics['wars_won']}, поражений — {metrics['wars_lost']}, "
                        f"мирных договоров — {metrics['wars_peace']}.")
        if reason == "term_completed":
            if score >= 80:
                advisor = (f"Шеф, это была блестящая каденция! {summary} "
                           "Ваши решения войдут в учебники — или как минимум в мои записки.")
            elif score >= 64:
                advisor = (f"Шеф, срок закрыт достойно. {summary} "
                           "Не всё шло гладко, но страна осталась на плаву и смотрит в будущее с осторожным оптимизмом.")
            elif score >= 45:
                advisor = (f"Шеф, мы дожили до конца срока — уже достижение. {summary} "
                           "В следующий раз предлагаю смелее браться за реформы.")
            else:
                advisor = (f"Шеф, срок мы отстояли, но осадок остался. {summary} "
                           "Историки будут к нам строги. Давайте попробуем ещё раз — теперь с холодной головой.")
        else:
            advisor = (f"Шеф, на этот раз не получилось. {summary} "
                       "Проанализируем ошибки — и в новый путь, с новыми силами.")
        return {
            "reason": reason, "reason_text": reason_text, "title": title, "score": score,
            "summary": summary, "advisor": advisor, "metrics": metrics,
            "decisions": len([e for e in self.decisions_log if e["kind"] == "doc"]),
        }

    # ------------------------------------------------------------------ сохранение
    _SERIAL_FIELDS = (
        "country_id", "seed", "turn", "gdp", "real_gdp", "population", "growth_base", "inflation",
        "unemployment", "unemployment_struct", "tax_rate", "tax_base", "spending_rate",
        "spending_base", "debt_stock", "treasury", "approval", "stability", "pc", "indices",
        "last_real_growth", "last_balance", "modifiers", "inbox", "decrees_done",
        "doc_cooldowns", "uid_counter", "decisions_log", "last_fiscal_turn",
        "army_reserve", "recruits", "wars", "wars_finished",
        "low_approval_streak", "game_over", "game_over_reason", "outcome", "last_report", "history",
    )

    def to_dict(self) -> dict:
        data = {field: copy.deepcopy(getattr(self, field)) for field in self._SERIAL_FIELDS}
        rng_state = self.rng.getstate()
        data["rng_state"] = [rng_state[0], list(rng_state[1]), rng_state[2]]
        return {"version": SAVE_VERSION, "state": data}

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=1)
        tmp.replace(path)

    @classmethod
    def from_dict(cls, payload: dict) -> "GameState":
        version = int(payload.get("version", 0))
        if version not in (1, SAVE_VERSION):
            raise GameError("Несовместимая версия сохранения.")
        data = payload["state"]
        obj = cls.__new__(cls)
        obj.country = get_country(data["country_id"])
        # Значения по умолчанию для старых сохранений (версия 1 — без армии и войн).
        obj.country_id = data["country_id"]
        obj.army_reserve = int(ARMY_BASE.get(obj.country_id, 10))
        obj.recruits = []
        obj.wars = []
        obj.wars_finished = []
        for field in cls._SERIAL_FIELDS:
            if field in data:
                setattr(obj, field, copy.deepcopy(data[field]))
        rng = random.Random()
        st = data.get("rng_state")
        if st:
            rng.setstate((int(st[0]), tuple(int(x) for x in st[1]), st[2]))
        else:
            rng = random.Random(obj.seed)
        obj.rng = rng
        # целостность данных
        if obj.outcome is None and obj.game_over:
            obj.outcome = obj._compute_outcome(obj.game_over_reason or "term_completed")
        obj.history = obj.history or [obj._snapshot(0, "Старт")]
        return obj

    @classmethod
    def load(cls, path: str | Path) -> "GameState":
        path = Path(path)
        try:
            with path.open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
            return cls.from_dict(payload)
        except GameError:
            raise
        except Exception as exc:
            raise GameError(f"Не удалось загрузить сохранение: {exc}") from exc


def peek_save(path: str | Path) -> dict | None:
    """Краткая информация о сохранении для стартового экрана."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        if int(payload.get("version", 0)) not in (1, SAVE_VERSION):
            return None
        data = payload["state"]
        country = get_country(data["country_id"])
        turn = int(data.get("turn", 1))
        return {
            "country_id": data["country_id"], "country_name": country["name"],
            "turn": turn, "month_label": month_label(turn),
            "game_over": bool(data.get("game_over", False)),
            "leader": country["leader_title"],
        }
    except Exception:
        return None
