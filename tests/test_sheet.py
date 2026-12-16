"""Testes dos cortes que dividem a placa."""

import pytest

from jetracing.core.block import find_block
from jetracing.core.errors import BadCut, HomeBlocked
from jetracing.core.geometry import Contour
from jetracing.core.router import Router
from jetracing.core.settings import JobSettings
from jetracing.core.sheet import across
from jetracing.core.toolpath import plan_job

from .desktop_helpers import app, click  # noqa: F401

BOX = (150.0, 100.0, 600.0, 350.0)
SHEET = [(150, 100), (600, 100), (600, 350), (150, 350)]


def line(*points):
    """Linha aberta."""
    return Contour(list(points), False)


def plan(cuts, box=BOX):
    """Planeja com uma placa."""
    x0, y0, x1, y1 = box
    return plan_job(
        cuts,
        JobSettings(
            move_to_origin=False,
            block_x=x0,
            block_y=y0,
            block_width=x1 - x0,
            block_height=y1 - y0,
        ),
    )


def assert_only_cuts_touch_sheet(result):
    """O fio só entra na placa durante um corte, e cada corte é feito uma vez."""
    router, here = Router([Contour(SHEET, True)], 1), (0.0, 0.0)
    for move in result.moves:
        there = (move.x, move.y)
        if move.kind == "travel":
            assert router.is_clear(here, there), (here, there)
        here = there
    assert here == (0.0, 0.0)


def test_parallel_cuts_return_around_the_sheet():
    result = plan([line((x, 100), (x, 350)) for x in (200, 300, 400, 500)])
    assert_only_cuts_touch_sheet(result)
    cuts = [m for m in result.moves if m.kind == "cut"]
    assert len(cuts) == 4 and not result.warnings
    assert result.stats["min_x"] >= 0 and result.stats["min_y"] >= 0
    # Alterna o sentido: sobe num corte e desce no seguinte.
    assert [m.y for m in cuts] == [350, 100, 350, 100]


def test_crossing_curved_and_overshooting_cuts():
    cuts = [
        line((300, 90), (300, 360)),
        line((150, 200), (600, 200)),
        line((450, 100), (470, 180), (430, 260), (450, 350)),
    ]
    result = plan(cuts)
    assert_only_cuts_touch_sheet(result)
    assert any("cruzam em 2 ponto" in w for w in result.warnings)


def test_bad_cuts_are_refused():
    with pytest.raises(BadCut, match="meio da placa") as error:
        plan([line((300, 100), (300, 250)), line((400, 100), (400, 350))])
    assert len(error.value.parts) == 1
    with pytest.raises(BadCut, match="quase no mesmo lugar"):
        plan([line((300, 100), (300, 350)), line((300.1, 100), (300.1, 350))])
    with pytest.raises(BadCut, match="dois programas"):
        plan([line((300, 100), (300, 350)), Contour(SHEET, True)])
    with pytest.raises(HomeBlocked):
        plan([line((30, 0), (30, 50))], (0, 0, 100, 50))


def test_across_extends_to_edges():
    assert across(BOX, (300, 200), (300, 220)).points == [(300, 100), (300, 350)]
    diagonal = across(BOX, (200, 150), (210, 160)).points
    assert diagonal == [pytest.approx((150, 100)), pytest.approx((400, 350))]
    assert across(BOX, (0, 0), (10, 0)) is None
    assert across(BOX, (300, 200), (300, 200)) is None


def test_rectangle_with_lines_is_recognized_as_sheet():
    sheet = Contour(SHEET, True)
    assert find_block([sheet, line((300, 95), (300, 355))]) == 0
    assert find_block([sheet, line((700, 95), (700, 355))]) is None


def test_tool_turns_drawn_rectangle_into_sheet_and_divides_it(app):
    app.contours.append(Contour([(p[0], p[1]) for p in SHEET], True))
    app._invalidate()
    app.editor.choose_tool("sheetcut")
    click(app, (300, 150))
    click(app, (302, 300))
    assert app.viewer.block == BOX and len(app.contours) == 1
    (x0, y0), (x1, y1) = app.contours[0].points
    assert x0 == x1 and {y0, y1} == {100, 350}
    for text in ("300", "h50"):
        app.point_entry.insert(0, text)
        app.editor.typed_point()
    assert app.contours[1].points == [(450, 100), (450, 350)]
    assert app.contours[2].points == [(150, 150), (600, 150)]
    app.point_entry.insert(0, "900")
    app.editor.typed_point()
    assert len(app.contours) == 3 and "entre 0 e 450" in app.status.get()
    assert app.generate()
    assert_only_cuts_touch_sheet(app.plan)


def test_tool_without_sheet_explains(app):
    app.editor.choose_tool("sheetcut")
    click(app, (300, 150))
    assert not app.contours and "Placa de isopor" in app.status.get()


def test_sheet_on_home_is_moved_together(app, monkeypatch):
    app.set_block((0, 0, 200, 100))
    app.contours.append(line((50, 0), (50, 100)))
    app._invalidate()
    assert app.generate()
    assert app.viewer.block == (10, 10, 210, 110)
    assert app.contours[0].points == [(60, 10), (60, 110)]
