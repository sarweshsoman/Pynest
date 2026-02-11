"""Very small DXF polygon loader.

This is not a full DXF implementation. It focuses on extracting polylines
(``LWPOLYLINE`` and ``POLYLINE`` entities) made up of 2D vertices, which
matches many CNC workflows. Files using more advanced DXF constructs are not
currently supported.
"""

from __future__ import annotations

from typing import List

from ..geometry.types import Point, Polygon, as_polygon


def load_parts_from_dxf(path: str) -> List[Polygon]:
    """Load polygonal parts from a DXF file.

    Supported input is intentionally narrow; if the file cannot be parsed in
    this simplified form a ``ValueError`` is raised.
    """

    with open(path, "r", encoding="utf8", errors="ignore") as f:
        lines = [line.rstrip("\n") for line in f]

    i = 0
    polys: List[Polygon] = []
    current: List[Point] = []
    in_poly = False

    while i < len(lines) - 1:
        code = lines[i].strip()
        value = lines[i + 1].strip()

        if code == "0":
            if value in ("LWPOLYLINE", "POLYLINE"):
                if current:
                    polys.append(as_polygon(current))
                    current = []
                in_poly = True
                i += 2
                continue
            if value == "ENDSEC" and current:
                polys.append(as_polygon(current))
                current = []
                in_poly = False

        if in_poly and code == "10":
            # X coordinate; expect following 20 as Y.
            try:
                x = float(value)
                # Look ahead for group code 20.
                if i + 3 < len(lines) and lines[i + 2].strip() == "20":
                    y = float(lines[i + 3].strip())
                    current.append((x, y))
            except ValueError:
                pass

        i += 2

    if current:
        polys.append(as_polygon(current))

    if not polys:
        raise ValueError("No supported polyline entities found in DXF file")

    return polys


__all__ = ["load_parts_from_dxf"]

