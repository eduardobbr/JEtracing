"""Testes do imã, das folgas e das operações avançadas."""

import pytest

from jetracing.core import edit, modify
from jetracing.core.geometry import Contour, bounds, signed_area
from jetracing.core.snap import SnapIndex, as_circle, corner_indices

TABLE = (0.0, 0.0, 1000.0, 1000.0)


def rect(x, y, w, h):
    return edit.rectangle((x, y), (x + w, y + h))


def test_circle_detection():
    center, radius = as_circle(edit.circle((5, 6), 30))
    assert center == pytest.approx((5, 6)) and radius == pytest.approx(30)
    assert as_circle(edit.polygon((0, 0), (50, 0), 12)) is None
    assert as_circle(rect(0, 0, 5, 5)) is None
    assert len(corner_indices(rect(0, 0, 5, 5))) == 4


def test_snap_priorities():
    index = SnapIndex([rect(100, 100, 100, 50), edit.circle((400, 400), 40)], TABLE)
    assert index.find((101, 99), 3, 1).kind == "ponta"
    assert index.find((151, 101), 3, 1).point == (150, 100)
    assert index.find((401, 399), 3, 1).kind == "centro"
    on = index.find((130, 101.5), 3, 1)
    assert on.kind == "sobre a linha" and on.point == pytest.approx((130, 100))
    assert index.find((600.4, 700.3), 3, 1).point == (600, 700)
    aligned = index.find((201, 703.2), 3, 1)
    assert aligned.kind == "alinhado" and aligned.point[0] == 200 and aligned.guides
    assert index.find((101, 99), 3, 0, exclude={0}).kind != "ponta"


def test_snap_crossing():
    lines = [Contour([(0, 0), (100, 100)]), Contour([(0, 80), (100, 0)])]
    snap = SnapIndex(lines, TABLE).find((45, 44), 3, 0)
    assert snap.kind == "cruzamento" and snap.point[0] == pytest.approx(44.44, abs=0.01)


def test_gaps_between_parts_and_table():
    parts = [rect(100, 100, 50, 50), rect(180, 110, 50, 50), rect(100, 400, 50, 50)]
    gaps = SnapIndex(parts, TABLE).gaps(bounds([parts[0]]), {0})
    sizes = {(g.to_table, round(g.size)) for g in gaps}
    assert sizes == {(True, 100), (False, 30), (False, 250)}
    assert len(gaps) == 4


def test_gaps_for_hole_inside_part():
    parts = [rect(100, 100, 200, 100), rect(120, 130, 40, 40)]
    gaps = SnapIndex(parts, TABLE).gaps(bounds([parts[1]]), {1})
    assert sorted(round(g.size) for g in gaps) == [20, 30, 30, 140]


def test_align_box_to_neighbour():
    index = SnapIndex([rect(100, 100, 50, 50), rect(0, 0, 10, 10)], TABLE)
    dx, dy, guides = index.align_box((300, 98, 340, 138), 4, {1})
    assert dy == pytest.approx(2) and guides


def test_fit_and_align():
    part = rect(10, 10, 20, 10)
    assert bounds(modify.fit_to_box([part], (0, 0, 50, 40))) == (0, 0, 50, 40)
    with pytest.raises(ValueError):
        modify.fit_to_box([part], (0, 0, 0, 40))
    assert bounds(modify.align([part], "hcenter", TABLE))[0] == 490
    pair = modify.align([part, rect(100, 50, 5, 5)], "top", TABLE)
    assert bounds([pair[0]])[3] == bounds([pair[1]])[3] == 55


def test_fillet_reduces_area_both_ways():
    for pts in (
        [(0, 0), (50, 0), (50, 50), (0, 50)],
        [(0, 0), (0, 50), (50, 50), (50, 0)],
    ):
        part = modify.fillet(Contour(pts, True), 1, 10)
        assert abs(signed_area(part.points)) == pytest.approx(2500 - 21.46, abs=0.2)
    with pytest.raises(ValueError, match="máximo"):
        modify.fillet(rect(0, 0, 50, 50), 0, 60)


def test_parallel():
    assert bounds(modify.parallel(rect(0, 0, 50, 50), -5)) == (5, 5, 45, 45)
    with pytest.raises(ValueError):
        modify.parallel(rect(0, 0, 50, 50), -30)
    with pytest.raises(ValueError):
        modify.parallel(Contour([(0, 0), (1, 0)]), 5)


def test_trim():
    line = Contour([(0, 50), (200, 50)])
    walls = [Contour([(50, 0), (50, 100)]), Contour([(150, 0), (150, 100)])]
    removed, kept = modify.trim_span([line] + walls, 0, (100, 50))
    assert removed == [(50, 50), (150, 50)] and len(kept) == 2
    box = rect(50, 0, 100, 100)
    removed, kept = modify.trim_span([box, line], 0, (100, 100))
    assert len(kept) == 1 and bounds(kept) == (50, 0, 150, 50)
    removed, kept = modify.trim_span([box, line], 0, (100, 0))
    assert bounds(kept) == (50, 50, 150, 100)
    assert modify.trim_span([box], 0, (100, 0))[1] == []


def test_array_and_vertices():
    copies = modify.array_copies([rect(0, 0, 10, 10)], 3, 2, 5, 5)
    assert len(copies) == 5 and bounds(copies)[2] == 40
    with pytest.raises(ValueError):
        modify.array_copies([rect(0, 0, 10, 10)], 0, 2, 5, 5)
    new, k = modify.insert_vertex(rect(0, 0, 10, 10), (5, 1))
    assert new.points[k] == (5, 0)
    assert len(modify.remove_vertex(new, k).points) == 4
    assert modify.remove_vertex(Contour([(0, 0), (1, 1)]), 0) is None
