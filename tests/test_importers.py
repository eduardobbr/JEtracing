"""Testes dos importadores."""

import glob
import json
import math
import os

import ezdxf
import pytest

from jetracing.core.geometry import bounds, signed_area
from jetracing.importers import load_drawing
from jetracing.importers.base import DrawingError
from jetracing.importers.gcode import parse_gcode

from .conftest import EXAMPLES, ROOT


def dxf(tmp_path, draw, units=4, version="R2010"):
    """Cria um DXF temporário e o importa."""
    doc = ezdxf.new(version)
    if version != "R12":
        doc.header["$INSUNITS"] = units
    draw(doc)
    path = str(tmp_path / "t.dxf")
    doc.saveas(path)
    return load_drawing(path)


def write(tmp_path, name, text, encoding="utf-8"):
    """Grava um arquivo temporário e devolve o caminho."""
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    return str(path)


def size(result):
    """Dimensões do desenho importado."""
    b = bounds(result.contours)
    return b[2] - b[0], b[3] - b[1]


@pytest.mark.parametrize(
    "path",
    sorted(glob.glob(EXAMPLES + "/*")) + [os.path.join(ROOT, "jetracing_sign.dxf")],
)
def test_all_samples_load(path):
    result = load_drawing(path)
    assert result.contours
    assert max(size(result)) < 1000


def test_dxf_arc_angles_are_degrees(tmp_path):
    r = dxf(tmp_path, lambda d: d.modelspace().add_arc((0, 0), 10, 0, 90))
    pts = r.contours[0].points
    assert pts[0] == pytest.approx((10, 0), abs=1e-6)
    assert pts[-1] == pytest.approx((0, 10), abs=1e-6)
    assert size(r) == pytest.approx((10, 10), abs=0.05)


def test_dxf_bulge_replaces_chord(tmp_path):
    def draw(doc):
        pts = [(0, 0, 0, 0, 1), (10, 10, 0, 0, 1)]
        doc.modelspace().add_lwpolyline(pts, close=True)

    r = dxf(tmp_path, draw)
    assert len(r.contours) == 1 and r.contours[0].closed
    expected = math.pi * 50
    assert abs(signed_area(r.contours[0].points)) == pytest.approx(expected, rel=0.01)


def test_dxf_r12_polyline_spline_ellipse_block(tmp_path):
    r = dxf(
        tmp_path,
        lambda d: d.modelspace().add_polyline2d([(0, 0), (9, 0), (9, 9)], close=True),
        version="R12",
    )
    assert r.contours[0].closed

    def draw(doc):
        msp = doc.modelspace()
        msp.add_spline([(0, 0), (5, 5), (10, 0)])
        msp.add_ellipse((50, 0), (10, 0), 0.5)
        block = doc.blocks.new("B")
        block.add_circle((0, 0), 1)
        msp.add_blockref("B", (100, 0), dxfattribs={"xscale": 3, "yscale": 3})

    r = dxf(tmp_path, draw)
    assert len(r.contours) == 3
    assert max(p[0] for c in r.contours for p in c.points) == pytest.approx(103)


def test_dxf_units(tmp_path):
    def line(length):
        return lambda d: d.modelspace().add_line((0, 0), (length, 0))

    assert size(dxf(tmp_path, line(2), units=1))[0] == pytest.approx(50.8)
    wrong = dxf(tmp_path, line(500), units=6)
    assert size(wrong)[0] == pytest.approx(500)
    assert "metros" in wrong.warnings[0]


def test_dxf_hidden_layer_and_unsupported_are_reported(tmp_path):
    def draw(doc):
        doc.layers.add("H").off()
        msp = doc.modelspace()
        msp.add_line((0, 0), (1, 1), dxfattribs={"layer": "H"})
        msp.add_point((0, 0))
        msp.add_circle((0, 0), 5)

    r = dxf(tmp_path, draw)
    text = " ".join(r.warnings)
    assert len(r.contours) == 1
    assert "ocultas" in text and "POINT" in text


