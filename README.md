# pynest

A Python reimplementation of the Deepnest nesting engine for optimal 2D part layout on sheets. This library provides efficient algorithms for packing polygonal shapes onto rectangular or polygonal sheets, with support for rotations and tight packing strategies.

## Features

- **Geometric Nesting**: Pack multiple polygonal parts onto sheets with optimal space utilization
- **Rotation Support**: Automatically try multiple rotations (0°, 90°, 180°, 270°) to find better fits
- **Multiple Input Formats**: Load parts from SVG files (polygons, polylines, paths with arcs) and DXF files
- **Precise Geometry**: Robust geometric operations including overlap detection, containment checks, and distance calculations
- **Interactive UI**: Tkinter-based graphical interface for visualization and testing
- **Command-Line Interface**: Batch processing via CLI

## Installation

### Requirements

- Python 3.10 or higher
- pip

### Install from Source

```bash
# Clone the repository
git clone https://github.com/sarweshsoman/Pynest.git
cd Pynest

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install in editable mode with development dependencies
pip install -e .[dev]
```

## Quick Start

### Using the Library

```python
from pynest import load_parts_from_svg, nest, export_svg
from pynest.geometry.types import rect

# Load parts from SVG
parts = load_parts_from_svg("parts.svg")

# Define a sheet (rectangular)
sheet = rect(0, 0, 1000, 600)

# Run nesting
result = nest(parts, [sheet])

# Export result as SVG
svg_output = export_svg(result, [sheet])
print(svg_output)
```

### Using the Tkinter UI

```bash
python -m ui.tk_app
```

The UI allows you to:
- Load multiple SVG or DXF files as parts
- Load a sheet SVG
- Enable/disable rotations
- Visualize the nested layout
- Copy the output SVG

### Using the Command-Line Interface

```bash
python -m pynest.cli sheet.svg part1.svg part2.svg part3.svg
```

## How the Nesting Algorithm Works

The nesting engine uses a **greedy placement algorithm with candidate position sampling** to find optimal layouts. Here's a detailed breakdown:

### 1. Part Preprocessing

**Sorting by Area**: Parts are sorted by area (largest first) to improve packing efficiency. Larger parts are placed first, leaving smaller parts to fill gaps.

```python
sorted_parts = sorted(parts, key=lambda p: abs(p.area()), reverse=True)
```

**Rotation Variants**: For each part, if rotations are enabled, the algorithm generates rotated copies at 0°, 90°, 180°, and 270°. Each variant is considered as a separate candidate during placement.

### 2. Valid Placement Region Calculation

For each part (and rotation variant), the algorithm calculates where the part's bounding box can be placed:

**For Parts with Arcs**:
- Arc centers must be at least `arc_radius` distance from sheet edges
- The bounding box must be offset by `arc_radius` from sheet boundaries
- This ensures arc curves don't extend beyond the sheet

**For Simple Parts**:
- Parts can touch sheet edges (no spacing required at boundaries)
- Valid region spans from sheet edge to `sheet_size - part_size`

### 3. Candidate Position Generation

The algorithm generates multiple candidate positions to evaluate:

**Sheet Edge Positions** (for first part):
- Exact sheet corner (top-left)
- Left edge positions
- Top edge positions
- These are prioritized to maximize sheet utilization

**Grid Sampling**:
- Samples a 25×25 grid within the valid region
- Includes region vertices
- Provides broad coverage of possible placements

**Adjacent to Placed Parts**:
- Right side: `placed_bbox.right + spacing`
- Bottom side: `placed_bbox.bottom + spacing`
- Corner positions
- Fine-tuning positions (0.9× and 1.1× spacing)
- These positions enable tight packing

### 4. Candidate Validation

For each candidate position, the algorithm performs strict validation:

**Sheet Containment Check**:
```python
if not polygon_fully_inside(candidate_part, sheet):
    valid = False
```

