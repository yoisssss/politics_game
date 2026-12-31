"""Военная модель: константы, бой на секторе фронта и поведение противника."""

from __future__ import annotations

from .geo import SECTOR_NAMES
from .utils import clamp

# Стоимость действий (политический капитал).
WAR_DECLARE_PC = 8
PEACE_PC = 4
RECRUIT_PC = 2

# Экономика войны.
WAR_SPEND_PCT = 0.5          # % ВВП в год дополнительных расходов на каждую войну
WAR_GROWTH_DRAG = 0.35       # п.п. потенциального роста за каждую активную войну
RECRUIT_GDP_SHARE = 0.0018   # стоимость одной дивизии в долях годового ВВП
RECRUIT_MONTHS = 1           # через сколько месяцев дивизия встанет в резерв

# Стартовое число дивизий страны (резерв игрока и армия противника).
ARMY_BASE = {
    "russia": 55, "usa": 60, "china": 70, "germany": 24, "france": 28, "uk": 22,
    "japan": 26, "india": 50, "brazil": 22, "turkey": 32, "kazakhstan": 12,
    "poland": 20, "korea": 30, "canada": 14, "australia": 12, "argentina": 14,
}

SECTOR_COUNT = 3
ORDER_LABELS = {"defend": "Оборона", "attack": "Наступление"}
ORDER_HINTS = {
    "defend": "Держать позиции: меньше потерь, но без продвижения.",
    "attack": "Атаковать: продвижение при перевесе, но выше потери.",
}
DEFENSE_BONUS = 1.2

# Немедленные эффекты объявления войны и её итогов.
WAR_DECLARE_EFFECTS = {"approval": -2.5, "stability": -1.5}
WAR_VICTORY_EFFECTS = {"approval": 4.5, "stability": 3.0, "security": 2.0, "treasury_pct": 0.6, "pc": 6.0}
WAR_DEFEAT_EFFECTS = {"approval": -8.0, "stability": -5.0, "security": -3.0, "debt_pp": 5.0, "inflation": 0.4}
PEACE_GOOD_EFFECTS = {"approval": 2.0, "stability": 1.0, "security": 1.0}
PEACE_BAD_EFFECTS = {"approval": -4.0, "stability": -2.5, "debt_pp": 2.0}
PEACE_STATUS_EFFECTS = {"approval": 0.4, "stability": 0.4}
ENEMY_SUPPORT_BASE = 55.0
WAR_VICTORY_CONTROL = 88.0
WAR_DEFEAT_CONTROL = 12.0

# Порог средней линии фронта для условий мира.
PEACE_GOOD_LINE = 58.0
PEACE_BAD_LINE = 42.0

RESULT_LABELS = {
    "victory": "Победа",
    "defeat": "Поражение",
    "peace_good": "Почётный мир",
    "peace_status": "Перемирие",
    "peace_bad": "Мир на условиях противника",
}
RESULT_COLORS = {
    "victory": "green",
    "defeat": "red",
    "peace_good": "green",
    "peace_status": "accent",
    "peace_bad": "orange",
}


def quality_from_security(security: float, bonus: float = 0.0) -> float:
    """Боеготовность армии 0..1 из индекса безопасности страны."""
    return clamp(0.35 + 0.0065 * clamp(security, 0.0, 100.0) + bonus, 0.25, 0.95)


def quality_factor(quality: float) -> float:
    """Множитель боевой мощи одной дивизии по боеготовности 0..1."""
    return 0.8 + 0.5 * clamp(quality, 0.0, 1.0)


def support_factor(support: float) -> float:
    """Множитель боевого духа по поддержке войны 0..100."""
    return 0.65 + 0.7 * clamp(support, 0.0, 100.0) / 100.0


def quality_word(quality: float) -> str:
    if quality >= 0.80:
        return "элитная"
    if quality >= 0.65:
        return "высокая"
    if quality >= 0.52:
        return "средняя"
    if quality >= 0.42:
        return "умеренная"
    return "слабая"


def quality_rating(quality: float) -> int:
    """Боеготовность в привычной шкале 0–100."""
    return int(round(clamp(quality, 0.0, 1.0) * 100.0))


def enemy_army_total(country_id: str, rng=None) -> int:
    base = max(3, int(ARMY_BASE.get(country_id, 10)))
    if rng is None:
        return base
    return max(3, int(round(base * rng.uniform(0.9, 1.1))))


def split_enemy_army(total: int, rng) -> list[int]:
    """Раскладывает армию противника по трём секторам (фланги/центр)."""
    total = max(1, int(total))
    weights = [rng.uniform(0.8, 1.2) * 0.30, rng.uniform(0.8, 1.2) * 0.40,
               rng.uniform(0.8, 1.2) * 0.30]
    s = sum(weights)
    parts = [int(total * w / s) for w in weights]
    order = sorted(range(SECTOR_COUNT), key=lambda i: weights[i], reverse=True)
    for k in range(total - sum(parts)):
        parts[order[k % SECTOR_COUNT]] += 1
    return parts


