"""Geometric operations on points and polygons."""

from __future__ import annotations

from typing import Iterable, List, Optional, Sequence, Tuple

from .types import Point, Polygon


def segment_intersection(
    a1: Point, a2: Point, b1: Point, b2: Point
) -> Optional[Point]:
    """Return intersection point of two closed segments, or None if disjoint.

    Uses standard orientation/parametric form; treats collinear overlaps as
    non-intersecting for now (Deepnest generally avoids degenerate geometry).
    """

    x1, y1 = a1
    x2, y2 = a2
    x3, y3 = b1
    x4, y4 = b2

    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-9:
        return None

    px = (
        (x1 * y2 - y1 * x2) * (x3 - x4)
        - (x1 - x2) * (x3 * y4 - y3 * x4)
    ) / denom
    py = (
        (x1 * y2 - y1 * x2) * (y3 - y4)
        - (y1 - y2) * (x3 * y4 - y3 * x4)
    ) / denom

    if (
        min(x1, x2) - 1e-9 <= px <= max(x1, x2) + 1e-9
        and min(y1, y2) - 1e-9 <= py <= max(y1, y2) + 1e-9
        and min(x3, x4) - 1e-9 <= px <= max(x3, x4) + 1e-9
        and min(y3, y4) - 1e-9 <= py <= max(y3, y4) + 1e-9
    ):
        return (px, py)

    return None


def point_in_polygon(pt: Point, ring: Sequence[Point]) -> bool:
    """Return True if point is inside polygon ring (ray casting).

    Points on the boundary are treated as inside.
    """

    x, y = pt
    inside = False
    n = len(ring)
    if n < 3:
        return False

    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]

        # Check if point is on edge
        if _on_segment((x1, y1), (x2, y2), pt):
            return True

        if ((y1 > y) != (y2 > y)) and (
            x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
        ):
            inside = not inside

    return inside


def _on_segment(a: Point, b: Point, p: Point) -> bool:
    """Return True if point *p* lies on segment ab (with tolerance)."""

    (x1, y1), (x2, y2), (x, y) = a, b, p
    cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
    if abs(cross) > 1e-9:
        return False
    dot = (x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)
    if dot < -1e-9:
        return False
    sq_len = (x2 - x1) ** 2 + (y2 - y1) ** 2
    if dot - sq_len > 1e-9:
        return False
    return True


def polygons_overlap(a: Polygon, b: Polygon, tolerance: float = 1e-6) -> bool:
    """Check if two polygons overlap.
    
    Uses a simple approach: check if any vertex of one polygon is inside
    the other, or if any edges intersect. This works for most practical cases.
    
    Args:
        a: First polygon
        b: Second polygon
        tolerance: Tolerance for edge/point checks
    
    Returns:
        True if polygons overlap, False otherwise
    """
    # Check if any vertex of A is inside B
    for pt in a.points:
        if point_in_polygon(pt, b.points):
            return True
    
    # Check if any vertex of B is inside A
    for pt in b.points:
        if point_in_polygon(pt, a.points):
            return True
    
    # Check if any edges intersect
    n_a = len(a.points)
    n_b = len(b.points)
    
    for i in range(n_a):
        a1 = a.points[i]
        a2 = a.points[(i + 1) % n_a]
        
        for j in range(n_b):
            b1 = b.points[j]
            b2 = b.points[(j + 1) % n_b]
            
            if segment_intersection(a1, a2, b1, b2) is not None:
                return True
    
    return False


def polygon_fully_inside(poly: Polygon, container: Polygon, tolerance: float = 1e-6) -> bool:
    """Check if a polygon is fully inside a container polygon.
    
    Args:
        poly: Polygon to check
        container: Container polygon
        tolerance: Tolerance for boundary checks
    
    Returns:
        True if all vertices of poly are inside container
    """
    for pt in poly.points:
        if not point_in_polygon(pt, container.points):
            return False
    return True