- Uses precise polygon-in-polygon checks (not just bounding boxes)
- For arc parts, ensures arc centers are at least `radius` from sheet edges
- Allows parts to touch sheet boundaries

**Overlap Detection**:
```python
if polygons_overlap(candidate_part, placed_part.polygon):
    valid = False
```

- Checks for any geometric overlap with already-placed parts
- Uses edge intersection and point-in-polygon tests
- **Critical**: Parts must never overlap, even slightly

**Distance Validation** (when kerf > 0):
```python
if not polygons_separated_by_distance(candidate_part, placed_part.polygon, min_distance):
    valid = False
```

- Ensures minimum distance between part edges
- Handles complex shapes including arcs
- Uses segment-to-segment distance calculations

### 5. Placement Scoring

Valid candidates are scored to select the best placement:

**First Part Scoring**:
```python
# Strongly prefer sheet edge positions
if abs(position[0] - sheet_bbox[0]) < 1e-3:  # Left edge
    edge_bonus += 1000000.0
if abs(position[1] - sheet_bbox[1]) < 1e-3:  # Top edge
    edge_bonus += 1000000.0
score = edge_bonus - position[0] * 100.0 - position[1] * 1000.0
```

- Massive bonus for exact sheet edge positions
- Prefers top-left corner (minimize X and Y)
- Ensures efficient sheet utilization from the start

**Subsequent Parts Scoring**:
```python
# Find minimum distance to any placed part
min_dist_to_placed = min(distances_to_all_placed_parts)

# Compute total bounding box of all placed parts
total_bbox = union_of_all_placed_parts

# Score: prefer close to existing parts, compact layout
score = -min_dist_to_placed * 1000000.0 - area * 0.1 - position[1] * 100.0 - position[0] * 1.0
```

- Heavily penalizes large distances (encourages tight packing)
- Prefers lower Y positions (fill from top)
- Prefers lower X positions (fill from left)
- Minimizes total bounding box area (compact layout)

### 6. Placement Selection

The candidate with the highest score is selected and added to the placed parts list. The process repeats for the next part.

### 7. Geometric Operations

The algorithm relies on several geometric primitives:

**Polygon Overlap Detection**:
- Checks edge intersections between polygons
- Uses point-in-polygon tests for containment
- Handles complex shapes including concave polygons

**Distance Calculation**:
- Computes minimum distance between two polygons
- Checks vertex-to-edge distances
- Checks edge-to-edge distances (critical for parallel edges)
- Handles collinear and parallel segments correctly

**Containment Check**:
- Verifies polygon is fully inside another polygon
- Uses ray-casting algorithm
- Accounts for arc bulge beyond bounding boxes

## API Reference

### Core Functions

#### `load_parts_from_svg(path: str) -> list[Polygon]`
Load polygonal parts from an SVG file. Supports:
- `<polygon>` elements
- `<polyline>` elements
- `<path>` elements (including arc commands)

#### `load_parts_from_dxf(path: str) -> list[Polygon]`
Load polygonal parts from a DXF file (polylines).

#### `nest(parts, sheets, options=None) -> NestResult`
Run the nesting engine.

**Parameters**:
- `parts`: Iterable of `Polygon` objects to nest
- `sheets`: Iterable of `Polygon` objects representing available sheets
- `options`: Optional `NestingOptions` configuration

**Returns**: `NestResult` containing list of `PlacedPart` objects

#### `export_svg(result, sheets) -> str`
Export nesting result as SVG string.

### Data Structures

#### `Polygon`
Represents a 2D polygon with methods:
- `bbox() -> Tuple[float, float, float, float]`: Get bounding box (min_x, min_y, max_x, max_y)
- `area() -> float`: Calculate signed area
- `translate(dx, dy) -> Polygon`: Create translated copy
- `rotate(angle_deg, center) -> Polygon`: Create rotated copy

