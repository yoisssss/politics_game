"""Генерирует android/src/mobui/world_mesh.py — контуры стран, разбитые на треугольники.

Запуск (нужен установленный Kivy, используется его Tesselator):
    python packaging/make_android_world.py

Координаты базовые: x = lon * 10, y = -lat * 10 (целые числа), ось Y направлена вниз,
как на экране. Для каждого кольца страны хранится выпуклая триангуляция, чтобы Kivy
рисовал заливку через Mesh без вычислений на устройстве.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kivy.graphics.tesselator import Tesselator  # noqa: E402

from app import geo  # noqa: E402


def build() -> str:
    rows: list[str] = []
    for iso, ring, bbox in geo.all_polygons():
        base = [(int(round(lon * 10.0)), int(round(-lat * 10.0))) for lon, lat in ring]
        if len(base) > 1 and base[0] == base[-1]:
            base = base[:-1]
        if len(base) < 3:
            continue
        index_by_point = {}
        for i, pt in enumerate(base):
            index_by_point.setdefault(pt, i)
        tess = Tesselator()
        tess.add_contour([c for pt in base for c in pt])
        if not tess.tesselate():
            continue
        tris: list[int] = []
        for verts, idx in tess.meshes:
            v = list(verts)
            ids = list(idx)
            points = []
            ok = True
            for k in ids:
                pt = (int(round(v[k * 4])), int(round(v[k * 4 + 1])))
                mapped = index_by_point.get(pt)
                if mapped is None:
                    ok = False
                    break
                points.append(mapped)
            if not ok or len(points) < 3:
                continue
            for j in range(1, len(points) - 1):
                tris.extend((points[0], points[j], points[j + 1]))
        if not tris:
            continue
        verts_flat = [c for pt in base for c in pt]
        bx0 = min(p[0] for p in base)
        bx1 = max(p[0] for p in base)
        by0 = min(p[1] for p in base)
        by1 = max(p[1] for p in base)
        rows.append(
            f'    ("{iso}", ({bx0}, {bx1}, {by0}, {by1}),\n'
            f"     {tuple(verts_flat)!r},\n"
            f"     {tuple(tris)!r}),"
        )

    header = (
        '"""Контуры стран для мобильной карты (сгенерировано автоматически).\n\n'
        "Не редактируйте вручную: запустите packaging/make_android_world.py.\n"
        "Формат: (ISO, (x_min, x_max, y_min, y_max), вершины (x,y,...), индексы треугольников).\n"
        "Базовые координаты: x = lon * 10, y = -lat * 10.\n"
        '"""\n\n'
        "POLYGONS = [\n"
    )
    return header + "\n".join(rows) + "\n]\n"


def main() -> None:
    out = ROOT / "android" / "src" / "mobui" / "world_mesh.py"
    text = build()
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"world_mesh: {out} ({len(text)} bytes)")


if __name__ == "__main__":
    main()
