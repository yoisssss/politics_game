"""Текстуры текста для Canvas-виджетов (карта, график)."""

from __future__ import annotations

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Rectangle
from kivy.metrics import sp

from .theme import font_for, rgba

_cache: dict[tuple[str, float, bool], object] = {}


def label_texture(text: str, size: float = 9.0, bold: bool = False):
    key = (str(text), round(float(size), 2), bool(bold))
    tex = _cache.get(key)
    if tex is None:
        lbl = CoreLabel(text=key[0], font_name=font_for(bool(bold)), font_size=sp(size))
        lbl.refresh()
        tex = lbl.texture
        if len(_cache) > 600:
            _cache.clear()
        _cache[key] = tex
    return tex


def clear_cache() -> None:
    _cache.clear()


def draw_text(canvas, text: str, x: float, y: float, size: float = 9.0,
              bold: bool = False, color: str = "#eaf1fb", anchor: str = "lb") -> tuple[float, float]:
    """Рисует текст на Canvas. anchor: l/c/r + t/m/b (например, 'lt', 'cm', 'rb').

    Возвращает (width, height) текстуры.
    """
    tex = label_texture(text, size, bold)
    tw, th = tex.size
    hchar = anchor[0]
    vchar = anchor[1] if len(anchor) > 1 else "b"
    if hchar == "c":
        px = x - tw / 2.0
    elif hchar == "r":
        px = x - tw
    else:
        px = x
    if vchar == "t":
        py = y - th
    elif vchar == "m":
        py = y - th / 2.0
    else:
        py = y
    canvas.add(Color(*rgba(color)))
    canvas.add(Rectangle(texture=tex, pos=(px, py), size=(tw, th)))
    return tw, th