def test_dxf_without_geometry_fails_clearly(tmp_path):
    with pytest.raises(DrawingError, match="POINT"):
        dxf(tmp_path, lambda d: d.modelspace().add_point((0, 0)))


def test_helpful_errors(tmp_path):
    with pytest.raises(DrawingError, match="DWG"):
        load_drawing(write(tmp_path, "a.dxf", "AC1032 lixo"))
    with pytest.raises(DrawingError, match="Corel"):
        load_drawing(write(tmp_path, "a.cdr", "x"))
    with pytest.raises(DrawingError, match="vazio"):
        load_drawing(write(tmp_path, "a.dxf", ""))
    with pytest.raises(DrawingError, match="não encontrado"):
        load_drawing(str(tmp_path / "nada.dxf"))
    for name in ("a.dxf", "a.svg", "a.json"):
        with pytest.raises(DrawingError):
            load_drawing(write(tmp_path, name, "isto não é um desenho"))


def test_json_formats_and_bom(tmp_path):
    circle = {"type": "circle", "cx": 0, "cy": 0, "radius": 5}
    line = {"x1": 0, "y1": 0, "x2": 5, "y2": 0}
    for data in ({"shapes": [circle]}, [circle], {"circles": [circle], "lines": []}):
        path = write(tmp_path, "ação.json", json.dumps(data), "utf-8-sig")
        assert load_drawing(path).contours[0].closed
    path = write(tmp_path, "b.json", json.dumps({"lines": [line]}))
    assert not load_drawing(path).contours[0].closed
    with pytest.raises(DrawingError, match="radius"):
        load_drawing(write(tmp_path, "c.json", '[{"type":"circle","cx":0,"cy":0}]'))


def test_svg_units_flip_and_transform(tmp_path):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" '
        'viewBox="0 0 200 100"><g transform="translate(20 0)">'
        '<rect x="0" y="0" width="40" height="20" rx="4"/></g>'
        '<path d="M0 100 C 0 80 40 80 40 100 Z M100 100 h10 v-10 z"/>'
        "<text>oi</text></svg>"
    )
    r = load_drawing(write(tmp_path, "a.svg", svg))
    assert len(r.contours) == 3 and all(c.closed for c in r.contours)
    box = bounds([r.contours[0]])
    assert box == pytest.approx((10, -10, 30, 0), abs=0.01)
    assert any("text" in w for w in r.warnings)


def test_svg_circle_and_use(tmp_path):
    svg = (
        '<svg width="96" height="96" xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<defs><circle id="c" r="48"/></defs>'
        '<use xlink:href="#c" x="48" y="48"/></svg>'
    )
    r = load_drawing(write(tmp_path, "a.svg", svg))
    assert size(r) == pytest.approx((25.4, 25.4), abs=0.05)


def test_gcode_lines_arcs_and_modes():
    r = parse_gcode("G20 G91 (nota X9)\nG0 X1\nG1 X1 F10\nY1\nG0 X5\nG21 G90 G1 X0")
    assert len(r.contours) == 2
    assert r.contours[0].points[-1] == pytest.approx((50.8, 25.4))
    full = parse_gcode("G21 G90\nG0 X10 Y0\nG3 X10 Y0 I-10 J0")
    assert full.contours[0].closed
    assert signed_area(full.contours[0].points) == pytest.approx(314, abs=2)
    for code in ("G2 X10 Y0 R5", "G2 X10 Y0 I5 J0", "G90.1 G2 X10 Y0 I5 J0"):
        ys = [p[1] for p in parse_gcode(code).contours[0].points]
        assert max(ys) == pytest.approx(5, abs=0.05) and min(ys) > -0.01


def test_gcode_wrong_ij_mode_is_reported():
    with pytest.raises(DrawingError, match="linha 2"):
        parse_gcode("G0 X100 Y100\nG2 X110 Y100 I105 J100")