#### `NestingOptions`
Configuration for nesting:
- `spacing: float = 1.0`: Base spacing between parts
- `blade_thickness: float = 0.0`: Kerf/blade thickness (currently unused)
- `rotations: Tuple[int, ...] = (0, 90, 180, 270)`: Rotation angles to try
- `enable_rotations: bool = True`: Whether to allow rotations

#### `NestResult`
Result of nesting operation:
- `placed: List[PlacedPart]`: List of successfully placed parts

#### `PlacedPart`
Represents a placed part:
- `polygon: Polygon`: The placed polygon
- `sheet_index: int`: Index of sheet it was placed on
- `translation: Point`: Translation applied
- `rotation: float`: Rotation angle in degrees

## Architecture

The library is organized into several modules:

### `pynest.geometry`
Core geometric primitives and operations:
- **`types.py`**: `Point` and `Polygon` data structures
- **`ops.py`**: Geometric operations (overlap, containment, distance)
- **`minkowski.py`**: Minkowski sum operations (for future NFP implementation)

### `pynest.nesting`
Nesting algorithm:
- **`engine.py`**: Main nesting logic and placement algorithm

### `pynest.io`
File I/O:
- **`svg.py`**: SVG parsing and export
- **`dxf.py`**: DXF parsing

### `ui`
User interface:
- **`tk_app.py`**: Tkinter-based GUI

## Examples

### Example 1: Simple Rectangular Parts

```python
from pynest import nest
from pynest.geometry.types import rect

# Create some rectangular parts
parts = [
    rect(0, 0, 50, 50),
    rect(0, 0, 30, 30),
    rect(0, 0, 40, 40),
]

# Define sheet
sheet = rect(0, 0, 200, 100)

# Nest parts
result = nest(parts, [sheet])

print(f"Placed {len(result.placed)} out of {len(parts)} parts")
```

### Example 2: Load from SVG with Rotations

```python
from pynest import load_parts_from_svg, nest, export_svg
from pynest.nesting.engine import NestingOptions

# Load parts
parts = load_parts_from_svg("my_parts.svg")

# Create sheet
from pynest.geometry.types import rect
sheet = rect(0, 0, 1000, 600)

# Nest with rotations enabled
options = NestingOptions(enable_rotations=True)
result = nest(parts, [sheet], options=options)

# Export result
svg = export_svg(result, [sheet])
with open("output.svg", "w") as f:
    f.write(svg)
```

### Example 3: Multiple Sheets

```python
from pynest import nest
from pynest.geometry.types import rect

parts = load_parts_from_svg("many_parts.svg")

# Multiple sheets
sheets = [
    rect(0, 0, 1000, 600),
    rect(0, 0, 800, 400),
]

result = nest(parts, sheets)
# Parts are placed on first available sheet
```

## Development

### Running Tests

```bash
pytest
```

### Code Structure

- Tests are in the `tests/` directory
- Main library code is in `pynest/`
- UI code is in `ui/`

### Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## Limitations and Future Work

### Current Limitations

- **Single Sheet Focus**: Currently optimized for single-sheet nesting (multi-sheet support is basic)
- **No NFP Implementation**: Uses candidate sampling instead of No-Fit Polygons (NFP) for placement
- **Greedy Algorithm**: Doesn't backtrack or try all combinations
- **No Optimization**: Doesn't minimize number of sheets or maximize utilization

### Planned Improvements

- Full NFP (No-Fit Polygon) implementation for more precise placement
- IFP (Inner-Fit Polygon) for sheet boundary handling
- Genetic algorithm or simulated annealing for better solutions
- Multi-sheet optimization
- Kerf/blade thickness support (currently disabled)
- Performance optimizations (spatial indexing, parallel processing)

## License

MIT License - see LICENSE file for details

## Acknowledgments

Inspired by [Deepnest](https://github.com/Jack000/Deepnest), a powerful nesting tool for laser cutting and CNC machining.

## Support

For issues, questions, or contributions, please open an issue on GitHub:

- https://github.com/sarweshsoman/Pynest/issues
