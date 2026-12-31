"""Переиспользуемые виджеты Kivy для мобильной версии игры."""

from __future__ import annotations

from typing import Callable, Iterable

from kivy.clock import Clock
from kivy.graphics import (
    Color, Ellipse, Line, Quad, Rectangle, RoundedRectangle, StencilPop,
    StencilPush, StencilUnUse, StencilUse, Triangle,
)
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.core.window import Window

from app.utils import describe_modifier, effect_amount_text
from .theme import COLORS, TOAST_STYLES, font_for, rgba


def spx(value: float) -> float:
    return sp(value)


def logical_width() -> float:
    """Ширина окна в dp (не зависит от плотности экрана)."""
    return Window.width / dp(1)


def window_is_wide() -> bool:
    """Широкий режим (планшет/ландшафт): есть боковая колонка Марты."""
    return logical_width() >= 680


def blend(color_a: str, color_b: str, t: float) -> str:
    """Смешивает два hex-цвета: t=0 — color_a, t=1 — color_b."""
    a = tuple(int(color_a[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(color_b[i:i + 2], 16) for i in (1, 3, 5))
    mixed = tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
    return "#{:02x}{:02x}{:02x}".format(*mixed)


def _pad(values) -> list[float]:
    if isinstance(values, (list, tuple)):
        vals = list(values)
        if len(vals) == 1:
            return [dp(vals[0])] * 4
        if len(vals) == 2:
            return [dp(vals[0]), dp(vals[1]), dp(vals[0]), dp(vals[1])]
        return [dp(v) for v in vals[:4]]
    return [dp(values)] * 4


# ====================================================================== контейнеры
class AutoBox(BoxLayout):
    """BoxLayout, который по умолчанию сам подстраивает высоту под содержимое."""

    def __init__(self, orientation: str = "vertical", auto_height: bool = True,
                 spacing: float = 0, padding=0, **kw):
        has_y = "size_hint_y" in kw or "size_hint" in kw
        if not has_y:
            kw["size_hint_y"] = None
        if "size_hint_y" in kw:
            sy = kw["size_hint_y"]
        elif "size_hint" in kw:
            sy = kw["size_hint"][1]
        else:
            sy = None
        self._auto_height = bool(auto_height and sy is None and kw.get("height") is None)
        super().__init__(orientation=orientation, spacing=dp(spacing),
                         padding=_pad(padding), **kw)
        if self._auto_height:
            self.bind(minimum_height=self._sync_height)

    def _sync_height(self, *_args):
        if self._auto_height:
            self.height = max(self.minimum_height, dp(1))


def vbox(spacing: float = 6, padding=0, **kw) -> AutoBox:
    return AutoBox(orientation="vertical", spacing=spacing, padding=padding, **kw)


def hbox(spacing: float = 6, padding=0, **kw) -> AutoBox:
    return AutoBox(orientation="horizontal", spacing=spacing, padding=padding, **kw)


class Panel(AutoBox):
    """Панель с закруглённым фоном и рамкой (рисуются на Canvas)."""

    def __init__(self, bg: str | None = COLORS["panel"], border: str | None = None,
                 radius: float = 10, padding=0, spacing: float = 6,
                 orientation: str = "vertical", auto_height: bool = True, **kw):
        super().__init__(orientation=orientation, auto_height=auto_height,
                         spacing=spacing, padding=padding, **kw)
        self._radius_base = dp(radius)
        self._bg = bg
        self._border = border
        with self.canvas.before:
            self._bg_color = Color(*(rgba(bg) if bg else (0, 0, 0, 0)))
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[0])
        with self.canvas.after:
            self._border_color = Color(*(rgba(border) if border else (0, 0, 0, 0)))
            self._border_line = Line(rounded_rectangle=(0, 0, 1, 1, 0), width=dp(1))
        self.bind(pos=self._sync_shape, size=self._sync_shape)
        self._sync_shape()

    def _sync_shape(self, *_args):
        x, y, w, h = self.x, self.y, max(self.width, 1.0), max(self.height, 1.0)
        r = max(0.0, min(self._radius_base, w / 2.0, h / 2.0))
        self._bg_rect.pos = (x, y)
        self._bg_rect.size = (w, h)
        self._bg_rect.radius = [r]
        self._border_line.rounded_rectangle = (x, y, w, h, r)

    def set_bg(self, bg: str | None):
        self._bg = bg
        self._bg_color.rgba = rgba(bg) if bg else (0, 0, 0, 0)

    def set_border(self, border: str | None):
        self._border = border
        self._border_color.rgba = rgba(border) if border else (0, 0, 0, 0)


class TapPanel(Panel):
    """Панель, реагирующая на касание/клик (как кнопка-карточка).

    Внутри ScrollView нажатие приходит через имитацию клика при отпускании,
    поэтому касание запоминается в on_touch_down, а действие выполняется в on_touch_up.
    """

    def __init__(self, on_tap: Callable[[], None] | None = None, **kw):
        super().__init__(**kw)
        self._on_tap = on_tap
        self._tap_key = "tap_%x" % id(self)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.ud[self._tap_key] = (touch.x, touch.y)
            return True
        return False

    def on_touch_up(self, touch):
        rec = touch.ud.pop(self._tap_key, None)
        if rec is not None and self.collide_point(*touch.pos):
            dx = touch.x - rec[0]
            dy = touch.y - rec[1]
            if (dx * dx + dy * dy) ** 0.5 <= dp(14):
                if self._on_tap:
                    self._on_tap()
                return True
        return False


def spacer(height: float = 6, width: float = 0) -> Widget:
    if width:
        return Widget(size_hint=(None, 1), width=dp(width))
    return Widget(size_hint_y=None, height=dp(height))


def divider(color: str | None = None, height: float = 1) -> Panel:
    return Panel(bg=color or COLORS["border"], radius=0, size_hint_y=None,
                 auto_height=False, height=dp(height), width=1000 * 0 + 0 or 1,
                 padding=0, spacing=0, size_hint_x=1)


def clear_box(box: BoxLayout) -> None:
    for child in list(box.children):
        box.remove_widget(child)


def card(bg: str | None = COLORS["card"], border: str | None = COLORS["border_light"],
         **kw) -> Panel:
    kw.setdefault("radius", 11)
    kw.setdefault("padding", (12, 10, 12, 10))
    kw.setdefault("spacing", 6)
    return Panel(bg=bg, border=border, **kw)


# ====================================================================== кнопки
BTN_STYLES: dict[str, dict[str, str]] = {
    "primary": {"bg": COLORS["accent"], "hover": COLORS["accent_hover"],
                "fg": COLORS["accent_text"], "disabled_bg": "#5a4a25", "disabled_fg": "#b8a57c"},
    "secondary": {"bg": COLORS["card"], "hover": COLORS["card_hover"], "fg": COLORS["text"],
                  "disabled_bg": "#1a2638", "disabled_fg": COLORS["dim"]},
    "ghost": {"bg": COLORS["panel"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
              "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]},
    "dark": {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
             "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]},
    "blue": {"bg": "#1f6fb2", "hover": "#2b86cf", "fg": "#ffffff",
             "disabled_bg": "#1b3550", "disabled_fg": "#6f8ba6"},
    "success": {"bg": "#1b7f5c", "hover": "#239b71", "fg": "#ffffff",
                "disabled_bg": "#1c3b34", "disabled_fg": "#6f958a"},
    "danger": {"bg": "#9b3535", "hover": "#bd4444", "fg": "#ffffff",
               "disabled_bg": "#422629", "disabled_fg": "#8f6a6a"},
}

ACTIVE_STYLE = {"bg": COLORS["accent"], "hover": COLORS["accent_hover"],
                "fg": COLORS["accent_text"], "disabled_bg": "#5a4a25", "disabled_fg": "#b8a57c"}
INACTIVE_TAB_STYLE = {"bg": COLORS["panel2"], "hover": COLORS["card"],
                      "fg": COLORS["text_soft"], "disabled_bg": COLORS["panel2"],
                      "disabled_fg": COLORS["dim"]}
SOFT_ACTIVE_STYLE = {"bg": COLORS["card2"], "hover": COLORS["card_hover"],
                     "fg": COLORS["accent"], "disabled_bg": COLORS["card2"],
                     "disabled_fg": COLORS["dim"]}
NAV_ACTIVE_STYLE = {"bg": COLORS["card"], "hover": COLORS["card"],
                    "fg": COLORS["accent"], "disabled_bg": COLORS["card"],
                    "disabled_fg": COLORS["accent"]}
NAV_STYLE = {"bg": COLORS["panel"], "hover": COLORS["panel2"],
             "fg": COLORS["muted"], "disabled_bg": COLORS["panel"],
             "disabled_fg": COLORS["dim"]}


class Btn(Button):
    """Кнопка с закруглёнными углами и тёмными стилями."""

    def __init__(self, text: str = "", on_press: Callable[[], None] | None = None,
                 kind: str = "secondary", size: float = 12, bold: bool = False,
                 height: float | None = None, width: float | None = None,
                 style: dict[str, str] | None = None, **kw):
        self._style = dict(style or BTN_STYLES.get(kind, BTN_STYLES["secondary"]))
        self._radius = dp(9)
        kw.setdefault("background_normal", "")
        kw.setdefault("background_down", "")
        kw.setdefault("background_color", (0, 0, 0, 0))
        kw.setdefault("pos_hint", {"center_y": 0.5})
        super().__init__(
            text=text, font_name=font_for(bold), font_size=spx(size),
            color=rgba(self._style["fg"]), size_hint_y=None,
            halign="center", valign="middle", **kw,
        )
        self.height = dp(height) if height else spx(size) * 1.55 + dp(14)
        if width is not None:
            self.size_hint_x = None
            self.width = dp(width)
        with self.canvas.before:
            self._color = Color(*rgba(self._style["bg"]))
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
        self.bind(pos=self._sync_rect, size=self._sync_rect)
        self.bind(state=self._on_state, disabled=self._on_state)
        if on_press is not None:
            self.bind(on_release=lambda *_: on_press())
        self._apply_colors()

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.ud[(id(self), "down")] = (touch.x, touch.y)
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if getattr(touch, "grab_current", None) is self:
            down = touch.ud.get((id(self), "down"))
            if down is not None:
                dx = touch.x - down[0]
                dy = touch.y - down[1]
                if (dx * dx + dy * dy) ** 0.5 > dp(12):
                    touch.ungrab(self)
                    touch.ud.pop(self, None)
                    try:
                        self._do_release()
                    except Exception:
                        pass
                    return True
        return super().on_touch_move(touch)

    def _sync_rect(self, *_args):
        r = max(0.0, min(self._radius, self.width / 2.0, self.height / 2.0))
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._rect.radius = [r]

    def _on_state(self, *_args):
        self._apply_colors()

    def _apply_colors(self):
        default = BTN_STYLES["secondary"]
        if self.disabled:
            bg = self._style.get("disabled_bg", default["disabled_bg"])
            fg = self._style.get("disabled_fg", default["disabled_fg"])
        elif self.state == "down":
            bg, fg = self._style["hover"], self._style["fg"]
        else:
            bg, fg = self._style["bg"], self._style["fg"]
        self._color.rgba = rgba(bg)
        self.color = rgba(fg)

    def set_style(self, style: dict[str, str] | None = None, kind: str | None = None):
        self._style = dict(style or BTN_STYLES.get(kind or "secondary", BTN_STYLES["secondary"]))
        self._apply_colors()

    def set_enabled(self, enabled: bool, text: str | None = None):
        if text is not None:
            self.text = text
        self.disabled = not enabled

    def reset_text(self, text: str):
        self.text = text


class AutoBtn(Btn):
    """Кнопка, ширина которой подстраивается под текст (для плашек-фильтров)."""

    def __init__(self, text: str = "", min_width: float = 46, **kw):
        self._min_width = dp(min_width)
        kw.setdefault("height", 34)
        super().__init__(text=text, **kw)
        self.size_hint_x = None
        self.width = self._min_width
        self.bind(texture_size=self._sync_auto_width)
        Clock.schedule_once(self._sync_auto_width, 0)

    def _sync_auto_width(self, *_args):
        tw = self.texture_size[0] if self.texture_size else 0
        self.width = max(tw + dp(22), self._min_width)


# ====================================================================== подписи
class WLabel(Label):
    """Label с переносом по словам и автоматической высотой."""

    def __init__(self, text: str = "", size: float = 12.5, bold: bool = False,
                 color: str | None = COLORS["text"], align: str = "left", **kw):
        kw.setdefault("halign", align)
        kw.setdefault("valign", "top")
        self._bold = bool(bold)
        self._min_size_sp = spx(size)
        super().__init__(text=text, font_name=font_for(bold), font_size=spx(size),
                         color=rgba(color or COLORS["text"]), size_hint_y=None, **kw)
        if "size_hint_x" not in kw:
            self.size_hint_x = 1
        self.bind(width=self._sync_width, texture_size=self._sync_height)
        self._sync_width()
        self._sync_height()

    def _sync_width(self, *_args):
        if self.width <= 0:
            return
        cur = self.text_size[0] if self.text_size else None
        if cur is None or abs(cur - self.width) > 0.5:
            self.text_size = (self.width, None)

    def _sync_height(self, *_args):
        self.height = max(self.texture_size[1], self._min_size_sp * 1.3)

    def set_text(self, text: str):
        self.text = text


class LineLabel(Label):
    """Однострочная подпись фиксированной высоты."""

    def __init__(self, text: str = "", size: float = 12, bold: bool = False,
                 color: str | None = COLORS["text"], align: str = "left", **kw):
        kw.setdefault("halign", align)
        kw.setdefault("valign", "middle")
        self._base_h = spx(size) * 1.55
        super().__init__(text=text, font_name=font_for(bold), font_size=spx(size),
                         color=rgba(color or COLORS["text"]), size_hint_y=None,
                         height=self._base_h, **kw)
        if "size_hint_x" not in kw:
            self.size_hint_x = 1
        self.bind(size=self._sync_size)
        self._sync_size()

    def _sync_size(self, *_args):
        self.text_size = (max(self.width, 1.0), max(self.height, 1.0))

    def set_text(self, text: str):
        self.text = text


class Chip(Label):
    """Небольшая плашка-ярлык с закруглённым фоном."""

    def __init__(self, text: str, fg: str | None = COLORS["text_soft"],
                 bg: str | None = COLORS["card2"], size: float = 10, bold: bool = True,
                 pad_h: float = 8, pad_v: float = 4, **kw):
        self._pad_h = dp(pad_h)
        self._pad_v = dp(pad_v)
        self._size_sp = spx(size)
        kw.setdefault("pos_hint", {"center_y": 0.5})
        super().__init__(text=text, font_name=font_for(bold), font_size=self._size_sp,
                         color=rgba(fg or COLORS["text_soft"]), halign="center", valign="middle",
                         size_hint=(None, None), **kw)
        self._bg = bg
        self.height = self._size_sp * 1.35 + self._pad_v * 2
        with self.canvas.before:
            self._color = Color(*rgba(bg))
            self._rect = RoundedRectangle(pos=(0, 0), size=(10, self.height), radius=[dp(6)])
        self.bind(texture_size=self._sync_size, pos=self._sync_size, size=self._sync_size)
        self._sync_size()

    def _sync_size(self, *_args):
        self.width = max(self.texture_size[0] + self._pad_h * 2, dp(18))
        self.height = self._size_sp * 1.35 + self._pad_v * 2
        self._rect.pos = self.pos
        self._rect.size = self.size

    def set_colors(self, fg: str | None = None, bg: str | None = None):
        if fg is not None:
            self.color = rgba(fg)
        if bg is not None:
            self._bg = bg
            self._color.rgba = rgba(bg)


class Bar(Widget):
    """Полоса прогресса/шкала (значение 0..100)."""

    value = NumericProperty(0.0)

    def __init__(self, value: float = 0.0, color: str | None = COLORS["accent"],
                 bg: str | None = COLORS["panel2"], thickness: float = 6, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("size_hint_x", 1)
        super().__init__(**kw)
        self.height = dp(thickness)
        self.value = float(value)
        self._bg = bg or COLORS["panel2"]
        self._color_hex = color or COLORS["accent"]
        self._radius = dp(max(1.0, thickness / 2.0))
        with self.canvas:
            self._bg_color = Color(*rgba(self._bg))
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
            self._fg_color = Color(*rgba(self._color_hex))
            self._fg_rect = RoundedRectangle(pos=self.pos, size=(0, self.height), radius=[self._radius])
        self.bind(pos=self._sync, size=self._sync, value=self._sync)
        self._sync()

    def _sync(self, *_args):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        frac = max(0.0, min(1.0, float(self.value) / 100.0))
        w = self.width * frac
        self._fg_rect.pos = self.pos
        self._fg_rect.size = (w, self.height)
        self._fg_rect.radius = [min(self._radius, w / 2.0)] if w > 0 else [0]

    def set_value(self, value: float, color: str | None = None):
        self.value = float(value)
        if color is not None:
            self._color_hex = color
            self._fg_color.rgba = rgba(color)


class Avatar(Widget):
    """Портрет Марты на Kivy Canvas."""

    def __init__(self, size: float = 84, **kw):
        side = dp(size)
        kw.setdefault("size_hint", (None, None))
        super().__init__(size=(side, side), **kw)
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        w, h = self.size
        if w <= 1 or h <= 1:
            return
        s = min(w, h) / 96.0
        ox, oy = self.x, self.y

        def rect(x0, y0, x1, y1):
            return ox + x0 * s, oy + h - y1 * s, (x1 - x0) * s, (y1 - y0) * s

        def pts(seq):
            out = []
            for x, y in seq:
                out.extend((ox + x * s, oy + h - y * s))
            return out

        with self.canvas:
            Color(*rgba("#f5b642"))
            Ellipse(pos=(ox, oy), size=(96 * s, 96 * s))
            Color(*rgba("#182b47"))
            x, y, ww, hh = rect(4, 4, 92, 92)
            Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#ffd479"))
            Line(ellipse=(x, y, ww, hh, 0, 360), width=max(1.0, 2.0 * s))
            Color(*rgba("#146b7a"))
            x, y, ww, hh = rect(12, 67, 84, 124)
            Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#f3e4cf"))
            Triangle(points=pts([(39, 67), (48, 82), (57, 67)]))
            Color(*rgba("#e8b48f"))
            Triangle(points=pts([(43, 68), (48, 77), (53, 68)]))
            Color(*rgba("#e7b590"))
            x, y, ww, hh = rect(42, 56, 54, 70)
            Rectangle(pos=(x, y), size=(ww, hh))
            Color(*rgba("#38272a"))
            x, y, ww, hh = rect(25, 13, 71, 64)
            Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#f7d3b4"))
            x, y, ww, hh = rect(31, 22, 65, 63)
            Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#f0c3a0"))
            for box in ((28, 38, 35, 48), (61, 38, 68, 48)):
                x, y, ww, hh = rect(*box)
                Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#38272a"))
            x, y, ww, hh = rect(28, 12, 68, 40)
            Ellipse(pos=(x, y), size=(ww, hh))
            Quad(points=pts([(28, 28), (37, 38), (34, 60), (25, 38)]))
            Quad(points=pts([(68, 28), (59, 38), (62, 60), (71, 38)]))
            x, y, ww, hh = rect(35, 17, 61, 35)
            Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#38272a"))
            Line(points=pts([(38, 37), (45, 36)]), width=max(1.0, 1.6 * s))
            Line(points=pts([(51, 36), (58, 37)]), width=max(1.0, 1.6 * s))
            Color(*rgba("#2b1e20"))
            for box in ((39, 40, 44, 45), (52, 40, 57, 45)):
                x, y, ww, hh = rect(*box)
                Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#ffffff"))
            for box in ((40.5, 41, 42.5, 43), (53.5, 41, 55.5, 43)):
                x, y, ww, hh = rect(*box)
                Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#f2a993"))
            for box in ((34, 47, 41, 51), (55, 47, 62, 51)):
                x, y, ww, hh = rect(*box)
                Ellipse(pos=(x, y), size=(ww, hh))
            Color(*rgba("#a34d43"))
            x, y, ww, hh = rect(43, 47, 53, 56)
            Line(ellipse=(x, y, ww, hh, 200, 340), width=max(1.0, 1.8 * s))
            Color(*rgba("#ffd479"))
            for box in ((29, 48, 33, 52), (63, 48, 67, 52), (59, 21, 67, 27)):
                x, y, ww, hh = rect(*box)
                Ellipse(pos=(x, y), size=(ww, hh))


# ====================================================================== списки и прокрутка
def _grabbed_slider(touch) -> bool:
    """True, если касание сейчас ведёт ползунок (его не нужно превращать в прокрутку)."""
    from kivy.uix.slider import Slider
    for ref in getattr(touch, "grab_list", []) or []:
        try:
            w = ref() if callable(ref) else ref
        except Exception:
            w = None
        if isinstance(w, Slider):
            return True
    cur = getattr(touch, "grab_current", None)
    return isinstance(cur, Slider)


class VScroll(Widget):
    """Вертикальная прокрутка: содержимое-колонка + перетаскивание и колесо мыши."""

    def __init__(self, padding=10, spacing: float = 8, max_content_width: float | None = None,
                 bg: str | None = None, border: str | None = None, radius: float = 0, **kw):
        kw.setdefault("size_hint", (1, 1))
        super().__init__(**kw)
        self._scroll = 0.0
        self._touch = None
        self._drag = False
        self._start_scroll = 0.0
        self._start_pos = 0.0
        self._max_content_width = max_content_width
        self._radius_base = dp(radius)
        with self.canvas.before:
            self._bg_color = Color(*(rgba(bg) if bg else (0, 0, 0, 0)))
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[0])
            self._border_color = Color(*(rgba(border) if border else (0, 0, 0, 0)))
            self._border_line = Line(rounded_rectangle=(0, 0, 1, 1, 0), width=dp(1))
            StencilPush()
            self._st_rect = Rectangle(pos=self.pos, size=self.size)
            StencilUse()
        with self.canvas.after:
            StencilUnUse()
            self._st_unrect = Rectangle(pos=self.pos, size=self.size)
            StencilPop()
        self.content = AutoBox(orientation="vertical", spacing=spacing, padding=padding)
        self.add_widget(self.content)
        self.content.bind(minimum_height=self._on_content)
        self.bind(pos=self._sync_layout, size=self._sync_layout)

    @property
    def scroll(self) -> float:
        return self._scroll

    @property
    def max_scroll(self) -> float:
        return max(0.0, float(self.content.height) - float(self.height))

    def _on_content(self, *_args):
        self._sync_layout()

    def _sync_layout(self, *_args):
        x, y, w, h = self.x, self.y, max(self.width, 1.0), max(self.height, 1.0)
        r = max(0.0, min(self._radius_base, w / 2.0, h / 2.0))
        self._bg_rect.pos = (x, y)
        self._bg_rect.size = (w, h)
        self._bg_rect.radius = [r]
        self._border_line.rounded_rectangle = (x, y, w, h, r)
        self._st_rect.pos = self.pos
        self._st_rect.size = self.size
        self._st_unrect.pos = self.pos
        self._st_unrect.size = self.size
        self.content.width = self._content_width()
        self._scroll = max(0.0, min(self.max_scroll, self._scroll))
        self._place()

    def _content_width(self) -> float:
        if self._max_content_width:
            return min(self.width, self._max_content_width)
        return self.width

    def _place(self):
        cw = self._content_width()
        self.content.width = cw
        self.content.x = self.x + (self.width - cw) / 2.0
        self.content.y = self.y + self.height - self.content.height + self._scroll
        self.content.do_layout()

    def set_scroll(self, value: float):
        self._scroll = max(0.0, min(self.max_scroll, float(value)))
        self._place()

    def scroll_by(self, delta: float):
        self.set_scroll(self._scroll + delta)

    def scroll_to_top(self):
        self.set_scroll(0.0)

    def on_touch_down(self, touch):
        if touch.is_mouse_scrolling:
            if not self.collide_point(*touch.pos):
                return False
            btn = getattr(touch, "button", "")
            if btn == "scrolldown":
                self.scroll_by(dp(70))
            elif btn == "scrollup":
                self.scroll_by(-dp(70))
            return True
        if not self.collide_point(*touch.pos):
            return False
        self._touch = touch
        self._drag = False
        self._start_scroll = self._scroll
        self._start_pos = touch.y
        super().on_touch_down(touch)
        touch.grab(self)
        return True

    def on_touch_move(self, touch):
        if self._touch is not touch:
            return super().on_touch_move(touch)
        if _grabbed_slider(touch):
            return super().on_touch_move(touch)
        dy = touch.y - self._start_pos
        if not self._drag and abs(dy) > dp(6):
            self._drag = True
        if self._drag:
            self.set_scroll(self._start_scroll - dy)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        dragged = False
        if self._touch is touch:
            self._touch = None
            dragged = self._drag
            self._drag = False
            touch.ungrab(self)
        res = super().on_touch_up(touch)
        return True if dragged else res


def make_scroll(padding: float = 10, spacing: float = 8) -> tuple[VScroll, BoxLayout]:
    sv = VScroll(padding=padding, spacing=spacing)
    return sv, sv.content


class ChipRow(Widget):
    """Горизонтальная прокручиваемая строка виджетов (плашек/кнопок)."""

    def __init__(self, items: Iterable[Widget] | None = None,
                 height: float = 36, spacing: float = 6, padding_x: float = 0, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("size_hint_x", 1)
        kw.setdefault("height", dp(height))
        super().__init__(**kw)
        self._scroll = 0.0
        self._touch = None
        self._drag = False
        self._start_scroll = 0.0
        self._start_pos = 0.0
        with self.canvas.before:
            StencilPush()
            self._st_rect = Rectangle(pos=self.pos, size=self.size)
            StencilUse()
        with self.canvas.after:
            StencilUnUse()
            self._st_unrect = Rectangle(pos=self.pos, size=self.size)
            StencilPop()
        self._box = BoxLayout(orientation="horizontal", size_hint=(None, None),
                              height=self.height, spacing=dp(spacing))
        self._box.padding = [dp(padding_x), 0, dp(padding_x), 0]
        self._box.bind(minimum_width=self._on_box_width)
        self.add_widget(self._box)
        self.bind(pos=self._sync_layout, size=self._sync_layout)
        if items:
            for widget in items:
                self._box.add_widget(widget)

    def _on_box_width(self, *_args):
        self._sync_layout()

    def _sync_layout(self, *_args):
        self._st_rect.pos = self.pos
        self._st_rect.size = self.size
        self._st_unrect.pos = self.pos
        self._st_unrect.size = self.size
        self._box.height = self.height
        max_scroll = max(0.0, float(self._box.width) - float(self.width))
        self._scroll = max(0.0, min(max_scroll, self._scroll))
        self._box.x = self.x - self._scroll
        self._box.y = self.y
        self._box.do_layout()

    def set_scroll(self, value: float):
        self._scroll = max(0.0, min(max(0.0, float(self._box.width) - float(self.width)), float(value)))
        self._sync_layout()

    def add_item(self, widget: Widget) -> Widget:
        self._box.add_widget(widget)
        return widget

    def clear_items(self):
        self._box.clear_widgets()

    def on_touch_down(self, touch):
        if touch.is_mouse_scrolling:
            if not self.collide_point(*touch.pos):
                return False
            if getattr(touch, "button", "") == "scrolldown":
                self.set_scroll(self._scroll + dp(60))
            elif getattr(touch, "button", "") == "scrollup":
                self.set_scroll(self._scroll - dp(60))
            return True
        if not self.collide_point(*touch.pos):
            return False
        self._touch = touch
        self._drag = False
        self._start_scroll = self._scroll
        self._start_pos = touch.x
        super().on_touch_down(touch)
        touch.grab(self)
        return True

    def on_touch_move(self, touch):
        if self._touch is not touch:
            return super().on_touch_move(touch)
        if _grabbed_slider(touch):
            return super().on_touch_move(touch)
        dx = touch.x - self._start_pos
        if not self._drag and abs(dx) > dp(6):
            self._drag = True
        if self._drag:
            self.set_scroll(self._start_scroll - dx)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        dragged = False
        if self._touch is touch:
            self._touch = None
            dragged = self._drag
            self._drag = False
            touch.ungrab(self)
        res = super().on_touch_up(touch)
        return True if dragged else res


# ====================================================================== заголовки и эффекты
def section_head(title: str, subtitle: str = "", title_size: float = 15.5) -> BoxLayout:
    box = vbox(spacing=1)
    box.add_widget(WLabel(title, size=title_size, bold=True, color=COLORS["text"]))
    if subtitle:
        box.add_widget(WLabel(subtitle, size=9.5, color=COLORS["muted"]))
    return box


def info_tile(label: str, value: str, sub: str = "", value_color: str | None = None,
              sub_color: str | None = None, value_size: float = 12.5,
              bg: str | None = COLORS["panel2"], border: str | None = COLORS["border"],
              padding=(9, 7, 9, 7), sub_size: float = 8.0, spacing: float = 1) -> Panel:
    """Плитка «подпись — значение — пояснение» с доступом к меткам (tile.value_label и т.д.)."""
    tile = Panel(bg=bg, border=border, radius=9, padding=list(padding), spacing=spacing)
    title_lbl = LineLabel(label, size=8.5, color=COLORS["muted"])
    tile.add_widget(title_lbl)
    value_lbl = WLabel(value, size=value_size, bold=True, color=value_color or COLORS["text"])
    tile.add_widget(value_lbl)
    sub_lbl = None
    if sub:
        sub_lbl = WLabel(sub, size=sub_size, color=sub_color or COLORS["dim"])
        tile.add_widget(sub_lbl)
    tile.title_label = title_lbl
    tile.value_label = value_lbl
    tile.sub_label = sub_lbl
    return tile


def stat_tile(label: str, value: str, sub: str = "", value_color: str | None = None,
              value_size: float = 12.5, bg: str | None = COLORS["panel2"],
              border: str | None = COLORS["border"], padding=(9, 7, 9, 7)) -> Panel:
    sub_color = COLORS["dim"] if value_color != COLORS["red"] else COLORS["red"]
    return info_tile(label, value, sub, value_color=value_color, sub_color=sub_color,
                     value_size=value_size, bg=bg, border=border, padding=padding)


def grid_container(cols: int, spacing: float = 5, **kw) -> GridLayout:
    grid = GridLayout(cols=cols, spacing=dp(spacing), size_hint_y=None, **kw)
    grid.bind(minimum_height=grid.setter("height"))
    return grid


def add_grid_tiles(grid: GridLayout, tiles: list[Widget], cols: int) -> None:
    for tile in tiles:
        grid.add_widget(tile)
    # Пустые ячейки в последнем ряду, чтобы сетка не растягивала последнюю плитку.
    rem = len(tiles) % cols
    if rem:
        for _ in range(cols - rem):
            grid.add_widget(Widget(size_hint_y=None, height=dp(1)))


EFFECT_ORDER = (
    "approval", "stability", "growth_base", "inflation", "unemployment",
    "treasury_pct", "debt_pp", "pc", "tax_rate", "spending_rate",
    "healthcare", "education", "infrastructure", "ecology", "security", "business",
)
NEGATIVE_GOOD = {"inflation", "unemployment", "debt_pp"}
NEUTRAL = {"tax_rate", "spending_rate"}


def effect_quality(key: str, value: float) -> int:
    if key in NEUTRAL or abs(value) < 1e-9:
        return 0
    good = value < 0 if key in NEGATIVE_GOOD else value > 0
    return 1 if good else -1


def effect_color(key: str, value: float) -> str:
    q = effect_quality(key, value)
    if q > 0:
        return COLORS["green"]
    if q < 0:
        return COLORS["red"]
    return COLORS["text_soft"]


def build_effects(effects: dict, gdp: float, modifier: dict | None = None,
                  size: float = 10.5, columns: int = 2) -> BoxLayout:
    """Список/сетка эффектов с цветными стрелками."""
    keys = [k for k in EFFECT_ORDER if k in effects]
    keys += [k for k in effects if k not in EFFECT_ORDER]
    shown = [k for k in keys if abs(float(effects[k])) >= 1e-9]
    box = vbox(spacing=3)
    if shown and columns > 1:
        grid = grid_container(columns, spacing=3)
        for key in shown:
            value = float(effects[key])
            text = effect_amount_text(key, value, gdp)
            q = effect_quality(key, value)
            mark = "▲" if q > 0 else ("▼" if q < 0 else "•")
            grid.add_widget(WLabel(f"{mark} {text}", size=size, bold=q != 0,
                                   color=effect_color(key, value)))
        add_grid_tiles(grid, [], columns) if False else None
        rem = len(shown) % columns if shown else 0
        if rem:
            for _ in range(columns - rem):
                grid.add_widget(Widget(size_hint_y=None, height=dp(1)))
        box.add_widget(grid)
    else:
        for key in shown:
            value = float(effects[key])
            text = effect_amount_text(key, value, gdp)
            q = effect_quality(key, value)
            mark = "▲" if q > 0 else ("▼" if q < 0 else "•")
            box.add_widget(WLabel(f"{mark} {text}", size=size, bold=q != 0,
                                  color=effect_color(key, value)))
    if modifier:
        box.add_widget(WLabel(describe_modifier(modifier, gdp), size=size - 0.5,
                              bold=True, color=COLORS["blue"]))
    if not shown and not modifier:
        box.add_widget(WLabel("Без немедленных эффектов", size=size, color=COLORS["dim"]))
    return box


# ====================================================================== уведомления
class Toast(Panel):
    """Всплывающее сообщение внизу экрана."""

    def __init__(self, message: str, kind: str = "info", **kw):
        bg, fg, border = TOAST_STYLES.get(kind, TOAST_STYLES["info"])
        super().__init__(bg=bg, border=border, radius=13, padding=(14, 10, 14, 10),
                         spacing=0, size_hint=(None, None), **kw)
        self._bg, self._fg, self._border = bg, fg, border
        self.label = WLabel(message, size=11.5, bold=True, color=fg, align="center")
        self.label.halign = "center"
        self.add_widget(self.label)