def _stochastic_round(value: float, rng) -> int:
    base = int(value)
    frac = value - base
    return base + (1 if rng.random() < frac else 0)


def resolve_sector(p_div: int, e_div: int, player_attacks: bool, enemy_attacks: bool,
                   p_qf: float, e_qf: float, p_sf: float, e_sf: float, rng) -> dict:
    """Один месяц боёв на одном секторе фронта.

    Возвращает изменение контроля (плюс — в пользу игрока), потери в дивизиях
    и тип боя. Атака без защиты даёт быстрое продвижение, встречный бой — самый
    кровопролитный, а обоюдная оборона — лишь перестрелки.
    """
    p_div = max(0, int(p_div))
    e_div = max(0, int(e_div))
    pp = p_div * p_qf * p_sf * rng.uniform(0.88, 1.12)
    pe = e_div * e_qf * e_sf * rng.uniform(0.88, 1.12)
    p_rate = e_rate = 0.0
    delta = 0.0

    if player_attacks and enemy_attacks:
        kind = "meeting"
        if pp > 0 or pe > 0:
            net = (pp - pe) / max(pp, pe, 1e-9)
            delta = 11.0 * clamp(1.7 * net, -1.0, 1.0) * rng.uniform(0.85, 1.15)
            p_rate = 0.050 + 0.060 * max(0.0, -net)
            e_rate = 0.050 + 0.060 * max(0.0, net)
    elif player_attacks or enemy_attacks:
        if player_attacks:
            kind = "player_attack"
            a, d, sign, att_player = pp, pe * DEFENSE_BONUS, 1.0, True
        else:
            kind = "enemy_attack"
            a, d, sign, att_player = pe, pp * DEFENSE_BONUS, -1.0, False
        if a > 0 or d > 0:
            net = (a - d) / max(a, d, 1e-9)
            delta = 13.0 * clamp(1.7 * net, -1.0, 1.0) * rng.uniform(0.85, 1.15) * sign
            if att_player:
                p_rate = 0.045 + 0.050 * max(0.0, -net) + 0.012 * max(0.0, net)
                e_rate = 0.028 + 0.055 * max(0.0, net)
            else:
                e_rate = 0.045 + 0.050 * max(0.0, -net) + 0.012 * max(0.0, net)
                p_rate = 0.028 + 0.055 * max(0.0, net)
    else:
        kind = "standoff"
        if p_div > 0 and e_div > 0:
            p_rate = e_rate = 0.015

    if p_div == 0 or e_div == 0:
        p_rate = e_rate = 0.0
    p_loss = min(p_div, _stochastic_round(p_div * p_rate, rng)) if p_rate > 0 else 0
    e_loss = min(e_div, _stochastic_round(e_div * e_rate, rng)) if e_rate > 0 else 0
    return {"delta": float(delta), "player_losses": p_loss, "enemy_losses": e_loss, "kind": kind}


def plan_enemy_attacks(sectors: list[dict], p_qf: float, e_qf: float,
                       p_sf: float, e_sf: float, rng, max_attacks: int = 2) -> list[bool]:
    """Решение противника, какие секторы атаковать в этом месяце."""
    flags = [False] * len(sectors)
    candidates: list[tuple[float, int]] = []
    for i, sec in enumerate(sectors):
        if sec.get("decided") is not None or int(sec.get("enemy", 0)) <= 0:
            continue
        pp = max(0, int(sec.get("player", 0))) * p_qf * p_sf
        pe = max(0, int(sec.get("enemy", 0))) * e_qf * e_sf
        if pp <= 1e-9:
            prob = 0.95
        else:
            ratio = pe / (pp * DEFENSE_BONUS)
            prob = clamp(0.10 + 0.38 * (ratio - 1.0), 0.05, 0.80)
        candidates.append((prob, i))
    candidates.sort(reverse=True)
    chosen = 0
    for prob, i in candidates:
        if chosen >= max_attacks:
            break
        if rng.random() < prob:
            flags[i] = True
            chosen += 1
    return flags


def redistribute_enemy(sectors: list[dict], rng, max_move: int = 2) -> int:
    """Противник перебрасывает дивизии из тыловых секторов на угрожаемые."""
    moved = 0
    for _ in range(max_move):
        active = [s for s in sectors if s.get("decided") is None]
        if len(active) < 2:
            break
        dest = max(active, key=lambda s: (s["player"] / (s["enemy"] + 1.0), -s["enemy"]))
        sources = [s for s in active
                   if s is not dest and s["enemy"] >= 4 and s["enemy"] > s["player"] + 2]
        if not sources:
            break
        src = max(sources, key=lambda s: s["enemy"] - s["player"])
        src["enemy"] -= 1
        dest["enemy"] += 1
        moved += 1
    return moved
