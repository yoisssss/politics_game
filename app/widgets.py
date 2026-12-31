"""Переиспользуемые виджеты интерфейса."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .anim import blend_hex, replace_tween
from .theme import COLORS, f

BUTTON_STYLES = {
    "primary": {"bg": COLORS["accent"], "hover": COLORS["accent_hover"], "fg": COLORS["accent_text"],
                "disabled_bg": "#5a4a25", "disabled_fg": "#b8a57c"},
    "secondary": {"bg": COLORS["card"], "hover": COLORS["card_hover"], "fg": COLORS["text"],
                  "disabled_bg": "#1a2638", "disabled_fg": COLORS["dim"]},
    "ghost": {"bg": COLORS["panel"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
              "disabled_bg": COLORS["panel"], "disabled_fg": COLORS["dim"]},
    "blue": {"bg": "#1f6fb2", "hover": "#2b86cf", "fg": "#ffffff",
             "disabled_bg": "#1b3550", "disabled_fg": "#6f8ba6"},
    "success": {"bg": "#1b7f5c", "hover": "#239b71", "fg": "#ffffff",
                "disabled_bg": "#1c3b34", "disabled_fg": "#6f958a"},
    "danger": {"bg": "#9b3535", "hover": "#bd4444", "fg": "#ffffff",
               "disabled_bg": "#422629", "disabled_fg": "#9a7c7f"},
    "dark": {"bg": COLORS["panel2"], "hover": COLORS["card"], "fg": COLORS["text_soft"],
             "disabled_bg": COLORS["panel2"], "disabled_fg": COLORS["dim"]},
}


class Btn(tk.Button):
    """Плоская кнопка с hover-эффектом и поддержкой отключения."""

    def __init__(self, parent, text: str, command: Callable | None = None, kind: str = "secondary",
                 size: int = 10, bold: bool = False, padx: int = 14, pady: int = 7, **kwargs):
        self.kind = kind
        self._style = BUTTON_STYLES[kind]
        super().__init__(
            parent, text=text, command=command, bg=self._style["bg"], fg=self._style["fg"],
            activebackground=self._style["hover"], activeforeground=self._style["fg"],
            disabledforeground=self._style["disabled_fg"], relief="flat", bd=0,
            highlightthickness=0, cursor="hand2", padx=padx, pady=pady,
            font=f(size, "bold" if bold else "normal"), takefocus=0, **kwargs,
        )
        self._enabled = True
        self._bg_tween = None
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _cancel_bg_tween(self):
        if self._bg_tween is not None:
            try:
                self._bg_tween.cancel()
            except Exception:
                pass
            self._bg_tween = None

    def _animate_bg(self, target_hex: str):
        if self._bg_tween is not None:
            try:
                self._bg_tween.cancel()
            except Exception:
                pass
        try:
            start_hex = self.cget("bg")
        except Exception:
            start_hex = target_hex
        if start_hex == target_hex:
            try:
                self.configure(bg=target_hex)
            except Exception:
                pass
            return

        def frame(t: float):
            try:
                self.configure(bg=blend_hex(start_hex, target_hex, t))
            except Exception:
                pass

        self._bg_tween = replace_tween(self, "_bg_tween", self, 130, frame)

    def _on_enter(self, _event=None):
        if self._enabled:
            self._animate_bg(self._style["hover"])

    def _on_leave(self, _event=None):
        if self._enabled:
            self._animate_bg(self._style["bg"])

    def set_enabled(self, enabled: bool, text: str | None = None):
        self._enabled = bool(enabled)
        self._cancel_bg_tween()
        if text is not None:
            self.configure(text=text)
        if enabled:
            self.configure(state="normal", bg=self._style["bg"], fg=self._style["fg"], cursor="hand2")
        else:
            self.configure(state="disabled", bg=self._style["disabled_bg"], fg=self._style["disabled_fg"],
                           cursor="arrow")

    def reset_text(self, text: str, kind: str | None = None):
        if kind is not None and kind in BUTTON_STYLES:
            self.kind = kind
            self._style = BUTTON_STYLES[kind]
        self._enabled = True
        self._cancel_bg_tween()
        self.configure(text=text, state="normal", bg=self._style["bg"], fg=self._style["fg"], cursor="hand2")


class ScrollFrame(tk.Frame):
    """Вертикально прокручиваемая область; колесо мыши обрабатывает приложение."""

    def __init__(self, parent, bg: str = COLORS["bg"], **kwargs):
        super().__init__(parent, bg=bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                       style="Dark.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def _on_inner_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)

    def on_mousewheel(self, delta: int):
        if self.inner.winfo_height() <= self.canvas.winfo_height():
            return
        self.canvas.yview_scroll(delta, "units")

    def scroll_to_top(self):
        self.canvas.yview_moveto(0.0)

    def refresh(self):
        self.inner.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def clear(self):
        for child in self.inner.winfo_children():
            child.destroy()


class Bar(tk.Canvas):
    """Горизонтальный индикатор 0..100."""

    def __init__(self, parent, width: int = 220, height: int = 8, value: float = 0.0,
                 color: str = COLORS["accent"], bg: str = COLORS["panel"],
                 track: str = "#0a1424", animate_in: bool = False, **kwargs):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self._value = max(0.0, min(100.0, float(value)))
        self._shown = 0.0 if animate_in else self._value
        self._color = color
        self._track = track
        self._height = height
        self._anim_tween = None
        self.bind("<Configure>", lambda _e=None: self._draw())
        if animate_in and self._value > 0.0:
            self.after(30, lambda: self.set(self._value, animate=True))

    def set(self, value: float, color: str | None = None, animate: bool = True):
        target = max(0.0, min(100.0, float(value)))
        self._value = target
        if color:
            self._color = color
        if self._anim_tween is not None:
            try:
                self._anim_tween.cancel()
            except Exception:
                pass
            self._anim_tween = None
        start = self._shown
        if not animate or abs(target - start) < 0.05:
            self._shown = target
            self._draw()
            return

        def frame(t: float):
            self._shown = start + (target - start) * t
            try:
                if self.winfo_exists():
                    self._draw()
            except Exception:
                pass

        self._anim_tween = replace_tween(self, "_anim_tween", self, 340, frame)

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), int(self["width"]))
        h = self._height
        self.create_rectangle(0, 0, w, h, fill=self._track, outline="")
        fill_w = int(w * self._shown / 100.0)
        if fill_w > 0:
            self.create_rectangle(0, 0, max(fill_w, 3), h, fill=self._color, outline="")


def draw_avatar(canvas: tk.Canvas, size: int = 96):
    """Рисует портрет Марты на Canvas."""
    canvas.delete("all")
    s = size / 96.0
    canvas.configure(width=size, height=size, bg=COLORS["panel"], highlightthickness=0, bd=0)

    def c(x):  # масштабирование координат
        return x * s

    canvas.create_oval(c(0), c(0), c(96), c(96), fill="#f5b642", outline="")
    canvas.create_oval(c(4), c(4), c(92), c(92), fill="#182b47", outline="#ffd479", width=max(1, int(2 * s)))
    # плечи и воротник
    canvas.create_oval(c(12), c(67), c(84), c(124), fill="#146b7a", outline="")
    canvas.create_polygon(c(39), c(67), c(48), c(82), c(57), c(67), fill="#f3e4cf", outline="")
    canvas.create_polygon(c(43), c(68), c(48), c(77), c(53), c(68), fill="#e8b48f", outline="")
    # шея
    canvas.create_rectangle(c(42), c(56), c(54), c(70), fill="#e7b590", outline="")
    # волосы (задний слой)
    canvas.create_oval(c(25), c(13), c(71), c(64), fill="#38272a", outline="")
    # лицо
    canvas.create_oval(c(31), c(22), c(65), c(63), fill="#f7d3b4", outline="")
    # уши
    canvas.create_oval(c(28), c(38), c(35), c(48), fill="#f0c3a0", outline="")
    canvas.create_oval(c(61), c(38), c(68), c(48), fill="#f0c3a0", outline="")
    # волосы (передний слой)
    canvas.create_oval(c(28), c(12), c(68), c(40), fill="#38272a", outline="")
    canvas.create_polygon(c(28), c(28), c(37), c(38), c(34), c(60), c(27), c(50), c(25), c(38),
                          fill="#38272a", outline="")
    canvas.create_polygon(c(68), c(28), c(59), c(38), c(62), c(60), c(69), c(50), c(71), c(38),
                          fill="#38272a", outline="")
    # чёлка
    canvas.create_oval(c(35), c(17), c(61), c(35), fill="#38272a", outline="")
    # брови
    canvas.create_line(c(38), c(37), c(45), c(36), fill="#38272a", width=max(1, int(1.6 * s)))
    canvas.create_line(c(51), c(36), c(58), c(37), fill="#38272a", width=max(1, int(1.6 * s)))
    # глаза
    canvas.create_oval(c(39), c(40), c(44), c(45), fill="#2b1e20", outline="")
    canvas.create_oval(c(52), c(40), c(57), c(45), fill="#2b1e20", outline="")
    canvas.create_oval(c(40.5), c(41), c(42.5), c(43), fill="#ffffff", outline="")
    canvas.create_oval(c(53.5), c(41), c(55.5), c(43), fill="#ffffff", outline="")
    # румянец
    canvas.create_oval(c(34), c(47), c(41), c(51), fill="#f2a993", outline="")
    canvas.create_oval(c(55), c(47), c(62), c(51), fill="#f2a993", outline="")
    # улыбка
    canvas.create_arc(c(43), c(47), c(53), c(56), start=200, extent=140, style="arc",
                      outline="#a34d43", width=max(1, int(1.8 * s)))
    # серьги
    canvas.create_oval(c(29), c(48), c(33), c(52), fill="#ffd479", outline="")
    canvas.create_oval(c(63), c(48), c(67), c(52), fill="#ffd479", outline="")
    # заколка
    canvas.create_oval(c(59), c(21), c(67), c(27), fill="#f5b642", outline="")


def autowrap(label: tk.Label, container: tk.Widget, padding: int = 40, min_wrap: int = 140):
    """Автоматически подбирает wraplength под ширину контейнера."""
    def _on_configure(event):
        # Контейнер может пережить подпись (например, при перерисовке вкладки),
        # поэтому сначала убеждаемся, что виджет ещё существует.
        try:
            if not label.winfo_exists():
                return
            wrap = max(min_wrap, event.width - padding)
            if int(label.cget("wraplength") or 0) != wrap:
                label.configure(wraplength=wrap)
        except tk.TclError:
            return
    container.bind("<Configure>", _on_configure, add="+")
    return label


def chip(parent, text: str, fg: str = COLORS["text_soft"], bg: str = COLORS["card2"],
         size: int = 8, bold: bool = True, padx: int = 8, pady: int = 3) -> tk.Label:
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=f(size, "bold" if bold else "normal"),
                    padx=padx, pady=pady)


def setup_ttk_styles(root: tk.Tk):
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("Dark.Vertical.TScrollbar", gripcount=0, background=COLORS["card"],
                    darkcolor=COLORS["card"], lightcolor=COLORS["card"], troughcolor=COLORS["panel"],
                    bordercolor=COLORS["panel"], arrowcolor=COLORS["muted"], width=10)
    style.map("Dark.Vertical.TScrollbar", background=[("active", COLORS["border_light"])])
    style.configure("Countries.Treeview", background=COLORS["panel"], fieldbackground=COLORS["panel"],
                    foreground=COLORS["text"], rowheight=33, borderwidth=0, font=f(10))
    style.map("Countries.Treeview", background=[("selected", COLORS["accent"])],
              foreground=[("selected", COLORS["accent_text"])])
    style.configure("Countries.Treeview.Heading", background=COLORS["panel2"], foreground=COLORS["muted"],
                    font=f(8, "bold"), relief="flat", borderwidth=0, padding=(6, 7))
    style.map("Countries.Treeview.Heading", background=[("active", COLORS["card"])])
    style.layout("Countries.Treeview", [("Countries.Treeview.treearea", {"sticky": "nswe"})])
    for name in ("Dark.Horizontal.TScale", "Budget.Horizontal.TScale"):
        style.configure(name, background=COLORS["panel"], troughcolor="#0a1424",
                        bordercolor=COLORS["border"], lightcolor=COLORS["accent"],
                        darkcolor=COLORS["accent_dark"], gripcount=0)
        style.map(name, background=[("active", COLORS["accent_hover"])],
                  troughcolor=[("active", "#0d1a2d")])
