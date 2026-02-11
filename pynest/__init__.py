"""Public API for the pynest library.

This module exposes high-level functions for loading parts, performing nesting,
and exporting results. Internals live in subpackages like `geometry`, `nesting`,
and `io`.
"""

from __future__ import annotations

from typing import Any, Iterable

from .geometry.types import Polygon
from .nesting.engine import NestingOptions, NestResult, nest_parts
from .io.svg import (
    load_parts_from_svg as _load_parts_from_svg,
    export_layout_to_svg as _export_layout_to_svg,
)
from .io.dxf import load_parts_from_dxf as _load_parts_from_dxf


def load_parts_from_svg(path: str) -> list[Polygon]:
    """Load polygonal parts from an SVG file.

    This is a thin wrapper around the SVG IO module.
    """

    return _load_parts_from_svg(path)


def load_parts_from_dxf(path: str) -> list[Polygon]:
    """Load polygonal parts from a DXF file."""

    return _load_parts_from_dxf(path)


def nest(
    parts: Iterable[Polygon],
    sheets: Iterable[Polygon],
    options: NestingOptions | None = None,
) -> NestResult:
    """Run the nesting engine on the given parts and sheets.

    Parameters
    ----------
    parts:
        Polygons representing parts to be nested.
    sheets:
        Polygons representing available sheet areas.
    options:
        Configuration for the nesting run. If omitted, sensible defaults are used.
    """

    if options is None:
        options = NestingOptions()
    return nest_parts(list(parts), list(sheets), options)


def export_svg(result: NestResult, sheets: list[Polygon]) -> str:
    """Export a :class:`NestResult` and sheet polygons as an SVG string."""

    return _export_layout_to_svg(sheets, result.placed)


__all__ = [
    "Polygon",
    "NestingOptions",
    "NestResult",
    "load_parts_from_svg",
    "load_parts_from_dxf",
    "nest",
    "export_svg",
]
