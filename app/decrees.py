"""Каталог указов, которые игрок может издать за политический капитал."""

from __future__ import annotations

from typing import Callable

DECREE_CATEGORIES = (
    "Экономика",
    "Социальная сфера",
    "Инфраструктура",
    "Безопасность",
    "Экология",
    "Институты",
)


def _d(id: str, category: str, title: str, cost: int, description: str,
       effects: dict, modifier: dict | None = None,
       requires: Callable | None = None, req_text: str = "") -> dict:
    return {
        "id": id,
        "category": category,
        "title": title,
        "cost": cost,
        "description": description,
        "effects": effects,
        "modifier": modifier,
        "requires": requires,
        "req_text": req_text,
    }


DECREES: list[dict] = [
    # --- Экономика ---
    _d("deregulation", "Экономика", "Гильотина для проверок бизнеса", 14,
       "Сократить число обязательных проверок и перевести их в уведомительный режим.",
       {"business": 6, "growth_base": 0.15, "approval": 1.2, "treasury_pct": -0.10}),
    _d("smb_tax_cut", "Экономика", "Налоговые каникулы для малого бизнеса", 18,
       "Освободить новые малые предприятия от налогов на два года.",
       {"business": 5, "growth_base": 0.12, "approval": 2.2, "treasury_pct": -0.20}),
    _d("investment_agency", "Экономика", "Агентство по привлечению инвестиций", 14,
       "Единое окно для инвесторов: сопровождение проектов и защита капитала.",
       {"business": 4, "growth_base": 0.16, "treasury_pct": -0.12, "stability": 0.4}),
    _d("privatization", "Экономика", "Программа приватизации", 22,
       "Продать часть госпредприятий частным инвесторам. Казна пополнится, но общество может возмутиться.",
       {"treasury_pct": 1.6, "business": 4, "growth_base": 0.08, "approval": -2.5, "stability": -0.5}),
    _d("science_fund", "Экономика", "Фонд фундаментальной науки", 16,
       "Долгосрочные гранты университетам и лабораториям под ключевые технологии.",
       {"education": 4, "growth_base": 0.18, "business": 2, "spending_rate": 0.4},
       {"label": "Фонд науки", "months": 36, "per_month": {"growth": 0.03}}),
    _d("agro_support", "Экономика", "Поддержка фермеров", 14,
       "Субсидии на технику, удобрения и переработку. Укрепит село, но добавит нагрузку на бюджет.",
       {"growth_base": 0.10, "approval": 2.0, "spending_rate": 0.4, "ecology": -0.5}),
    _d("tourism_brand", "Экономика", "Национальный туристический бренд", 12,
       "Единая рекламная кампания, упрощение виз и развитие туристических маршрутов.",
       {"business": 3, "approval": 0.8, "growth_base": 0.08, "treasury_pct": -0.08},
       {"label": "Туристическая кампания", "months": 12, "per_month": {"growth": 0.02, "approval": 0.04}}),

    # --- Социальная сфера ---
    _d("min_wage", "Социальная сфера", "Повышение минимальной зарплаты", 16,
       "Увеличить минимальный размер оплаты труда на 15%. Ударит по издержкам бизнеса.",
       {"approval": 3.2, "inflation": 0.6, "unemployment": 0.2, "business": -1.5},
       {"label": "Рост зарплат", "months": 12, "per_month": {"approval": 0.08, "inflation": 0.03}}),
    _d("pension_index", "Социальная сфера", "Опережающая индексация пенсий", 16,
       "Проиндексировать пенсии выше инфляции. Пенсионеры оценят, Минфин — не очень.",
       {"approval": 2.8, "spending_rate": 0.6, "inflation": 0.3, "treasury_pct": -0.15},
       {"label": "Индексация пенсий", "months": 12, "per_month": {"approval": 0.10}}),
    _d("health_program", "Социальная сфера", "Национальная программа здравоохранения", 20,
       "Модернизация больниц, лекарственное обеспечение и рост зарплат медиков.",
       {"healthcare": 7, "approval": 1.8, "spending_rate": 0.8, "treasury_pct": -0.25},
       {"label": "Программа здравоохранения", "months": 24, "per_month": {"approval": 0.10, "healthcare": 0.10}}),
    _d("education_reform", "Социальная сфера", "Реформа образования", 20,
       "Обновить школьные программы, поддержать учителей и систему переподготовки взрослых.",
       {"education": 7, "growth_base": 0.15, "business": 2, "spending_rate": 0.7},
       {"label": "Реформа образования", "months": 36, "per_month": {"growth": 0.04, "approval": 0.03}}),

    # --- Инфраструктура ---
    _d("housing_program", "Инфраструктура", "Программа доступного жилья", 20,
       "Массовое строительство и льготная ипотека. Дорого, зато заметно для избирателя.",
       {"infrastructure": 4, "approval": 3.0, "spending_rate": 0.7, "inflation": 0.3},
       {"label": "Строительство жилья", "months": 24, "per_month": {"approval": 0.07, "growth": 0.04}}),
    _d("infra_bonds", "Инфраструктура", "Инфраструктурные облигации", 18,
       "Привлечь частные деньги в дороги и коммунальные сети под гарантии государства.",
       {"infrastructure": 6, "growth_base": 0.18, "business": 2, "debt_pp": 2.2},
       {"label": "Инфраструктурные облигации", "months": 24, "per_month": {"growth": 0.05}}),
    _d("high_speed", "Инфраструктура", "Национальная сеть скоростных дорог", 24,
       "Мегапроект десятилетия: связать регионы современными магистралями.",
       {"infrastructure": 8, "growth_base": 0.24, "debt_pp": 3.5, "treasury_pct": -0.4, "approval": 0.5},
       {"label": "Скоростные дороги", "months": 30, "per_month": {"growth": 0.06}}),

    # --- Безопасность ---
    _d("police_reform", "Безопасность", "Реформа полиции", 18,
       "Переподготовка сотрудников, независимый надзор и современная криминалистика.",
       {"security": 6, "approval": 1.5, "stability": 1.0, "spending_rate": 0.3}),
    _d("arm_modern", "Безопасность", "Модернизация армии", 18,
       "Обновление военной техники и контрактная служба. Укрепит обороноспособность.",
       {"security": 7, "stability": 0.8, "spending_rate": 0.6, "approval": 0.5, "growth_base": -0.03}),
    _d("strategic_reserves", "Безопасность", "Стратегические резервы", 14,
       "Запасы продовольствия, топлива и лекарств на случай кризиса.",
       {"stability": 1.8, "security": 3, "inflation": -0.4, "treasury_pct": -0.25, "approval": 0.6}),

    # --- Экология ---
    _d("green_transition", "Экология", "Зелёный энергетический переход", 22,
       "Солнечная и ветровая генерация, модернизация сетей и углеродные квоты.",
       {"ecology": 8, "growth_base": 0.08, "spending_rate": 0.5, "approval": -0.8, "business": -1},
       {"label": "Зелёный переход", "months": 30, "per_month": {"ecology": 0.10, "growth": 0.02}},
       requires=lambda s: s.indices["ecology"] < 85,
       req_text="Экология ниже 85"),
    _d("nuclear_energy", "Экология", "Развитие атомной энергетики", 22,
       "Новые энергоблоки и продление ресурса действующих станций. Долго, дорого, надёжно.",
       {"infrastructure": 4, "ecology": 4, "growth_base": 0.14, "treasury_pct": -0.7, "approval": -0.5},
       {"label": "Атомная энергетика", "months": 30, "per_month": {"growth": 0.04}}),
    _d("clean_water", "Экология", "Чистая вода и реки", 15,
       "Очистные сооружения, ликвидация свалок и оздоровление водоёмов.",
       {"ecology": 6, "healthcare": 2, "approval": 2.0, "spending_rate": 0.3}),

    # --- Институты ---
    _d("digital_gov", "Институты", "Цифровое правительство", 16,
       "Единый портал госуслуг, электронный документооборот и открытые данные.",
       {"business": 4, "growth_base": 0.10, "approval": 1.0},
       {"label": "Цифровое правительство", "months": 18, "per_month": {"approval": 0.08, "stability": 0.04}},
       requires=lambda s: s.indices["business"] >= 45,
       req_text="Деловой климат не ниже 45"),
    _d("anti_corruption", "Институты", "Антикоррупционная кампания", 22,
       "Публичные декларации, проверка чиновников и защита информаторов. Элиты будут недовольны.",
       {"business": 4, "stability": 1.0, "approval": 2.5, "security": -1.0},
       {"label": "Антикоррупционная кампания", "months": 12, "per_month": {"stability": 0.05, "approval": 0.04}},
       requires=lambda s: s.stability >= 40,
       req_text="Стабильность не ниже 40"),
    _d("judicial_reform", "Институты", "Судебная реформа", 22,
       "Независимые суды, понятные процедуры и защита собственности.",
       {"business": 5, "stability": 1.2, "growth_base": 0.10, "approval": 0.8},
       {"label": "Судебная реформа", "months": 24, "per_month": {"business": 0.08}}),
    _d("budget_transparency", "Институты", "Прозрачный бюджет", 14,
       "Открытые расходы, общественный контроль закупок и публикация контрактов.",
       {"approval": 1.5, "stability": 0.8, "business": 2, "treasury_pct": -0.08},
       {"label": "Открытый бюджет", "months": 18, "per_month": {"approval": 0.06, "stability": 0.03}}),
]

DECREES_BY_ID: dict[str, dict] = {d["id"]: d for d in DECREES}
