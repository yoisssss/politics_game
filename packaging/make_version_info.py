"""Генерирует ресурс версии Windows для PyInstaller.

Запуск:  python packaging/make_version_info.py build/version_info.txt
Версия берётся из app/__init__.py (__version__).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402  (лёгкий модуль: только строка версии)


def build_version_info(version: str) -> str:
    parts = [int(p) for p in version.split(".") if p.isdigit()][:4]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts)
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'yoisssss'),
          StringStruct('FileDescription', 'Кабинет министров — симулятор государственного управления'),
          StringStruct('FileVersion', '{version}'),
          StringStruct('InternalName', 'KabinMinistrov'),
          StringStruct('OriginalFilename', 'KabinMinistrov.exe'),
          StringStruct('ProductName', 'Кабинет министров'),
          StringStruct('ProductVersion', '{version}')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "version_info.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_version_info(app.__version__), encoding="utf-8")
    print(f"version_info: {out} (version {app.__version__})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
