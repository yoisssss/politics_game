"""Вспомогательные функции: форматирование чисел, даты и эффектов."""

from __future__ import annotations

from typing import Any

MONTH_NAMES = (
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
)

START_YEAR = 2025

EFFECT_LABELS = {
    "approval": ("Одобрение", "п.п."),
    "stability": ("Стабильность", "п.п."),
    "growth_base": ("Потенц. рост", "п.п."),
    "inflation": ("Инфляция", "п.п."),
    "unemployment": ("Безработица", "п.п."),
    "debt_pp": ("Госдолг", "п.п."),
    "pc": ("Полит. капитал", ""),
    "tax_rate": ("Налоги", "п.п."),
    "spending_rate": ("Расходы", "п.п."),
    "healthcare": ("Здравоохранение", ""),
    "education": ("Образование", ""),
    "infrastructure": ("Инфраструктура", ""),
    "ecology": ("Экология", ""),
    "security": ("Безопасность", ""),
    "business": ("Деловой климат", ""),
    "treasury_pct": ("Казна", "% ВВП"),
}

INDEX_LABELS = {
    "healthcare": "Здравоохранение",
    "education": "Образование",
    "infrastructure": "Инфраструктура",
    "ecology": "Экология",
    "security": "Безопасность",
    "business": "Деловой климат",
}

INDEX_KEYS = tuple(INDEX_LABELS.keys())


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def ru_plural(n: int, one: str, few: str, many: str) -> str:
    """Русская форма слова для числа n: 1 указ, 2 указа, 5 указов."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return few
    return many


def ru_number(value: float, digits: int = 1, signed: bool = False) -> str:
    """Число в русской записи: запятая, типографский минус, знак плюс."""
    if abs(value) < 0.5 * (10 ** -digits):
        value = 0.0
    text = f"{abs(value):.{digits}f}".replace(".", ",")
    if value < 0:
        prefix = "−"
    elif signed and value > 0:
        prefix = "+"
    else:
        prefix = ""
    return prefix + text


def fmt_pct(value: float, digits: int = 1, signed: bool = False) -> str:
    return ru_number(value, digits, signed) + "%"


def fmt_pp(value: float, digits: int = 1, signed: bool = True) -> str:
    return ru_number(value, digits, signed) + " п.п."


def fmt_money(bln_usd: float, signed: bool = False, digits: int | None = None) -> str:
    """Сумма в млрд долларов в компактной русской записи."""
    if abs(bln_usd) < 0.0005:
        bln_usd = 0.0
    sign = "−" if bln_usd < 0 else ("+" if signed and bln_usd > 0 else "")
    value = abs(bln_usd)
    if value >= 1000:
        text = f"{value / 1000:.2f}".replace(".", ",")
        return f"{sign}{text} трлн $"
    if digits is None:
        digits = 1 if value >= 10 else 2
    text = f"{value:.{digits}f}".replace(".", ",")
    return f"{sign}{text} млрд $"


def fmt_int(value: float) -> str:
    """Целое с пробелами между разрядами."""
    return f"{int(round(value)):,}".replace(",", " ")


def fmt_delta(value: float, digits: int = 1, unit: str = "") -> str:
    text = ru_number(value, digits, signed=True)
    if unit == "%":
        return text + "%"
    if unit == "pp":
        return text + " п.п."
    return text + ((" " + unit) if unit else "")


def month_label(turn: int) -> str:
    """Название месяца для хода 1..48 (январь 2025 — декабрь 2028)."""
    idx = max(0, turn - 1)
    return f"{MONTH_NAMES[idx % 12]} {START_YEAR + idx // 12}"


def short_month_label(turn: int) -> str:
    idx = max(0, turn - 1)
    months_short = ("янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
    return f"{months_short[idx % 12]}. {START_YEAR + idx // 12}"


def effect_amount_text(key: str, value: float, gdp: float, digits: int = 1) -> str:
    """Подпись одного эффекта; для казны пересчитывает % ВВП в млрд $."""
    if key == "treasury_pct":
        bln = gdp * value / 100.0
        return f"Казна {fmt_money(bln, signed=True)}"
    label, unit = EFFECT_LABELS.get(key, (key, ""))
    if key in ("growth_base", "inflation", "unemployment", "debt_pp", "tax_rate", "spending_rate"):
        digits = 2 if abs(value) < 0.1 and key == "growth_base" else 1
    elif key == "pc":
        digits = 0
    else:
        digits = 1
    return f"{label} {ru_number(value, digits, signed=True)}{(' ' + unit) if unit else ''}"


def describe_effects(effects: dict[str, Any] | None, gdp: float, limit: int | None = None,
                     skip_zero: bool = True) -> list[str]:
    """Список человекочитаемых эффектов (без cost PC)."""
    if not effects:
        return []
    parts: list[str] = []
    # Сначала важные для игрока показатели, затем индексы.
    order = [
        "approval", "stability", "growth_base", "inflation", "unemployment",
        "treasury_pct", "debt_pp", "pc", "tax_rate", "spending_rate",
        "healthcare", "education", "infrastructure", "ecology", "security", "business",
    ]
    keys = [k for k in order if k in effects] + [k for k in effects if k not in order]
    for key in keys:
        value = effects[key]
        if skip_zero and abs(float(value)) < 1e-9:
            continue
        parts.append(effect_amount_text(key, float(value), gdp))
    if limit is not None and len(parts) > limit:
        parts = parts[:limit]
    return parts


def describe_modifier(modifier: dict[str, Any] | None, gdp: float) -> str:
    """Строка про ежемесячный модификатор."""
    if not modifier:
        return ""
    parts: list[str] = []
    per = modifier.get("per_month", {})
    for key, value in per.items():
        if abs(float(value)) < 1e-9:
            continue
        if key == "growth":
            parts.append(f"рост {ru_number(value, 2, True)} п.п./мес.")
        elif key == "treasury_pct":
            parts.append(f"казна {ru_number(value, 2, True)}% ВВП/мес.")
        else:
            label, unit = EFFECT_LABELS.get(key, (key, ""))
            short = {
                "approval": "одобрение", "stability": "стабильность", "inflation": "инфляция",
                "unemployment": "безработица", "pc": "ПК", "healthcare": "здравоохранение",
                "education": "образование", "infrastructure": "инфраструктура",
                "ecology": "экология", "security": "безопасность", "business": "деловой климат",
            }.get(key, label)
            digits = 2
            parts.append(f"{short} {ru_number(value, digits, True)}{(' ' + unit) if unit else ''}/мес.")
    return f"В течение {modifier.get('months', 0)} мес.: " + ", ".join(parts)


def normalize(text: str) -> str:
    return " ".join(str(text).split())
