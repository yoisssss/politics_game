"""Небольшие анимации для tkinter-интерфейса (без внешних зависимостей)."""

from __future__ import annotations

import time
from typing import Callable


def blend_hex(color_a: str, color_b: str, t: float) -> str:
    """Смешивает два hex-цвета: t=0 — color_a, t=1 — color_b."""
    t = max(0.0, min(1.0, float(t)))
    a = tuple(int(color_a[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(color_b[i:i + 2], 16) for i in (1, 3, 5))
    mixed = tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
    return "#{:02x}{:02x}{:02x}".format(*mixed)


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 3


def ease_out_quad(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 2


def ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


class Tween:
    """Покадровая анимация через widget.after с поддержкой отмены."""

    def __init__(self, widget, duration_ms: int, on_frame: Callable[[float], None],
                 on_done: Callable[[], None] | None = None,
                 ease: Callable[[float], float] | None = None, fps: int = 60):
        self.widget = widget
        self.duration = max(1, int(duration_ms))
        self.on_frame = on_frame
        self.on_done = on_done
        self.ease = ease or ease_out_cubic
        self.interval = max(8, int(1000 / max(1, fps)))
        self._start = time.perf_counter()
        self._after = None
        self.cancelled = False
        try:
            self._after = widget.after(1, self._tick)
        except Exception:
            self.cancelled = True

    def _tick(self):
        self._after = None
        if self.cancelled:
            return
        try:
            if not self.widget.winfo_exists():
                return
        except Exception:
            return
        raw = min(1.0, (time.perf_counter() - self._start) * 1000.0 / self.duration)
        try:
            self.on_frame(self.ease(raw))
        except Exception:
            return
        if raw >= 1.0:
            if self.on_done is not None:
                try:
                    self.on_done()
                except Exception:
                    pass
            return
        try:
            self._after = self.widget.after(self.interval, self._tick)
        except Exception:
            self._after = None

    def cancel(self):
        self.cancelled = True
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except Exception:
                pass
            self._after = None


def replace_tween(owner, attr: str, widget, duration_ms: int,
                  on_frame: Callable[[float], None],
                  on_done: Callable[[], None] | None = None,
                  ease: Callable[[float], float] | None = None) -> Tween:
    """Отменяет предыдущую анимацию из owner.<attr> и запускает новую."""
    old = getattr(owner, attr, None)
    if old is not None:
        try:
            old.cancel()
        except Exception:
            pass
    tween = Tween(widget, duration_ms, on_frame, on_done=on_done, ease=ease)
    setattr(owner, attr, tween)
    return tween


def fade_window_in(win, duration_ms: int = 180) -> Tween | None:
    """Мягкое появление окна Toplevel через прозрачность (если ОС поддерживает)."""
    try:
        win.attributes("-alpha", 0.0)
    except Exception:
        return None

    def frame(t: float):
        try:
            win.attributes("-alpha", max(0.0, min(1.0, t)))
        except Exception:
            pass

    def finish():
        try:
            win.attributes("-alpha", 1.0)
        except Exception:
            pass

    return Tween(win, duration_ms, frame, on_done=finish, ease=ease_out_cubic)
