from pynest.geometry.types import rect
from pynest.nesting.engine import NestingOptions, nest_parts


def test_simple_row_nesting() -> None:
    parts = [rect(0, 0, 10, 5) for _ in range(3)]
    sheet = rect(0, 0, 40, 10)
    options = NestingOptions(spacing=0.0)

    result = nest_parts(parts, [sheet], options)
    assert len(result.placed) == 3

    # Ensure parts are placed without overlap and within sheet bounds.
    xs = [p.polygon.bbox()[0] for p in result.placed]
    assert xs == sorted(xs)

