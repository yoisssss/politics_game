"""График динамики показателей на Kivy Canvas."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Mesh, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from app.utils import ru_number, short_month_label
from .textures import draw_text
from .theme import CHART_GRID, COLORS, rgba
from .widgets import blend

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


class ChartWidget(Widget):
    """Линейный график показателя за каденцию."""

    def __init__(self, history: list[dict], metric: str = "gdp", **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(215))
        super().__init__(**kw)
        self.history = [dict(row) for row in history]
        self.metric = metric if metric in CHART_INFO else "gdp"
        self.opacity = 0.0
        self._faded_in = False
        self.bind(pos=self._redraw, size=self._redraw)
        Clock.schedule_once(self._redraw, 0)

    def _redraw(self, *_args):
        self.canvas.clear()
        w, h = self.size
        if w < dp(120) or h < dp(80):
            return
        if not self._faded_in:
            self._faded_in = True
            Animation(opacity=1.0, d=0.34, t="out_quad").start(self)
        ox, oy = self.x, self.y
        _, unit, color, digits = CHART_INFO[self.metric]
        values = [float(row.get(self.metric, 0.0)) for row in self.history]
        n = len(values)
        if n == 0:
            return

        left, right, top, bottom = dp(38), dp(10), dp(16), dp(22)
        x0 = ox + left
        y0 = oy + bottom
        pw = max(dp(20), w - left - right)
        ph = max(dp(20), h - top - bottom)

        vmin, vmax = min(values), max(values)
        if self.metric in ("approval", "stability"):
            lo, hi = 0.0, 100.0
        else:
            span = max(vmax - vmin, abs(vmax) * 0.04, 1.0)
            lo = vmin - span * 0.22
            hi = vmax + span * 0.22
            if self.metric in ("debt", "gdp") and vmin > 0:
                lo = max(0.0, min(lo, vmin * 0.92))
            if self.metric == "inflation" and vmin >= 0:
                lo = max(0.0, lo)
        if abs(hi - lo) < 1e-9:
            hi = lo + 1.0

        def ypos(v: float) -> float:
            return y0 + ph * (v - lo) / (hi - lo)

        def xpos(i: int) -> float:
            if n <= 1:
                return x0 + pw / 2.0
            return x0 + pw * i / (n - 1)

        # Горизонтальная сетка и подписи оси Y.
        for k in range(4):
            val = lo + (hi - lo) * k / 3.0
            y = ypos(val)
            self.canvas.add(Color(*rgba(CHART_GRID)))
            self.canvas.add(Line(points=[x0, y, x0 + pw, y], width=1))
            label_val = (f"{val:.0f}" if (hi - lo) >= 8 or self.metric in ("approval", "stability")
                         else f"{val:.1f}".replace(".", ","))
            draw_text(self.canvas, label_val, x0 - dp(5), y, size=7.5,
                      color=COLORS["dim"], anchor="rm")

        # Вертикальные линии у начала годов и подписи оси X.
        tick_indices = sorted(set([0, n - 1] + [i for i, row in enumerate(self.history)
                                               if row.get("turn") in (12, 24, 36)]))
        if n > 1:
            for i in tick_indices:
                x = xpos(i)
                row = self.history[i]
                turn = int(row.get("turn", 0))
                if turn in (12, 24, 36):
                    self.canvas.add(Color(*rgba(CHART_GRID)))
                    self.canvas.add(Line(points=[x, y0, x, y0 + ph], width=1))
                label = "Старт" if turn == 0 else short_month_label(turn)
                align = "lb" if i == 0 else ("rb" if i == n - 1 else "cb")
                lx = x if i == 0 else (x if i == n - 1 else x)
                label_color = COLORS["muted"] if i in (0, n - 1) else COLORS["dim"]
                draw_text(self.canvas, label, lx, oy + dp(2), size=7.5,
                          color=label_color, anchor=align)

        if n == 1:
            cx, cy = xpos(0), ypos(values[0])
            self.canvas.add(Color(*rgba(color)))
            self.canvas.add(Ellipse(pos=(cx - dp(4), cy - dp(4)), size=(dp(8), dp(8))))
            draw_text(self.canvas, "Старт. Завершите месяц, чтобы увидеть динамику",
                      x0 + pw / 2.0, cy + dp(12), size=8,
                      color=COLORS["muted"], anchor="cb")
            return

        points = [(xpos(i), ypos(v)) for i, v in enumerate(values)]

        # Заливка под графиком (треугольники).
        fill_color = blend(COLORS["panel"], color, 0.16)
        verts: list[float] = []
        base_y = y0
        for i in range(n - 1):
            ax, ay = points[i]
            bx, by = points[i + 1]
            verts.extend([ax, base_y, ax, ay, bx, by])
            verts.extend([ax, base_y, bx, by, bx, base_y])
        self.canvas.add(Color(*rgba(fill_color)))
        self.canvas.add(Mesh(vertices=verts, mode="triangles", fmt=[("vPosition", 2, "float")]))

        coords = [c for point in points for c in point]
        self.canvas.add(Color(*rgba(color)))
        self.canvas.add(Line(points=coords, width=dp(1.8)))

        step = max(1, n // 16)
        for i, (x, y) in enumerate(points):
            if i % step == 0 or i == n - 1:
                r = dp(3.5) if i == n - 1 else dp(2.2)
                self.canvas.add(Color(*rgba(color)))
                self.canvas.add(Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r)))
                if i == n - 1:
                    self.canvas.add(Color(*rgba(COLORS["text"])))
                    self.canvas.add(Line(circle=(x, y, r), width=1))
