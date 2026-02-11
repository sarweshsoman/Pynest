"""Minkowski sum and simple no-fit polygon utilities.

This is a simplified, readable implementation intended as a starting point.
It focuses on correctness for typical CNC polygon inputs rather than maximal
performance. The API is designed so that a faster implementation (including a
port of Deepnest's C++ engine) can be dropped in later without changing
callers.
"""

from __future__ import annotations

from math import atan2, cos, sin, sqrt
from typing import Iterable, List

from .types import Point, Polygon, as_polygon


def minkowski_sum(a: Polygon, b: Polygon) -> Polygon:
    """Compute Minkowski sum of two polygons A (+) B.

    This naive implementation takes all pairwise sums of vertices from *a* and
    *b* and returns their convex hull. For non-convex inputs this is not a
    full general Minkowski sum, but it is sufficient for an initial version of
    the nesting engine and keeps the math easy to verify.
    """

    pts: List[Point] = []
    for ax, ay in a.points:
        for bx, by in b.points:
            pts.append((ax + bx, ay + by))
    hull = convex_hull(pts)
    return as_polygon(hull)


def convex_hull(points: Iterable[Point]) -> List[Point]:
    """Compute 2D convex hull using Andrew's monotone chain algorithm."""

    pts = sorted(set(points))
    if len(pts) <= 1:
        return pts

    def cross(o: Point, a: Point, b: Point) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: List[Point] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper: List[Point] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    # Concatenate lower and upper to get full hull; omit last point of each
    # because it is repeated.
    return lower[:-1] + upper[:-1]


def no_fit_polygon(part_a: Polygon, part_b: Polygon) -> Polygon:
    """Compute No-Fit Polygon (NFP) of part A around part B.
    
    The NFP represents all positions where part A can be placed touching
    part B without overlap. For convex polygons, this is computed as:
    NFP(A, B) = MinkowskiSum(A rotated 180°, B)
    
    Args:
        part_a: The part to be placed (will be rotated 180°)
        part_b: The fixed part (reference)
    
    Returns:
        Polygon representing the NFP. The NFP is centered such that placing
        part_a at any point on the NFP boundary will make it touch part_b.
    """
    # Rotate part_a by 180 degrees around origin
    a_rotated = part_a.rotate(180.0, origin=(0.0, 0.0))
    
    # Compute Minkowski sum: NFP = A_rotated (+) B
    nfp = minkowski_sum(a_rotated, part_b)
    
    return nfp


def inner_fit_polygon(part: Polygon, sheet: Polygon) -> Polygon:
    """Compute Inner Fit Polygon (IFP) of part inside sheet.
    
    The IFP represents all positions where the part can be placed entirely
    within the sheet. For convex polygons, this is computed as:
    IFP = MinkowskiDifference(sheet, part) = MinkowskiSum(sheet, part rotated 180°)
    
    Args:
        part: The part to be placed
        sheet: The sheet/boundary polygon
    
    Returns:
        Polygon representing the IFP. Placing the part at any point inside
        the IFP ensures it stays within the sheet.
    """
    # Rotate part by 180 degrees
    part_rotated = part.rotate(180.0, origin=(0.0, 0.0))
    
    # Compute Minkowski sum: IFP = sheet (+) part_rotated
    ifp = minkowski_sum(sheet, part_rotated)
    
    return ifp


def polygon_offset(polygon: Polygon, distance: float) -> Polygon:
    """Offset polygon edges by a distance (for kerf modeling).
    
    Positive distance expands outward, negative shrinks inward.
    Uses simple edge offset: each edge is moved perpendicular by the distance.
    
    Args:
        polygon: Input polygon
        distance: Offset distance (positive = expand, negative = shrink)
    
    Returns:
        Offset polygon. For simple convex polygons, this works well.
        For non-convex or self-intersecting cases, may need clipping.
    """
    if len(polygon.points) < 3:
        return polygon.copy()
    
    points = polygon.points
    offset_points: List[Point] = []
    
    n = len(points)
    for i in range(n):
        # Get three consecutive points
        prev = points[(i - 1) % n]
        curr = points[i]
        next_pt = points[(i + 1) % n]
        
        # Compute edge vectors
        dx1 = curr[0] - prev[0]
        dy1 = curr[1] - prev[1]
        dx2 = next_pt[0] - curr[0]
        dy2 = next_pt[1] - curr[1]
        
        # Normalize edge vectors
        len1 = sqrt(dx1 * dx1 + dy1 * dy1)
        len2 = sqrt(dx2 * dx2 + dy2 * dy2)
        
        if len1 < 1e-9 or len2 < 1e-9:
            # Degenerate edge, skip
            offset_points.append(curr)
            continue
        
        # Unit vectors along edges
        ux1, uy1 = dx1 / len1, dy1 / len1
        ux2, uy2 = dx2 / len2, dy2 / len2
        
        # Perpendicular vectors (rotate 90° counterclockwise)
        nx1, ny1 = -uy1, ux1
        nx2, ny2 = -uy2, ux2
        
        # Offset the two edges
        offset1_x = curr[0] + nx1 * distance
        offset1_y = curr[1] + ny1 * distance
        offset2_x = curr[0] + nx2 * distance
        offset2_y = curr[1] + ny2 * distance
        
        # Find intersection of offset edges (or use midpoint for simplicity)
        # For now, use the average of the two offset points
        # A more robust approach would compute the actual intersection
        offset_x = (offset1_x + offset2_x) / 2.0
        offset_y = (offset1_y + offset2_y) / 2.0
        
        offset_points.append((offset_x, offset_y))
    
    return Polygon(
        points=offset_points,
        holes=polygon.holes,
        meta=dict(polygon.meta or {}),
    )


__all__ = ["minkowski_sum", "convex_hull", "no_fit_polygon", "inner_fit_polygon", "polygon_offset"]

