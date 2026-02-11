from pynest.geometry.types import Polygon, rect, ring_area
from pynest.geometry.minkowski import minkowski_sum


def test_rect_area_and_bbox() -> None:
    p = rect(0, 0, 10, 5)
    assert abs(p.area()) == 50.0
    assert p.bbox() == (0.0, 0.0, 10.0, 5.0)


def test_minkowski_sum_simple() -> None:
    a = rect(0, 0, 1, 1)
    b = rect(0, 0, 1, 1)
    c = minkowski_sum(a, b)
    # Result should be a 2x2 square (within float tolerance).
    min_x, min_y, max_x, max_y = c.bbox()
    assert abs(min_x - 0.0) < 1e-6
    assert abs(min_y - 0.0) < 1e-6
    assert abs(max_x - 2.0) < 1e-6
    assert abs(max_y - 2.0) < 1e-6

