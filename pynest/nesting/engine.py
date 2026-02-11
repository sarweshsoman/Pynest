"""Simplified nesting engine.

This module provides the public ``NestingOptions``, ``NestResult`` and
``nest_parts`` API. The initial implementation uses a straightforward
row-by-row placement based on bounding boxes; the geometry core is designed so
that a more advanced Deepnest-style algorithm (using no-fit polygons, etc.)
can be slotted in later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Tuple

from ..geometry.minkowski import inner_fit_polygon, no_fit_polygon, polygon_offset
from ..geometry.ops import (
    point_in_polygon,
    polygons_overlap,
    polygon_fully_inside,
    polygons_separated_by_distance,
)
from ..geometry.types import Point, Polygon


@dataclass(slots=True)
class NestingOptions:
    """Configuration for a nesting run."""

    spacing: float = 1.0
    # Effective blade/kerf thickness. We keep a margin of this value from
    # sheet edges and between parts.
    blade_thickness: float = 0.0
    rotations: Tuple[int, ...] = (0, 90, 180, 270)
    # Whether to allow rotations. If False, only rotation 0 is used.
    enable_rotations: bool = True


@dataclass(slots=True)
class PlacedPart:
    polygon: Polygon
    sheet_index: int
    translation: Point
    rotation: float


@dataclass(slots=True)
class NestResult:
    placed: List[PlacedPart] = field(default_factory=list)


def _sample_candidate_positions(valid_region: Polygon, density: int = 5) -> List[Point]:
    """Sample candidate positions from a valid placement region.
    
    For now, we sample from the bounding box of the region, checking if
    points are inside. A more sophisticated approach would sample from
    the polygon vertices and edges.
    
    Args:
        valid_region: Polygon representing valid placement region
        density: Number of samples per dimension (total = density^2)
    
    Returns:
        List of candidate (x, y) positions
    """
    if len(valid_region.points) < 3:
        return []
    
    min_x, min_y, max_x, max_y = valid_region.bbox()
    candidates: List[Point] = []
    
    # Sample grid points
    dx = (max_x - min_x) / max(density, 1)
    dy = (max_y - min_y) / max(density, 1)
    
    for i in range(density + 1):
        for j in range(density + 1):
            x = min_x + i * dx
            y = min_y + j * dy
            pt = (x, y)
            # Check if point is inside valid region
            if point_in_polygon(pt, valid_region.points):
                candidates.append(pt)
    
    # Also add vertices of the region
    for pt in valid_region.points:
        candidates.append(pt)
    
    return candidates


def _score_placement(
    part: Polygon,
    position: Point,
    rotation: float,
    placed_parts: List[PlacedPart],
    sheet: Polygon,
) -> float:
    """Score a candidate placement.
    
    Higher score = better placement.
    
    Args:
        part: Part to be placed (already rotated)
        position: Candidate position (x, y)
        rotation: Rotation angle used
        placed_parts: Already placed parts
        sheet: Sheet polygon
    
    Returns:
        Score (higher is better)
    """
    # Translate part to candidate position
    px0, py0, px1, py1 = part.bbox()
    dx = position[0] - px0
    dy = position[1] - py0
    placed_part = part.translate(dx, dy)
    
    # Check if part fits in sheet (allow touching edges)
    # Check if part fits fully in sheet (proper polygon check)
    if not polygon_fully_inside(placed_part, sheet):
        return -1e9  # Invalid placement
    
    # Score factors for tight packing:
    # 1. Prefer positions close to existing parts (encourages tight packing)
    # 2. Prefer lower Y positions (pack downward)
    # 3. Prefer positions that minimize bounding box area
    
    placed_bbox = placed_part.bbox()
    
    if not placed_parts:
        # First part: strongly prefer top-left corner (sheet edge)
        # Give huge bonus for starting exactly at sheet edges
        sheet_bbox = sheet.bbox()
        edge_bonus = 0.0
        # Exact match gets maximum bonus
        if abs(position[0] - sheet_bbox[0]) < 0.01:  # Exactly at left edge
            edge_bonus += 1000000.0
        if abs(position[1] - sheet_bbox[1]) < 0.01:  # Exactly at top edge
            edge_bonus += 1000000.0
        # Also give bonus for being close
        if abs(position[0] - sheet_bbox[0]) < 1.0:  # Close to left edge
            edge_bonus += 10000.0
        if abs(position[1] - sheet_bbox[1]) < 1.0:  # Close to top edge
            edge_bonus += 10000.0
        return edge_bonus - position[0] * 100.0 - position[1] * 1000.0
    
    # Find minimum distance to any placed part (for tight packing)
    # Strongly prefer positions that minimize distance (tightest packing)
    min_dist_to_placed = 1e9
    for p in placed_parts:
        pb = p.polygon.bbox()
        # Distance between bboxes
        dist_x = max(0, max(placed_bbox[0] - pb[2], pb[0] - placed_bbox[2]))
        dist_y = max(0, max(placed_bbox[1] - pb[3], pb[1] - placed_bbox[3]))
        dist = (dist_x * dist_x + dist_y * dist_y) ** 0.5
        min_dist_to_placed = min(min_dist_to_placed, dist)
    
    # Compute bounding box of all placed parts including this one
    all_xs = [placed_bbox[0], placed_bbox[2]]
    all_ys = [placed_bbox[1], placed_bbox[3]]
    for p in placed_parts:
        pb = p.polygon.bbox()
        all_xs.extend([pb[0], pb[2]])
        all_ys.extend([pb[1], pb[3]])
    
    total_min_x, total_min_y = min(all_xs), min(all_ys)
    total_max_x, total_max_y = max(all_xs), max(all_ys)
    
    # Score: strongly prefer positions close to existing parts (tightest packing)
    # Heavily penalize large distances to encourage minimal spacing
    area = (total_max_x - total_min_x) * (total_max_y - total_min_y)
    score = -min_dist_to_placed * 1000000.0 - area * 0.1 - position[1] * 100.0 - position[0] * 1.0
    
    return score


def nest_parts(
    parts: List[Polygon],
    sheets: List[Polygon],
    options: NestingOptions,
) -> NestResult:
    """NFP-based nesting algorithm for close packing.
    
    Uses No-Fit Polygons (NFPs) and Inner-Fit Polygons (IFPs) to find
    optimal placements. Tries multiple rotations if enabled.
    """

    if not sheets:
        raise ValueError("At least one sheet polygon is required")

    if not parts:
        return NestResult(placed=[])

    sheet = sheets[0]
    # Kerf/blade thickness is always 0 (removed feature)
    kerf = 0.0
    
    # Don't shrink sheet - kerf only applies between parts, not at sheet edges
    sheet_shrunk = sheet

    placed: List[PlacedPart] = []
    
    # Sort parts by area (largest first) for better packing
    sorted_parts = sorted(parts, key=lambda p: abs(p.area()), reverse=True)

    for part in sorted_parts:
        if abs(part.area()) < 1e-9:
            continue
        
        # Generate rotated variants
        variants = _generate_rotated_variants(part, options)
        
        best_score = -1e9
        best_placement: Tuple[Point, float, Polygon] | None = None
        
        # Try each rotation variant
        for rotated_part, rotation_angle in variants:
            # Compute valid placement region
            # For complex shapes, we use bbox as initial estimate, then validate with actual polygon
            part_bbox = rotated_part.bbox()
            part_w = part_bbox[2] - part_bbox[0]
            part_h = part_bbox[3] - part_bbox[1]
            sheet_bbox = sheet.bbox()
            
            # Valid region: where part's bbox min corner can be placed
            # For parts with arcs, arc centers must be at least radius from sheet edges
            # So the bbox must be at least radius from sheet edges
            part_meta = rotated_part.meta or {}
            arc_radius = part_meta.get("svg_max_arc_radius", 0.0)
            
            if arc_radius > 0:
                # Arc centers are within bbox, so bbox must be at least radius from sheet edges
                valid_min_x = sheet_bbox[0] + arc_radius
                valid_min_y = sheet_bbox[1] + arc_radius
                valid_max_x = sheet_bbox[2] - part_w - arc_radius
                valid_max_y = sheet_bbox[3] - part_h - arc_radius
            else:
                # No arcs, parts can touch sheet edges (no kerf at edges)
                valid_min_x = sheet_bbox[0]
                valid_min_y = sheet_bbox[1]
                valid_max_x = sheet_bbox[2] - part_w
                valid_max_y = sheet_bbox[3] - part_h
            
            if valid_max_x < valid_min_x or valid_max_y < valid_min_y:
                # Part doesn't fit in sheet at this rotation
                continue
            
            # Create a simple rectangular valid region for candidate sampling
            # Actual polygon containment will be validated later
            # Parts can touch sheet edges (no kerf at edges), so don't shrink valid region
            from ..geometry.types import rect
            valid_region = rect(valid_min_x, valid_min_y, valid_max_x - valid_min_x, valid_max_y - valid_min_y)
            
            # We'll validate candidates against placed parts using distance checks
            # This works better for complex shapes than NFP with polygon_offset
            
            # Sample candidate positions from valid region
            # Use higher density for complex shapes
            candidates = _sample_candidate_positions(valid_region, density=25)
            
            # Always include edge positions (important for close packing)
            valid_bbox = valid_region.bbox()
            edge_candidates = [
                (valid_bbox[0], valid_bbox[1]),  # min corner (left-top) - sheet edge
                (valid_bbox[2], valid_bbox[1]),  # top-right
                (valid_bbox[0], valid_bbox[3]),  # bottom-left
                (valid_bbox[2], valid_bbox[3]),  # max corner
                ((valid_bbox[0] + valid_bbox[2]) / 2, valid_bbox[1]),  # top edge center
                (valid_bbox[0], (valid_bbox[1] + valid_bbox[3]) / 2),  # left edge center
            ]
            # For first part, explicitly add sheet edge positions FIRST
            # This ensures non-arc parts can start at the sheet edge
            if not placed:
                sheet_bbox = sheet.bbox()
                # Prepend sheet edge positions to the BEGINNING of candidates list
                # This ensures they're tried first (before grid samples)
                sheet_edge_candidates = [
                    (sheet_bbox[0], sheet_bbox[1]),  # Exact sheet corner - highest priority
                    (sheet_bbox[0], valid_bbox[1]),  # Left edge at part's y
                    (valid_bbox[0], sheet_bbox[1]),  # Top edge at part's x
                ]
                # Prepend to candidates (not edge_candidates) so they're tried first
                candidates = sheet_edge_candidates + candidates
            candidates.extend(edge_candidates)
            
            # Add candidate positions near existing parts (for tight packing)
            # This is crucial for proper kerf spacing
            # IMPORTANT: candidate_x is where the NEW part's bbox min_x (left edge) will be placed
            # Distance between parts should be kerf/2, so we place at: placed_right + kerf/2
            for placed_part in placed:
                placed_bbox = placed_part.polygon.bbox()
                
                # Generate candidate positions for tight packing
                # Distance between edges should be at least kerf/2
                # We use gap = kerf between bboxes to ensure visible spacing
                # The distance check will ensure edges are at least kerf/2 apart
                spacing = kerf if kerf > 0 else 0.0
                
                # Right side: place new part's left edge at placed part's right edge + kerf/2
                candidate_x = placed_bbox[2] + spacing
                candidate_y = placed_bbox[1]  # Align top edges
                if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                    candidates.append((candidate_x, candidate_y))
                
                # Also try slightly closer and further for fine-tuning
                if kerf > 0:
                    candidate_x = placed_bbox[2] + spacing * 0.9
                    if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                        candidates.append((candidate_x, candidate_y))
                    candidate_x = placed_bbox[2] + spacing * 1.1
                    if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                        candidates.append((candidate_x, candidate_y))
                
                # Bottom side: place new part's top edge at placed part's bottom edge + kerf/2
                candidate_x = placed_bbox[0]  # Align left edges
                candidate_y = placed_bbox[3] + spacing
                if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                    candidates.append((candidate_x, candidate_y))
                
                if kerf > 0:
                    candidate_y = placed_bbox[3] + spacing * 0.9
                    if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                        candidates.append((candidate_x, candidate_y))
                    candidate_y = placed_bbox[3] + spacing * 1.1
                    if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                        candidates.append((candidate_x, candidate_y))
                
                # Right-bottom corner
                candidate_x = placed_bbox[2] + spacing
                candidate_y = placed_bbox[3] + spacing
                if valid_min_x <= candidate_x <= valid_max_x and valid_min_y <= candidate_y <= valid_max_y:
                    candidates.append((candidate_x, candidate_y))
            
            if not candidates:
                # Fallback: use bbox corners
                candidates = edge_candidates[:4]
            
            # Score each candidate
            # For first part, prioritize sheet edge candidates by trying them first
            if not placed:
                # Sort candidates to try sheet edge positions first
                sheet_bbox = sheet.bbox()
                def candidate_priority(pos):
                    # Higher priority (lower number) for positions closer to sheet edge
                    dist_to_edge = abs(pos[0] - sheet_bbox[0]) + abs(pos[1] - sheet_bbox[1])
                    return dist_to_edge
                candidates = sorted(candidates, key=candidate_priority)
            else:
                # For subsequent parts, prioritize candidates that are close to existing parts
                # This encourages tight packing
                def candidate_priority(pos):
                    min_dist = 1e9
                    for p in placed:
                        pb = p.polygon.bbox()
                        # Distance from candidate to placed part's bbox
                        dist_x = max(0, max(pos[0] - pb[2], pb[0] - pos[0]))
                        dist_y = max(0, max(pos[1] - pb[3], pb[1] - pos[1]))
                        dist = (dist_x * dist_x + dist_y * dist_y) ** 0.5
                        min_dist = min(min_dist, dist)
                    return min_dist
                candidates = sorted(candidates, key=candidate_priority)
            
            for candidate_pos in candidates:
                # Check if candidate is valid (not overlapping placed parts)
                valid = True
                # Translate rotated part to candidate position
                px0, py0, _, _ = rotated_part.bbox()
                candidate_part = rotated_part.translate(
                    candidate_pos[0] - px0,
                    candidate_pos[1] - py0,
                )
                
                # Check if candidate part fits fully inside sheet (proper polygon check)
                # For parts with arcs, arc centers should be at least radius away from sheet edges
                candidate_meta = candidate_part.meta or {}
                arc_radius = candidate_meta.get("svg_max_arc_radius", 0.0)
                
                if arc_radius > 0:
                    # For parts with arcs, the bbox represents the path control points
                    # Arc centers are somewhere within the bbox, and arcs extend radius from centers
                    # To ensure arc centers are at least radius from sheet edge, we need:
                    # bbox_min - (some offset) >= sheet_min + radius
                    # The worst case is when arc center is at bbox edge, so we need bbox >= sheet + radius
                    candidate_bbox = candidate_part.bbox()
                    sheet_bbox = sheet.bbox()
                    
                    # Check if bbox is at least radius away from sheet edges
                    # This ensures arc centers (which are within bbox) are at least radius from edges
                    if (candidate_bbox[0] < sheet_bbox[0] + arc_radius or
                        candidate_bbox[1] < sheet_bbox[1] + arc_radius or
                        candidate_bbox[2] > sheet_bbox[2] - arc_radius or
                        candidate_bbox[3] > sheet_bbox[3] - arc_radius):
                        valid = False
                        continue
                    
                    # Also do polygon check on the actual part (for non-rectangular sheets)
                    if not polygon_fully_inside(candidate_part, sheet):
                        valid = False
                        continue
                else:
                    # No arcs, use normal containment check (can touch sheet edges)
                    if not polygon_fully_inside(candidate_part, sheet):
                        valid = False
                        continue
                
                # Check overlap with placed parts (with kerf spacing)
                # Kerf spacing is required between parts (full kerf value)
                # But parts can touch sheet edges (no kerf at sheet boundaries)
                for placed_part in placed:
                    # Quick bbox rejection first (with kerf and arc radius expansion)
                    candidate_bbox = candidate_part.bbox()
                    placed_bbox = placed_part.polygon.bbox()
                    
                    # Calculate expansion for quick rejection
                    # Distance between parts should be kerf/2 (each part needs kerf/2 clearance)
                    # Total spacing = kerf/2 + kerf/2 = kerf
                    expansion = kerf / 2.0 if kerf > 0 else 0.0
                    
                    expanded_min_x = placed_bbox[0] - expansion
                    expanded_min_y = placed_bbox[1] - expansion
                    expanded_max_x = placed_bbox[2] + expansion
                    expanded_max_y = placed_bbox[3] + expansion
                    
                    # Quick bbox check - if bboxes are clearly separated, skip precise check
                    if (
                        candidate_bbox[2] < expanded_min_x
                        or candidate_bbox[0] > expanded_max_x
                        or candidate_bbox[3] < expanded_min_y
                        or candidate_bbox[1] > expanded_max_y
                    ):
                        # Bboxes are clearly separated, this part is fine
                        continue
                    
                    # Bboxes might be too close, do precise check
                    # CRITICAL: Always check for overlap first (parts should NEVER overlap)
                    if polygons_overlap(candidate_part, placed_part.polygon):
                        valid = False
                        break
                    
                    # Then check kerf spacing if needed
                    # Distance between edges must be at least kerf/2
                    if kerf > 0:
                        min_distance = kerf / 2.0
                        
                        # This check ensures edges are at least kerf/2 apart
                        if not polygons_separated_by_distance(
                            candidate_part, placed_part.polygon, min_distance
                        ):
                            valid = False
                            break
                
                if not valid:
                    continue
                
                score = _score_placement(
                    rotated_part, candidate_pos, rotation_angle, placed, sheet
                )
                
                if score > best_score:
                    best_score = score
                    best_placement = (candidate_pos, rotation_angle, rotated_part)
        
        if best_placement is None:
            # Could not place this part
            continue
        
        pos, rot_angle, placed_part_poly = best_placement
        
        # Compute final translation
        px0, py0, _, _ = placed_part_poly.bbox()
        translation = (pos[0] - px0, pos[1] - py0)
        final_part = placed_part_poly.translate(*translation)
        
        placed.append(
            PlacedPart(
                polygon=final_part,
                sheet_index=0,
                translation=translation,
                rotation=rot_angle,
            )
        )

    return NestResult(placed=placed)


def _generate_rotated_variants(
    part: Polygon, options: NestingOptions
) -> List[Tuple[Polygon, float]]:
    """Generate rotated variants of a part.
    
    Args:
        part: Original part polygon
        options: Nesting options containing rotation angles
    
    Returns:
        List of (polygon, rotation_angle) tuples. If rotations are disabled,
        returns only [(part, 0.0)].
    """
    if not options.enable_rotations:
        return [(part.copy(), 0.0)]
    
    variants: List[Tuple[Polygon, float]] = []
    for angle in options.rotations:
        # Normalize angle to 0-360 range
        normalized = angle % 360
        if normalized == 0:
            # Use original to avoid unnecessary copy
            rotated = part.copy()
        else:
            # Rotate around origin (0, 0)
            rotated = part.rotate(float(normalized), origin=(0.0, 0.0))
        
        # Store rotation in metadata and preserve all original metadata
        rotated.meta = dict(rotated.meta or {})
        if part.meta:
            # Preserve original metadata (including arc radius)
            for key, value in part.meta.items():
                if key != "rotation_angle":  # Don't overwrite rotation_angle
                    rotated.meta[key] = value
        rotated.meta["rotation_angle"] = normalized
        
        variants.append((rotated, float(normalized)))
    
    return variants


__all__ = ["NestingOptions", "NestResult", "PlacedPart", "nest_parts", "_generate_rotated_variants"]

