import os
import tempfile

from pynest.io.svg import load_parts_from_svg
from pynest.io.dxf import load_parts_from_dxf


def _write_temp(contents: str, suffix: str) -> str:
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    with open(path, "w", encoding="utf8") as f:
        f.write(contents)
    return path


def test_load_simple_svg_polygon() -> None:
    svg = \"\"\"<svg xmlns=\"http://www.w3.org/2000/svg\"><polygon points=\"0,0 10,0 10,10 0,10\"/></svg>\"\"\"  # noqa: E501
    path = _write_temp(svg, \".svg\")
    try:
        polys = load_parts_from_svg(path)
        assert len(polys) == 1
        assert len(polys[0].points) == 4
    finally:
        os.remove(path)


def test_load_simple_dxf_polyline() -> None:
    dxf = \"\"\"\n0\nSECTION\n2\nENTITIES\n0\nLWPOLYLINE\n10\n0\n20\n0\n10\n10\n20\n0\n10\n10\n20\n10\n10\n0\n20\n10\n0\nENDSEC\n0\nEOF\n\"\"\"  # noqa: E501
    path = _write_temp(dxf, \".dxf\")
    try:
        polys = load_parts_from_dxf(path)
        assert len(polys) >= 1
    finally:
        os.remove(path)