def polygons_separated_by_distance(
    a: Polygon, b: Polygon, min_distance: float, tolerance: float = 1e-6
) -> bool:
    """Check if two polygons are separated by at least min_distance.
    
    This works for complex shapes by checking distances between edges and vertices.
    A single cut affects both parts, so we check if the minimum distance between
    the polygons is at least min_distance.
    
    Args:
        a: First polygon
        b: Second polygon
        min_distance: Minimum required distance between polygons
        tolerance: Tolerance for distance checks
    
    Returns:
        True if polygons are separated by at least min_distance
    """
    if min_distance <= tolerance:
        # No spacing required, just check for overlap
        return not polygons_overlap(a, b, tolerance)
    
    # Check minimum distance between all edges and vertices
    min_dist_sq = (min_distance - tolerance) ** 2
    
    n_a = len(a.points)
    n_b = len(b.points)
    
    # Check distance from vertices of A to edges of B
    for pt_a in a.points:
        for i in range(n_b):
            b1 = b.points[i]
            b2 = b.points[(i + 1) % n_b]
            dist_sq = _point_to_segment_distance_sq(pt_a, b1, b2)
            if dist_sq < min_dist_sq:
                return False
    
    # Check distance from vertices of B to edges of A
    for pt_b in b.points:
        for i in range(n_a):
            a1 = a.points[i]
            a2 = a.points[(i + 1) % n_a]
            dist_sq = _point_to_segment_distance_sq(pt_b, a1, a2)
            if dist_sq < min_dist_sq:
                return False
    
    # Check edge-to-edge distances (critical for parallel edges)
    for i in range(n_a):
        a1 = a.points[i]
        a2 = a.points[(i + 1) % n_a]
        for j in range(n_b):
            b1 = b.points[j]
            b2 = b.points[(j + 1) % n_b]
            # Compute minimum distance between two line segments
            seg_dist_sq = _segment_to_segment_distance_sq(a1, a2, b1, b2)
            if seg_dist_sq < min_dist_sq:
                return False
    
    return True


def _point_to_segment_distance_sq(p: Point, a: Point, b: Point) -> float:
    """Compute squared distance from point p to line segment ab."""
    px, py = p
    ax, ay = a
    bx, by = b
    
    # Vector from a to b
    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    
    if seg_len_sq < 1e-12:
        # Degenerate segment, return distance to point a
        return (px - ax) ** 2 + (py - ay) ** 2
    
    # Vector from a to p
    apx = px - ax
    apy = py - ay
    
    # Project p onto line ab
    t = (apx * dx + apy * dy) / seg_len_sq
    
    if t < 0:
        # Closest point is a
        return apx * apx + apy * apy
    elif t > 1:
        # Closest point is b
        bpx = px - bx
        bpy = py - by
        return bpx * bpx + bpy * bpy
    else:
        # Closest point is on the segment
        proj_x = ax + t * dx
        proj_y = ay + t * dy
        return (px - proj_x) ** 2 + (py - proj_y) ** 2


