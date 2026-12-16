"""Testes do lápis e do botão Cortar."""

import math

import pytest

from jetracing.core.clearspace import crosses_itself
from jetracing.core.freehand import freehand, simplify_path
from jetracing.core.geometry import bounds

from .desktop_helpers import app, mouse  # noqa: F401

BOX = (20.0, 20.0, 620.0, 370.0)


def blob(turns=1.0, shake=0.3):
    """Traço tremido em volta de (300, 200)."""
    count = int(180 * turns)
    return [
        (
            300 + (90 + shake * math.sin(40 * t)) * math.cos(t),
            200 + (60 + shake * math.cos(37 * t)) * math.sin(t),
        )
        for t in (2 * math.pi * turns * i / count for i in range(count + 1))
    ]


@pytest.mark.parametrize("turns", [0.93, 1.0, 1.06])
def test_stroke_closes_even_if_ends_do_not_meet(turns):
    shape = freehand(blob(turns), 0.8, BOX)
    assert shape.closed and not crosses_itself(shape)
    assert bounds([shape]) == pytest.approx((210, 140, 390, 260), abs=4)


def test_stroke_between_edges_divides_the_sheet():
    path = [(x, 200 + 30 * math.sin(x / 60)) for x in range(24, 618, 3)]
    shape = freehand(path, 0.8, BOX)
    assert not shape.closed
    assert shape.points[0][0] == 20 and shape.points[-1][0] == 620
    assert freehand(path, 0.8, None).closed


def test_tiny_stroke_is_ignored():
    assert freehand([(0, 0), (0.1, 0), (0.2, 0.1)], 1, None) is None
    assert freehand([(0, 0)], 1, None) is None
    assert simplify_path([(0, 0), (5, 0.1), (10, 0)], 1) == [(0, 0), (10, 0)]


def test_draw_with_pencil_and_cut(app):
    app.set_block(BOX)
    app.editor.choose_tool("pencil")
    points = blob()
    mouse(app, "<ButtonPress-1>", points[0])
    for p in points[1:]:
        mouse(app, "<B1-Motion>", p, held=True)
    mouse(app, "<ButtonRelease-1>", points[-1], held=True)
    assert len(app.contours) == 1 and app.contours[0].closed
    app.cut()
    assert "M30" in app.gcode and app._playing
    assert "Salvar G-code" in app.status.get()
    app._stop()
