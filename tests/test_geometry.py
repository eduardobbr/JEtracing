"""Testes da geometria básica."""

import math

import pytest

from jetracing.core.geometry import (
    Contour,
    arc_points,
    ccw_sweep,
    join_contours,
    make_contour,
    offset_polygon,
    signed_area,
)

SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]


@pytest.mark.parametrize("radius", [0.5, 10, 500])
def test_circle_stays_within_tolerance(radius):
    pts = arc_points(3, 4, radius, 0, 360, 0.02)
    for a, b in zip(pts, pts[1:]):
        mid = math.hypot((a[0] + b[0]) / 2 - 3, (a[1] + b[1]) / 2 - 4)
        assert radius - mid <= 0.0201
    assert len(pts) > 8


def test_arc_crossing_zero_takes_short_way():
    assert ccw_sweep(350, 10) == pytest.approx(20)
    assert ccw_sweep(0, 360) == 360


def test_invalid_radius_and_coordinates():
    with pytest.raises(ValueError):
        arc_points(0, 0, 0, 0, 90)
    with pytest.raises(ValueError):
        make_contour([(0, 0), (float("nan"), 1)])


def test_join_shuffled_lines_into_closed_square():
    lines = [
        Contour([SQUARE[0], SQUARE[1]]),
        Contour([SQUARE[3], SQUARE[2]]),
        Contour([SQUARE[0], SQUARE[3]]),
        Contour([SQUARE[1], SQUARE[2]]),
        Contour([SQUARE[1], SQUARE[0]]),  # repetida, invertida
    ]
    joined, repeated = join_contours(lines)
    assert repeated == 1
    assert len(joined) == 1 and joined[0].closed
    assert abs(signed_area(joined[0].points)) == pytest.approx(100)


def test_offset_grows_shrinks_and_collapses():
    for ring in (SQUARE, SQUARE[::-1]):
        assert signed_area(offset_polygon(ring, 1)[0]) == pytest.approx(144)
        assert signed_area(offset_polygon(ring, -1)[0]) == pytest.approx(64)
    assert offset_polygon(SQUARE, -6) == []