def _segment_to_segment_distance_sq(
    a1: Point, a2: Point, b1: Point, b2: Point
) -> float:
    """Compute squared minimum distance between two line segments.
    
    This handles the case where segments are parallel and the closest
    points are on the edges, not at vertices.
    """
    ax1, ay1 = a1
    ax2, ay2 = a2
    bx1, by1 = b1
    bx2, by2 = b2
    
    # Direction vectors
    da_x = ax2 - ax1
    da_y = ay2 - ay1
    db_x = bx2 - bx1
    db_y = by2 - by1
    
    # Vector from a1 to b1
    ab_x = bx1 - ax1
    ab_y = by1 - ay1
    
    # Lengths squared
    len_a_sq = da_x * da_x + da_y * da_y
    len_b_sq = db_x * db_x + db_y * db_y
    
    # Check if segments are parallel (cross product near zero)
    cross = da_x * db_y - da_y * db_x
    
    # Always check vertex-to-segment distances first
    dists = [
        _point_to_segment_distance_sq(a1, b1, b2),
        _point_to_segment_distance_sq(a2, b1, b2),
        _point_to_segment_distance_sq(b1, a1, a2),
        _point_to_segment_distance_sq(b2, a1, a2),
    ]
    
    if abs(cross) < 1e-9:
        # Segments are parallel - compute distance between parallel lines
        if len_a_sq < 1e-12:
            # Degenerate segment a
            return min(dists)
        
        # Normal vector (perpendicular to da)
        norm_x = -da_y
        norm_y = da_x
        norm_len = (norm_x * norm_x + norm_y * norm_y) ** 0.5
        if norm_len < 1e-12:
            return min(dists)
        
        norm_x /= norm_len
        norm_y /= norm_len
        
        # Distance from a1 to line through b1 parallel to a
        dist_to_b_line = abs(ab_x * norm_x + ab_y * norm_y)
        
        # If segments are collinear (dist_to_b_line is very small), 
        # compute distance along the segment direction
        if dist_to_b_line < 1e-9:
            # Segments are collinear - project onto segment direction
            if len_a_sq < 1e-12:
                return min(dists)
            
            # Unit vector along segment a
            dir_x = da_x / (len_a_sq ** 0.5)
            dir_y = da_y / (len_a_sq ** 0.5)
            
            # Project all points onto the segment direction
            proj_a1 = ax1 * dir_x + ay1 * dir_y
            proj_a2 = ax2 * dir_x + ay2 * dir_y
            proj_b1 = bx1 * dir_x + by1 * dir_y
            proj_b2 = bx2 * dir_x + by2 * dir_y
            
            min_a = min(proj_a1, proj_a2)
            max_a = max(proj_a1, proj_a2)
            min_b = min(proj_b1, proj_b2)
            max_b = max(proj_b1, proj_b2)
            
            if max_a < min_b:
                # Segments don't overlap along direction
                gap = min_b - max_a
                dist_sq = gap * gap
            elif max_b < min_a:
                gap = min_a - max_b
                dist_sq = gap * gap
            else:
                # Segments overlap along direction - distance is perpendicular distance
                # But since they're collinear, perpendicular distance is 0
                # So we need to check the actual gap
                # For collinear overlapping segments, distance is 0
                dist_sq = 0.0
        else:
            # Segments are parallel but not collinear
            # Project segments onto perpendicular direction to find overlap
            proj_a1 = ax1 * norm_x + ay1 * norm_y
            proj_a2 = ax2 * norm_x + ay2 * norm_y
            proj_b1 = bx1 * norm_x + by1 * norm_y
            proj_b2 = bx2 * norm_x + by2 * norm_y
            
            min_a = min(proj_a1, proj_a2)
            max_a = max(proj_a1, proj_a2)
            min_b = min(proj_b1, proj_b2)
            max_b = max(proj_b1, proj_b2)
            
            if max_a < min_b:
                # Segments don't overlap in perpendicular direction
                gap = min_b - max_a
                dist_sq = dist_to_b_line * dist_to_b_line + gap * gap
            elif max_b < min_a:
                gap = min_a - max_b
                dist_sq = dist_to_b_line * dist_to_b_line + gap * gap
            else:
                # Segments overlap in perpendicular direction
                dist_sq = dist_to_b_line * dist_to_b_line
        
        dists.append(dist_sq)
    else:
        # Non-parallel segments - find closest points using parametric form
        # Segment a: a1 + t * da, t in [0, 1]
        # Segment b: b1 + s * db, s in [0, 1]
        # Distance squared: |(a1 + t*da) - (b1 + s*db)|^2
        # = |ab + t*da - s*db|^2
        # Minimize over t, s in [0, 1]
        
        # Solve: minimize |ab + t*da - s*db|^2
        # This is a quadratic optimization problem
        # We can solve it by checking boundaries and interior critical points
        
        # Check if the closest points are interior to both segments
        # The unconstrained minimum is at:
        # t = (ab · da - s * (da · db)) / |da|^2
        # s = (ab · db - t * (da · db)) / |db|^2
        # Solving the system:
        da_dot_db = da_x * db_x + da_y * db_y
        ab_dot_da = ab_x * da_x + ab_y * da_y
        ab_dot_db = ab_x * db_x + ab_y * db_y
        
        denom = len_a_sq * len_b_sq - da_dot_db * da_dot_db
        if abs(denom) > 1e-12:
            t = (ab_dot_da * len_b_sq - ab_dot_db * da_dot_db) / denom
            s = (ab_dot_db * len_a_sq - ab_dot_da * da_dot_db) / denom
            
            # Clamp to [0, 1]
            t = max(0.0, min(1.0, t))
            s = max(0.0, min(1.0, s))
            
            # Compute distance at this point
            closest_a_x = ax1 + t * da_x
            closest_a_y = ay1 + t * da_y
            closest_b_x = bx1 + s * db_x
            closest_b_y = by1 + s * db_y
            
            dx = closest_a_x - closest_b_x
            dy = closest_a_y - closest_b_y
            dists.append(dx * dx + dy * dy)
    
    return min(dists)


__all__ = [
    "segment_intersection",
    "point_in_polygon",
    "polygons_overlap",
    "polygon_fully_inside",
    "polygons_separated_by_distance",
]

