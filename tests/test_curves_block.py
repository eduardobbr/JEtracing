"""Testes da placa de isopor, da curva livre e de curvar um lado."""

import math

import pytest

from jetracing.core.block import find_block, outside, rectangle_box
from jetracing.core.curves import bend, bulge_of, side_at, smooth_curve
from jetracing.core.geometry import Contour, distance, signed_area

from .desktop_helpers import app, click, drag  # noqa: F401

BOX = [(10, 10), (110, 10), (110, 60), (10, 60)]


def rect(x0, y0, x1, y1):
    """Retângulo fechado."""
    return Contour([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True)


def test_smooth_curve_passes_through_points_without_corners():
    points = [(0, 0), (50, 40), (100, 0), (60, -50)]
    for closed in (True, False):
        curve = smooth_curve(points, closed)
        assert curve.closed is closed
        for p in points:
            assert min(distance(p, q) for q in curve.points) < 1e-6
    ring = smooth_curve(points + points[:1], True).points
    for a, b, c in zip(ring, ring[1:], ring[2:]):
        turn = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(
            b[1] - a[1], b[0] - a[0]
        )
        assert abs((turn + math.pi) % (2 * math.pi) - math.pi) < math.radians(20)
    assert smooth_curve([(0, 0)], False) is None
    assert len(smooth_curve([(0, 0), (0, 0), (9, 0)], False).points) == 2


@pytest.mark.parametrize("points", [BOX, BOX[::-1]])
def test_bend_grows_outwards_and_can_be_redone(points):
    part = Contour(points, True)
    side = side_at(part, (60, 61))
    assert bulge_of(part, side, (60, 80)) == pytest.approx(20)
    bent, side = bend(part, side, 20)
    assert max(y for _, y in bent.points) == pytest.approx(80, abs=0.05)
    assert abs(signed_area(bent.points)) > 5000
    assert side_at(bent, (60, 80)) == side  # O arco inteiro conta como um lado.
    inward, side = bend(bent, side, -10)
    assert abs(signed_area(inward.points)) < 5000
    flat, _ = bend(inward, side, 0)
    assert sorted(flat.points) == sorted(BOX)


def test_bend_open_line_and_shape_without_sides():
    line = Contour([(0, 0), (50, 0), (50, 50)], False)
    bent, _ = bend(line, side_at(line, (25, 1)), 10)
    assert (bent.points[0], bent.points[-1]) == ((0, 0), (50, 50)) and not bent.closed
    ring = smooth_curve([(0, 0), (50, 40), (100, 0), (60, -50)], True)
    assert side_at(ring, (0, 0)) is None


def test_block_is_recognized():
    sheet, part = rect(0, 0, 500, 300), rect(20, 20, 60, 60)
    assert find_block([part, sheet]) == 1
    assert find_block([part]) is None
    assert find_block([sheet, rect(600, 0, 700, 50)]) is None
    assert rectangle_box(Contour([(0, 0), (9, 5), (4, 14), (-5, 9)], True)) is None
    assert outside([part, rect(490, 20, 510, 60)], (0, 0, 500, 300)) == 1


def test_drawn_sheet_becomes_block_and_parts_are_cut(app, monkeypatch):
    app.contours += [rect(20, 20, 520, 320), rect(60, 60, 160, 160)]
    asked = []
    monkeypatch.setattr(
        "jetracing.ui.block.messagebox.askyesno",
        lambda title, *a, **k: asked.append(title) or True,
    )
    assert app.generate() and asked
    assert app.viewer.block == (20, 20, 520, 320) and len(app.contours) == 1
    assert app.plan.stats["width"] == pytest.approx(100)
    app.editor.undo()
    assert len(app.contours) == 2


def test_answering_no_keeps_rectangle_and_does_not_ask_again(app, monkeypatch):
    app.contours += [rect(20, 20, 520, 320), rect(60, 60, 160, 160)]
    asked = []
    monkeypatch.setattr(
        "jetracing.ui.block.messagebox.askyesno", lambda *a, **k: asked.append(a)
    )
    assert app.generate() and app.generate()
    assert len(asked) == 1 and app.viewer.block is None and len(app.contours) == 2


def test_block_dialog_validates_and_warns(app, monkeypatch):
    answer = {"w": "400", "h": "200", "x": "20", "y": "30,5"}
    monkeypatch.setattr("jetracing.ui.block.ask_form", lambda *a: dict(answer))
    app.block_dialog()
    assert app.viewer.block == (20, 30.5, 420, 230.5)
    answer["w"] = "0"
    app.block_dialog()
    assert app.shown[-1][0] == "showerror" and app.viewer.block[2] == 420
    app.contours.append(rect(400, 50, 450, 100))
    assert app.generate() and "passam da placa" in app._notice_text.cget("text")
    app.set_block(None)
    assert app.viewer.block is None


def test_draw_curve_and_bend_with_mouse(app):
    app.editor.choose_tool("rect")
    click(app, (100, 100))
    click(app, (400, 300))
    app.editor.choose_tool("bend")
    drag(app, (250, 300), (250, 400))
    top = max(y for _, y in app.contours[0].points)
    assert top == pytest.approx(400, abs=6)
    app.point_entry.insert(0, "50")
    app.editor.typed_point()
    assert max(y for _, y in app.contours[0].points) == pytest.approx(350, abs=0.1)
    app.editor.choose_tool("curve")
    for p in ((500, 500), (700, 600), (800, 450), (600, 420), (500, 500)):
        click(app, p)
    assert len(app.contours) == 2 and app.contours[1].closed
    assert app.generate()


def test_sheet_does_not_come_back(app):
    """A placa some no desenho novo e ao abrir o programa de novo."""
    from jetracing.core.settings import load_settings
    from jetracing.ui.app import App

    app.set_block((300, 420, 1205, 1200))
    assert load_settings(app._settings_path).block_width == 905
    window = type(app.root)()
    try:
        assert App(window).viewer.block is None
    finally:
        window.destroy()
    app.new_drawing()
    assert app.viewer.block is None
    assert load_settings(app._settings_path).block_width == 0
