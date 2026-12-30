"""Точка входа в игру «Кабинет министров».

Запуск:  python main.py
"""

from __future__ import annotations

import sys


def main() -> int:
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print("Не найден tkinter. Установите Python с поддержкой tkinter (например, с python.org).")
        return 1
    try:
        from app.screens import App
    except Exception as exc:  # pragma: no cover - диагностика при старте
        print(f"Не удалось загрузить игру: {exc}")
        raise
    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
