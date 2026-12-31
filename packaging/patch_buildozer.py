"""Обход бага Buildozer с pre-release build-tools.

`sdkmanager --list` показывает, например, `build-tools;38.0.0-rc2`, а Buildozer
превращает имя пакета в `packaging.version.Version("38.0.0rc2")` и затем
передаёт в sdkmanager уже `build-tools;38.0.0rc2` — такого пакета нет, и
установка SDK падает с «Failed to find package». Патч пропускает
pre-release версии при выборе последних build-tools, оставляя стабильные.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

MARKER = "if parsed.is_prerelease:"


def main() -> int:
    spec = importlib.util.find_spec("buildozer")
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit("buildozer не установлен в текущем Python")

    target = (
        Path(next(iter(spec.submodule_search_locations)))
        / "targets"
        / "android.py"
    )
    text = target.read_text(encoding="utf-8")
    if MARKER in text:
        print(f"Buildozer уже пропатчен: {target}")
        return 0

    old = (
        "            version = package_name.split(';')[1]\n"
        "\n"
        "            build_tools_versions.append(parse(version))\n"
    )
    new = (
        "            version = package_name.split(';')[1]\n"
        "            parsed = parse(version)\n"
        "            if parsed.is_prerelease:\n"
        "                continue\n"
        "            build_tools_versions.append(parsed)\n"
    )
    if old not in text:
        raise SystemExit(f"Не найден ожидаемый фрагмент кода в {target}")

    target.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"Buildozer пропатчен (pre-release build-tools пропускаются): {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
