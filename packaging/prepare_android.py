"""Готовит исходники Android-сборки в android/src.

Копирует чистые (без tkinter) модули движка из app/ в android/src/app и
синхронизирует версию в android/buildozer.spec с app.__version__.
Запускается локально (для тестов Kivy) и в GitHub Actions перед Buildozer.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Только модули, не зависящие от tkinter: общие для десктопа и Android.
PURE_APP_MODULES = [
    "__init__.py",
    "countries.py",
    "decrees.py",
    "documents.py",
    "engine.py",
    "warfare.py",
    "geo.py",
    "world_data.py",
    "utils.py",
    "theme.py",
]


def prepare(verbose: bool = True) -> None:
    src = ROOT / "app"
    dst = ROOT / "android" / "src" / "app"
    dst.mkdir(parents=True, exist_ok=True)
    for name in PURE_APP_MODULES:
        shutil.copy2(src / name, dst / name)
        if verbose:
            print(f"copy app/{name} -> android/src/app/{name}")

    from app import __version__

    spec_path = ROOT / "android" / "buildozer.spec"
    spec = spec_path.read_text(encoding="utf-8")
    new_spec, count = re.subn(r"(?m)^version\s*=\s*.*$", f"version = {__version__}", spec)
    if count != 1:
        raise SystemExit("buildozer.spec: не найдена строка 'version = ...'")
    if new_spec != spec:
        spec_path.write_text(new_spec, encoding="utf-8", newline="\n")
        if verbose:
            print(f"buildozer.spec: version = {__version__}")
    elif verbose:
        print(f"buildozer.spec: version уже {__version__}")


if __name__ == "__main__":
    prepare()
