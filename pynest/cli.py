"""Simple command-line interface for pynest.

Examples:

    # One sheet SVG, one or more part SVGs
    python -m pynest.cli sheet.svg part1.svg part2.svg > nested_output.svg
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import export_svg, load_parts_from_svg, nest


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if len(argv) < 2:
        print(
            "Usage: python -m pynest.cli SHEET.svg PART1.svg [PART2.svg ...]",
            file=sys.stderr,
        )
        return 1

    sheet_path = Path(argv[0])
    part_paths = [Path(p) for p in argv[1:]]

    sheets = load_parts_from_svg(str(sheet_path))
    if not sheets:
        print(f"[pynest] No sheet polygons found in {sheet_path}", file=sys.stderr)
        return 1

    parts = []
    for p in part_paths:
        new_parts = load_parts_from_svg(str(p))
        print(f"[pynest] Loaded {len(new_parts)} parts from {p}", file=sys.stderr)
        parts.extend(new_parts)

    print(
        f"[pynest] Total parts: {len(parts)}; sheets: {len(sheets)}",
        file=sys.stderr,
    )

    result = nest(parts, sheets)
    print(f"[pynest] Placed {len(result.placed)} parts.", file=sys.stderr)

    svg = export_svg(result, sheets)
    # Emit SVG to stdout so it can be redirected to a file.
    sys.stdout.write(svg)
    return 0


if __name__ == "__main__":  # pragma: no cover - manual entry
    raise SystemExit(main())

