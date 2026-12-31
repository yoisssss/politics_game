"""Тема мобильной версии: цвета, шрифты, регистрация DejaVu с кириллицей и символами."""

from __future__ import annotations

import os

from kivy.core.text import LabelBase
from kivy.metrics import dp, sp
from kivy.utils import get_color_from_hex

from app.theme import COLORS, change_color, diff_color, mood_color  # noqa: F401

# Kivy не переключает на жирное начертание для зарегистрированного семейства,
# поэтому обычный и жирный шрифты регистрируются как два отдельных семейства.
FONT = "Kabin"
FONT_BOLD = "KabinBold"

MAP_BG = "#07131f"
MAP_GRID = "#0c2136"
CHART_GRID = "#22344f"

# Дополнительные цвета карты (как в десктопной версии).
MAP_PLAYER_FILL = "#6d5515"
MAP_ENEMY_FILL = "#5c2029"
MAP_SELECTED_FILL = "#26466f"
MAP_SELECTED_OUTLINE = "#9cc7ff"
MAP_PLAYABLE_FILL = "#1a3050"
MAP_PLAYABLE_OUTLINE = "#2f4d78"
MAP_OTHER_FILL = "#12233a"
MAP_OTHER_OUTLINE = "#1c3150"

SECTOR3_NAMES = ("Левый фланг", "Центр", "Правый фланг")

CATEGORY_COLORS = {
    "Экономика": "#5cb8ff",
    "Социальная сфера": "#ff8fb3",
    "Инфраструктура": "#34d6c2",
    "Безопасность": "#b99cff",
    "Экология": "#3ddc97",
    "Институты": "#f5b642",
}

SHORT_NAMES = {
    "russia": "Россия", "usa": "США", "china": "Китай", "germany": "Германия",
    "france": "Франция", "uk": "Британия", "japan": "Япония", "india": "Индия",
    "brazil": "Бразилия", "turkey": "Турция", "kazakhstan": "Казахстан",
    "poland": "Польша", "korea": "Ю. Корея", "canada": "Канада",
    "australia": "Австралия", "argentina": "Аргентина",
}

TOAST_STYLES = {
    "info": (COLORS["accent"], COLORS["accent_text"], COLORS["accent_dark"]),
    "success": (COLORS["green"], "#062418", "#1f7a5a"),
    "error": (COLORS["red"], "#2a0606", "#a53a3a"),
    "warning": (COLORS["orange"], "#2a1400", "#b56a22"),
}


def rgba(color: str, alpha: float = 1.0) -> list[float]:
    c = get_color_from_hex(color)
    c[3] = alpha
    return c


def spx(size: float) -> float:
    """Размер шрифта в sp от значения в условных пунктах."""
    return sp(size)


def font_for(bold: bool = False) -> str:
    return FONT_BOLD if bold else FONT


def register_fonts(font_dir: str) -> None:
    """Регистрирует DejaVuSans (обычный и жирный) как семейства Kabin / KabinBold."""
    regular = os.path.join(font_dir, "DejaVuSans.ttf")
    bold = os.path.join(font_dir, "DejaVuSans-Bold.ttf")
    LabelBase.register(FONT, regular)
    LabelBase.register(FONT_BOLD, bold)
