"""Kivy-приложение «Кабинет министров» (Android и настольные ОС)."""

from __future__ import annotations

import os

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.floatlayout import FloatLayout

from app.engine import GameError, GameState
from app.theme import COLORS
from . import overlays
from .game import GameScreen
from .start import CountrySelectScreen
from .texts import leader_intro
from .theme import register_fonts, rgba
from .widgets import Toast, window_is_wide


class KabinApp(App):
    title = "Кабинет министров"

    def build(self):
        Window.clearcolor = rgba(COLORS["bg"])
        fonts_dir = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "..", "data", "fonts"))
        register_fonts(fonts_dir)

        self.root_box = FloatLayout(size_hint=(1, 1))
        self.screen_holder = FloatLayout(size_hint=(1, 1))
        self.modal_layer = FloatLayout(size_hint=(1, 1))
        self.toast_layer = FloatLayout(size_hint=(1, 1))
        self.root_box.add_widget(self.screen_holder)
        self.root_box.add_widget(self.toast_layer)
        self.root_box.add_widget(self.modal_layer)

        self.save_path = os.path.join(self.user_data_dir, "savegame.json")
        env_path = os.environ.get("KABIN_SAVE_PATH")
        if env_path:
            self.save_path = env_path
        self.state: GameState | None = None
        self.screen = None
        self._modals: list = []
        self._toast = None
        self._toast_event = None
        self._toast_entering = False
        self._resize_event = None
        self._wide = window_is_wide()

        Window.bind(on_resize=self._on_window_resize)
        Window.bind(on_keyboard=self._on_keyboard)
        self.root_box.bind(size=self._on_root_size)

        self.show_country_select()
        return self.root_box

    # ------------------------------------------------------------------ экраны
    def _swap_screen(self, screen):
        if self.screen is not None:
            try:
                self.screen_holder.remove_widget(self.screen)
            except Exception:
                pass
        self.screen = screen
        self.screen_holder.add_widget(screen)
        screen.opacity = 0.0
        Animation(opacity=1.0, d=0.22, t="out_quad").start(screen)

    def _clear_modals(self):
        for modal in list(self._modals):
            self.close_modal(modal)

    def show_country_select(self):
        self.state = None
        self._clear_modals()
        self._wide = window_is_wide()
        self._swap_screen(CountrySelectScreen(self))

    def start_new_game(self, country_id: str):
        try:
            state = GameState(country_id)
        except Exception as exc:  # pragma: no cover - защита от неожиданностей
            self.toast(f"Не удалось начать партию: {exc}", "error")
            return
        self.state = state
        self.save_game()
        self._open_game_screen()
        self.toast(f"{leader_intro(state.country)} Удачи, шеф!", "info")

    def continue_game(self):
        if not os.path.exists(self.save_path):
            self.toast("Сохранение не найдено.", "warning")
            return
        try:
            state = GameState.load(self.save_path)
        except GameError as exc:
            self.toast(f"Не удалось загрузить: {exc}", "error")
            return
        self.state = state
        self._open_game_screen()
        self.toast("Партия загружена. Продолжаем!", "success")

    def load_from_menu(self):
        if not os.path.exists(self.save_path):
            self.toast("Сохранение не найдено.", "warning")
            return
        overlays.show_confirm(
            self, "Загрузить сохранение?",
            "Текущая партия будет заменена последним сохранением.",
            yes="Загрузить", no="Отмена", on_yes=self._do_load,
        )

    def _do_load(self):
        try:
            state = GameState.load(self.save_path)
        except GameError as exc:
            self.toast(f"Не удалось загрузить: {exc}", "error")
            return
        self.state = state
        self._open_game_screen()
        self.toast("Партия загружена.", "success")

    def _open_game_screen(self):
        self._clear_modals()
        self._wide = window_is_wide()
        self._swap_screen(GameScreen(self, self.state))

    def on_final_action(self, action: str):
        if action == "exit":
            self.stop()
        else:
            self.show_country_select()

    def show_rules(self):
        return overlays.show_rules(self)

    # ------------------------------------------------------------------ сохранение
    def save_game(self):
        if self.state is None or self.state.game_over:
            return
        try:
            folder = os.path.dirname(self.save_path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            self.state.save(self.save_path)
        except Exception:
            self.toast("Не удалось сохранить игру: нет доступа к хранилищу.", "error")

    def clear_save(self):
        try:
            if os.path.exists(self.save_path):
                os.remove(self.save_path)
        except OSError:
            pass

    # ------------------------------------------------------------------ модальные окна
    def open_modal(self, modal):
        modal.size_hint = (1, 1)
        modal.pos = self.modal_layer.pos
        modal.size = self.modal_layer.size
        self._modals.append(modal)
        self.modal_layer.add_widget(modal)
        modal.opacity = 0.0
        Animation(opacity=1.0, d=0.2, t="out_quad").start(modal)

    def close_modal(self, modal):
        if modal in self._modals:
            self._modals.remove(modal)
        try:
            Animation.cancel_all(modal)
        except Exception:
            pass
        try:
            self.modal_layer.remove_widget(modal)
        except Exception:
            pass

    # ------------------------------------------------------------------ уведомления
    def toast(self, message: str, kind: str = "info", duration: float = 4.4):
        if self._toast is not None:
            old = self._toast
            self._toast = None
            try:
                Animation.cancel_all(old)
            except Exception:
                pass
            try:
                self.toast_layer.remove_widget(old)
            except Exception:
                pass
        if self._toast_event is not None:
            try:
                self._toast_event.cancel()
            except Exception:
                pass
            self._toast_event = None
        widget = Toast(message, kind=kind)
        self._toast = widget
        self.toast_layer.add_widget(widget)
        self._place_toast()
        target_y = widget.y
        widget.y = target_y - dp(38)
        widget.opacity = 0.0
        self._toast_entering = True

        def _entered(*_a, w=widget):
            if self._toast is w:
                self._toast_entering = False
                w.opacity = 1.0
                w.y = self.root_box.y + dp(16)

        anim = Animation(y=target_y, opacity=1.0, d=0.24, t="out_cubic")
        anim.bind(on_complete=_entered)
        anim.start(widget)
        self._toast_event = Clock.schedule_once(lambda _dt: self._hide_toast(), float(duration))

    def _place_toast(self, *_args):
        toast = self._toast
        if toast is None:
            return
        w = max(dp(150), min(self.root_box.width - dp(24), dp(520)))
        toast.width = w
        toast.x = self.root_box.x + (self.root_box.width - w) / 2.0
        if not self._toast_entering:
            toast.y = self.root_box.y + dp(16)

    def _remove_toast_widget(self, widget):
        if self._toast is widget:
            return
        try:
            self.toast_layer.remove_widget(widget)
        except Exception:
            pass

    def _hide_toast(self, *_args):
        self._toast_event = None
        widget = self._toast
        self._toast = None
        self._toast_entering = False
        if widget is None:
            return
        try:
            Animation.cancel_all(widget)
        except Exception:
            pass
        anim = Animation(y=widget.y - dp(38), opacity=0.0, d=0.18, t="in_quad")
        anim.bind(on_complete=lambda *_a, w=widget: self._remove_toast_widget(w))
        anim.start(widget)

    # ------------------------------------------------------------------ размеры и клавиши
    def _on_root_size(self, *_args):
        self._place_toast()

    def _on_window_resize(self, _window, _width, _height):
        if self._resize_event is not None:
            try:
                self._resize_event.cancel()
            except Exception:
                pass
        self._resize_event = Clock.schedule_once(self._check_resize, 0.12)

    def _check_resize(self, _dt=None):
        self._resize_event = None
        self._place_toast()
        wide = window_is_wide()
        if wide != self._wide:
            self._wide = wide
            if self.screen is not None and hasattr(self.screen, "rebuild_for_width"):
                try:
                    self.screen.rebuild_for_width()
                except Exception:
                    pass

    def on_pause(self):
        if self.state is not None and not self.state.game_over:
            self.save_game()
        return True

    def on_resume(self):
        self._check_resize()

    def _on_keyboard(self, _window, key, _scancode, _codepoint, _modifiers):
        if key == 27:  # Esc / кнопка «Назад» на Android
            if self._modals:
                self.close_modal(self._modals[-1])
                return True
            if isinstance(self.screen, GameScreen):
                self.screen._open_menu()
                return True
        return False
