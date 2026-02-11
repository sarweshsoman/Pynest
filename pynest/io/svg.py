"""SVG input/output helpers.

The initial implementation supports basic ``<polygon>`` and ``<polyline>``
elements, which covers many CNC-style SVG files. More complex path parsing can
be added incrementally if needed.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import List, Sequence

from ..geometry.types import Point, Polygon, as_polygon, rect


def _parse_points_attr(s: str) -> List[Point]:
    """Parse an SVG points attribute into (x, y) tuples.

    Handles values like: \"10,10 190,10 190,190 10,190\" possibly split across
    multiple lines.
    """

    pts: List[Point] = []
    tokens = s.replace("\n", " ").replace("\t", " ").strip().split()
    for token in tokens:
        if "," not in token:
            continue
        x_str, y_str = token.split(",", 1)
        try:
            x = float(x_str)
            y = float(y_str)
        except ValueError:
            continue
        pts.append((x, y))
    return pts


def _path_bbox(d: str) -> List[Point]:
    """Approximate a bounding box for a subset of SVG path commands.

    Supports absolute M, L, H, V, A, and Z commands, which is sufficient for
    the test clouds. Returns rectangle corners as (x, y) points.

    For arcs, we conservatively expand the bounding box by the maximum radius
    to account for arc bulge beyond the start/end points.
    """

    d_norm = d.replace(",", " ")
    tokens: List[str] = []
    current = ""
    for ch in d_norm:
        if ch.isalpha():
            if current.strip():
                tokens.append(current.strip())
            tokens.append(ch)
            current = ""
        else:
            current += ch
    if current.strip():
        tokens.append(current.strip())

    def _nums(s: str) -> List[float]:
        return [float(t) for t in s.strip().split() if t]

    x = y = None
    xs: List[float] = []
    ys: List[float] = []
    max_radius = 0.0

    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in {"M", "L"} and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            if len(vals) >= 2:
                x, y = vals[0], vals[1]
                xs.append(x)
                ys.append(y)
            i += 2
        elif t == "H" and i + 1 < len(tokens) and y is not None:
            vals = _nums(tokens[i + 1])
            if vals:
                x = vals[0]
                xs.append(x)
                ys.append(y)
            i += 2
        elif t == "V" and i + 1 < len(tokens) and x is not None:
            vals = _nums(tokens[i + 1])
            if vals:
                y = vals[0]
                xs.append(x)
                ys.append(y)
            i += 2
        elif t == "A" and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            # rx, ry, rot, large, sweep, x, y
            if len(vals) >= 7:
                rx, ry = vals[0], vals[1]
                max_radius = max(max_radius, rx, ry)
                x, y = vals[-2], vals[-1]
                xs.append(x)
                ys.append(y)
            i += 2
        else:
            i += 1

    if not xs or not ys:
        # Fallback: zero rectangle.
        return [(0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    # Don't expand bbox here - use tight bbox for polygon representation
    # Arc bulge will be handled in placement region calculation if needed
    return [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]


def _extract_max_arc_radius(d: str) -> float:
    """Extract the maximum arc radius from an SVG path.
    
    Returns the maximum rx or ry value from all A (arc) commands.
    """
    d_norm = d.replace(",", " ")
    tokens: List[str] = []
    current = ""
    for ch in d_norm:
        if ch.isalpha():
            if current.strip():
                tokens.append(current.strip())
            tokens.append(ch)
            current = ""
        else:
            current += ch
    if current.strip():
        tokens.append(current.strip())
    
    def _nums(s: str) -> List[float]:
        return [float(t) for t in s.strip().split() if t]
    
    max_radius = 0.0
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "A" and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            if len(vals) >= 7:
                rx, ry = vals[0], vals[1]
                max_radius = max(max_radius, rx, ry)
            i += 2
        else:
            i += 1
    
    return max_radius


def _offset_path(d: str, dx: float, dy: float) -> str:
    """Offset a subset of SVG path commands by (dx, dy).

    Supports absolute M, L, H, V, A, and Z commands. This matches the simple
    paths used in our test data (including cloud shapes).
    """

    d_norm = d.replace(",", " ")
    tokens: List[str] = []
    current = ""
    for ch in d_norm:
        if ch.isalpha():
            if current.strip():
                tokens.append(current.strip())
            tokens.append(ch)
            current = ""
        else:
            current += ch
    if current.strip():
        tokens.append(current.strip())

    def _nums(s: str) -> List[float]:
        return [float(t) for t in s.strip().split() if t]

    out: List[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in {"M", "L"} and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            if len(vals) >= 2:
                x, y, rest = vals[0] + dx, vals[1] + dy, vals[2:]
                out.append(t)
                out.append(" ".join([f"{x}", f"{y}"] + [str(r) for r in rest]))
            else:
                out.extend(tokens[i : i + 2])
            i += 2
        elif t == "H" and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            if vals:
                x = vals[0] + dx
                out.append(t)
                out.append(f"{x}")
            else:
                out.extend(tokens[i : i + 2])
            i += 2
        elif t == "V" and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            if vals:
                y = vals[0] + dy
                out.append(t)
                out.append(f"{y}")
            else:
                out.extend(tokens[i : i + 2])
            i += 2
        elif t == "A" and i + 1 < len(tokens):
            vals = _nums(tokens[i + 1])
            if len(vals) >= 7:
                # rx, ry, rot, large, sweep, x, y
                rx, ry, rot, large, sweep, x, y = vals[:7]
                x += dx
                y += dy
                rest = vals[7:]
                out.append(t)
                # Arc flags (large, sweep) must be integers (0 or 1) in SVG
                large_int = int(round(large))
                sweep_int = int(round(sweep))
                out.append(
                    " ".join(
                        [
                            str(rx),
                            str(ry),
                            str(rot),
                            str(large_int),
                            str(sweep_int),
                            str(x),
                            str(y),
                        ]
                        + [str(r) for r in rest]
                    )
                )
            else:
                out.extend(tokens[i : i + 2])
            i += 2
        else:
            out.append(t)
            i += 1

    return " ".join(out)


def load_parts_from_svg(path: str) -> List[Polygon]:
    tree = ET.parse(path)
    root = tree.getroot()

    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}")[0] + "}"

    polys: List[Polygon] = []
    # Polygon / polyline elements.
    for tag in ("polygon", "polyline"):
        for el in root.iter(ns + tag):
            points_attr = el.get("points")
            if not points_attr:
                continue
            pts = _parse_points_attr(points_attr)
            if not pts:
                continue
            poly = as_polygon(pts)
            poly.meta = poly.meta or {}
            poly.meta["svg_tag"] = tag
            poly.meta["svg_points"] = points_attr
            polys.append(poly)

    # Path elements (used for cloud shapes etc.).
    for el in root.iter(ns + "path"):
        d = el.get("d")
        if not d:
            continue
        bbox_pts = _path_bbox(d)
        poly = as_polygon(bbox_pts)
        poly.meta = poly.meta or {}
        poly.meta["svg_tag"] = "path"
        poly.meta["svg_path_d"] = d
        
        # Extract max arc radius for distance checks
        max_radius = _extract_max_arc_radius(d)
        if max_radius > 0:
            poly.meta["svg_max_arc_radius"] = max_radius
        
        polys.append(poly)

    return polys


def export_layout_to_svg(
    sheets: Sequence[Polygon],
    placed: Sequence["object"],
    width: int = 1000,
    height: int = 600,
) -> str:
    """Export a nesting layout to an SVG string.

    Output format:
      - Sheet polygons as blue stroked paths.
      - Each placed part as a separate ``<g>`` containing a single ``<path>``.

    ``placed`` is expected to be an iterable of objects with a ``polygon``
    attribute and a ``translation`` attribute (e.g. PlacedPart).
    """

    def _poly_to_path(points: Sequence[Point]) -> str:
        if not points:
            return ""
        cmds = [f"M {points[0][0]},{points[0][1]}"]
        for x, y in points[1:]:
            cmds.append(f"L {x},{y}")
        cmds.append("Z")
        return " ".join(cmds)

    # Sheets as simple paths.
    sheet_paths = "\n".join(
        f'<path d="{_poly_to_path(s.points)}" stroke="blue" fill="none" />'
        for s in sheets
    )

    # Parts as grouped paths; preserve original path data when available, and
    # bake translations directly into the coordinates instead of using a
    # transform attribute. This avoids surprises with viewers that handle
    # transforms differently.
    part_groups = []
    for idx, p in enumerate(placed):
        poly: Polygon = p.polygon  # type: ignore[attr-defined]
        meta = poly.meta or {}
        dx, dy = getattr(p, "translation", (0.0, 0.0))

        rotation = getattr(p, "rotation", 0.0)
        
        if meta.get("svg_tag") == "path" and "svg_path_d" in meta:
            # For paths, we need to account for rotation in the coordinate calculation
            original_bbox_pts = _path_bbox(meta["svg_path_d"])
            if original_bbox_pts:
                # Get original bbox
                orig_min_x = min(pt[0] for pt in original_bbox_pts)
                orig_min_y = min(pt[1] for pt in original_bbox_pts)
                
                # The placed polygon is already rotated and translated
                placed_min_x, placed_min_y, _, _ = poly.bbox()
                
                if abs(rotation) > 1e-9:
                    # For rotated paths, we need to rotate the original bbox to find the offset
                    from ..geometry.types import as_polygon
                    orig_poly = as_polygon(original_bbox_pts)
                    rotated_orig = orig_poly.rotate(rotation, origin=(0.0, 0.0))
                    rotated_bbox = rotated_orig.bbox()
                    path_dx = placed_min_x - rotated_bbox[0]
                    path_dy = placed_min_y - rotated_bbox[1]
                    # Use transform for rotation
                    d_attr = meta["svg_path_d"]
                    # SVG rotate: rotate(angle cx cy) - rotate around point (cx, cy)
                    # We rotate around origin, then translate
                    group_transform = f'translate({path_dx},{path_dy}) rotate({rotation})'
                else:
                    path_dx = placed_min_x - orig_min_x
                    path_dy = placed_min_y - orig_min_y
                    d_attr = _offset_path(meta["svg_path_d"], path_dx, path_dy)
                    group_transform = None
            else:
                path_dx, path_dy = dx, dy
                if abs(rotation) > 1e-9:
                    d_attr = meta["svg_path_d"]
                    group_transform = f'translate({path_dx},{path_dy}) rotate({rotation})'
                else:
                    d_attr = _offset_path(meta["svg_path_d"], path_dx, path_dy)
                    group_transform = None
        elif meta.get("svg_tag") in ("polygon", "polyline") and "svg_points" in meta:
            # For polygon/polyline parts, apply rotation then translation.
            original_pts = _parse_points_attr(meta["svg_points"])
            
            if abs(rotation) > 1e-9:
                # Rotate points around origin (0, 0)
                from math import cos, sin, radians
                theta = radians(rotation)
                c, s = cos(theta), sin(theta)
                rotated_pts = [
                    (c * x - s * y, s * x + c * y) for x, y in original_pts
                ]
                # Then translate
                translated_pts = [(x + dx, y + dy) for x, y in rotated_pts]
            else:
                # Just translate
                translated_pts = [(x + dx, y + dy) for x, y in original_pts]
            
            d_attr = _poly_to_path(translated_pts)
            group_transform = None
        else:
            # Fallback: use the placed polygon's points directly (they're already translated and rotated).
            d_attr = _poly_to_path(poly.points)
            group_transform = None

        if group_transform:
            group = (
                f'<g id="part-{idx}" transform="{group_transform}">'
                f'<path d="{d_attr}" stroke="black" fill="none" />'
                f"</g>"
            )
        else:
            group = (
                f'<g id="part-{idx}">'
                f'<path d="{d_attr}" stroke="black" fill="none" />'
                f"</g>"
            )
        part_groups.append(group)

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}">\n'
        f"{sheet_paths}\n"
        f"{chr(10).join(part_groups)}\n"
        f"</svg>"
    )
    return svg


__all__ = ["load_parts_from_svg", "export_layout_to_svg"]

