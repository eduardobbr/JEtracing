"""Testes das operações de desenho."""

import math

import pytest

from jetracing.core import edit
from jetracing.core.geometry import bounds


def test_shapes():
    assert bounds([edit.rectangle((10, 5), (0, 0))]) == (0, 0, 10, 5)
    assert len(edit.polygon((0, 0), (10, 0), 6).points) == 6
    arc = edit.arc_through((10, 0), (0, 10), (-10, 0))
    assert not arc.closed and bounds([arc])[1] == pytest.approx(0, abs=1e-6)
    cw = edit.arc_through((-10, 0), (0, 10), (10, 0))
    assert bounds([cw])[3] == pytest.approx(10, abs=0.02)


def test_degenerate_shapes():
    assert edit.rectangle((0, 0), (0, 5)) is None
    assert edit.circle((0, 0), 0) is None
    assert edit.arc_through((0, 0), (1, 1), (2, 2)) is None
    with pytest.raises(ValueError):
        edit.polygon((0, 0), (1, 0), 2)


def test_transforms():
    square = edit.rectangle((0, 0), (10, 10))
    center = edit.center_of([square])
    assert center == (5, 5)
    assert bounds([edit.scaled(square, 2, center)]) == (-5, -5, 15, 15)
    turned = edit.rotated(square, 45, center)
    assert bounds([turned])[2] == pytest.approx(5 + math.sqrt(50))
    assert bounds([edit.mirrored(square, True, (0, 0))]) == (-10, 0, 0, 10)
    assert square.points[1] == (10, 0)  # original intacto
    with pytest.raises(ValueError):
        edit.scaled(square, 0, center)


def test_typed_points():
    assert edit.parse_point("1,5;2", None, (0, 0)) == (1.5, 2)
    assert edit.parse_point("@10;0", (5, 5), (0, 0)) == (15, 5)
    assert edit.parse_point("20", (0, 0), (0, 3)) == (0, 20)
    for bad in ("", "a;b", "1;2;3", "nan;1"):
        with pytest.raises(ValueError):
            edit.parse_point(bad, (0, 0), (1, 1))
    with pytest.raises(ValueError):
        edit.parse_point("10", None, (0, 0))


def test_history():
    history = edit.History(limit=2)
    state = []
    for i in range(3):
        history.push(state)
        state = state + [edit.circle((i, 0), 1)]
    state = history.undo(state)
    state = history.undo(state)
    assert len(state) == 1 and history.undo(state) is None
    assert len(history.redo(state)) == 2
