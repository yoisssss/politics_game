"""Тёмная тема оформления игры."""

from __future__ import annotations

COLORS = {
    "bg": "#0a1220",
    "bg_deep": "#070d18",
    "panel": "#101b2e",
    "panel2": "#15233a",
    "card": "#192a44",
    "card_hover": "#203452",
    "card2": "#213553",
    "border": "#2a3e5e",
    "border_light": "#35507a",
    "text": "#eaf1fb",
    "text_soft": "#c3d1e4",
    "muted": "#90a4be",
    "dim": "#637793",
    "accent": "#f5b642",
    "accent_hover": "#ffc860",
    "accent_dark": "#b9821f",
    "accent_text": "#1c1503",
    "blue": "#5cb8ff",
    "green": "#3ddc97",
    "red": "#ff6f6f",
    "orange": "#ffa24a",
    "purple": "#b99cff",
    "teal": "#34d6c2",
    "pink": "#ff8fb3",
}

FONT = "Segoe UI"
FONT_TITLE = "Georgia"


def f(size: int, weight: str = "normal", family: str = FONT):
    return (family, size, weight)


def mood_color(value: float) -> str:
    if value >= 65:
        return COLORS["green"]
    if value >= 45:
        return COLORS["accent"]
    if value >= 30:
        return COLORS["orange"]
    return COLORS["red"]


def change_color(value: float, invert: bool = False) -> str:
    good = value < 0 if invert else value > 0
    bad = value > 0 if invert else value < 0
    if good:
        return COLORS["green"]
    if bad:
        return COLORS["red"]
    return COLORS["muted"]


def diff_color(value: float) -> str:
    if value >= 70:
        return COLORS["green"]
    if value >= 45:
        return COLORS["accent"]
    if value >= 30:
        return COLORS["orange"]
    return COLORS["red"]
