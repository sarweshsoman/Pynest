"""Core geometric types for pynest.

This module defines the fundamental polygon representation used throughout
the library, plus a handful of convenience constructors and transforms.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, sin, radians
from typing import Iterable, List, Sequence, Tuple

Point = Tuple[float, float]


@dataclass(slots=True)
class Polygon:
    """Simple polygon with optional holes.

    The exterior ring is given by ``points``; holes (if any) are stored in
    ``holes`` as additional rings. Rings are assumed to be closed implicitly
    (first point != last point is fine).
    """

    points: List[Point]
    holes: List[List[Point]] = field(default_factory=list)
    # Optional metadata (ID, original source index, etc.)
    meta: dict | None = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Normalize input to floats
        self.points = [(float(x), float(y)) for x, y in self.points]
        self.holes = [
            [(float(x), float(y)) for x, y in ring] for ring in self.holes
        ]

    def copy(self) -> "Polygon":
        return Polygon(
            points=list(self.points),
            holes=[list(r) for r in self.holes],
            meta=dict(self.meta or {}),
        )

    # --- basic measurements -------------------------------------------------
    def area(self) -> float:
        """Signed area of the polygon (outer ring only).

        Positive area indicates counter-clockwise orientation.
        """

        return ring_area(self.points)

    def bbox(self) -> Tuple[float, float, float, float]:
        """Axis-aligned bounding box (min_x, min_y, max_x, max_y)."""

        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return min(xs), min(ys), max(xs), max(ys)

    # --- transforms ---------------------------------------------------------
    def translate(self, dx: float, dy: float) -> "Polygon":
        """Return a translated copy."""

        return Polygon(
            points=[(x + dx, y + dy) for x, y in self.points],
            holes=[[(x + dx, y + dy) for x, y in ring] for ring in self.holes],
            meta=dict(self.meta or {}),
        )

    def rotate(self, angle_deg: float, origin: Point | None = None) -> "Polygon":
        """Return a rotated copy around *origin* (default 0,0)."""

        if origin is None:
            ox, oy = 0.0, 0.0
        else:
            ox, oy = origin

        theta = radians(angle_deg)
        c, s = cos(theta), sin(theta)

        def _rot(p: Point) -> Point:
            x, y = p[0] - ox, p[1] - oy
            return (ox + c * x - s * y, oy + s * x + c * y)

        return Polygon(
            points=[_rot(p) for p in self.points],
            holes=[[(_rot(p)) for p in ring] for ring in self.holes],
            meta=dict(self.meta or {}),
        )


# ---------------------------------------------------------------------------
# Constructors & helpers
# ---------------------------------------------------------------------------

def ring_area(points: Sequence[Point]) -> float:
    """Compute signed area for a ring using the shoelace formula."""

    if len(points) < 3:
        return 0.0
    area = 0.0
    x0, y0 = points[0]
    for i in range(1, len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        area += (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    return area * 0.5


def rect(x: float, y: float, width: float, height: float) -> Polygon:
    """Axis-aligned rectangle convenience constructor."""

    return Polygon(
        points=[(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
    )


def as_polygon(points: Iterable[Point]) -> Polygon:
    """Wrap a sequence of points as a Polygon."""

    return Polygon(points=list(points))


__all__ = ["Point", "Polygon", "ring_area", "rect", "as_polygon"]

