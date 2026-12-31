"""Точка входа Android-версии «Кабинета министров» (Kivy + Buildozer)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mobui.app import KabinApp  # noqa: E402

if __name__ == "__main__":
    KabinApp().run()
