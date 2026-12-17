"""Testes do preenchimento da placa."""

import pytest

from jetracing.core.clearspace import crowded_pairs
from jetracing.core.cove import cove_profile
from jetracing.core.edit import circle, rotated, translated
from jetracing.core.fill import fill_sheet, shape_key
from jetracing.core.geometry import Contour, bounds
from jetracing.core.settings import JobSettings
from jetracing.core.toolpath import plan_job
from jetracing.ui.fill import ask_and_fill, read_form, split_drawing

from .desktop_helpers import app  # noqa: F401


def rect(x, y, w, h):
    """Retângulo."""
    return Contour([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)


def outers(result):
    """Contornos de fora."""
    return [piece[0] for piece in result.pieces]


def check(result, area, spacing):
    """Confere espaço e limites."""
    parts = outers(result)
    box = bounds(parts)
    assert box[0] >= area[0] - 0.01 and box[1] >= area[1] - 0.01
    assert box[2] <= area[2] + 0.01 and box[3] <= area[3] + 0.01
    assert not crowded_pairs(parts, spacing * 0.98)


@pytest.mark.parametrize(
    "shape, turn, count",
    [
        (rect(0, 0, 100, 100), True, 48),  # 8 x 6, o máximo possível.
        (rect(0, 0, 200, 60), False, 40),  # 4 x 10.
        (circle((0, 0), 40), True, 90),  # 9 fileiras alternadas de 10.
    ],
)
def test_known_best_is_found(shape, turn, count):
    """Onde dá para saber o máximo, ele é alcançado."""
    area = (20, 20, 920, 720)
    result = fill_sheet([[shape]], area, 5, turn=turn)
    assert len(result.pieces) == count
    check(result, area, 5)


def test_exact_fit():
    """Uma peça do tamanho da área cabe, sem sobra."""
    assert len(fill_sheet([[rect(5, 5, 80, 40)]], (0, 0, 80, 40), 5).pieces) == 1
    assert len(fill_sheet([[rect(0, 0, 80, 40)]], (0, 0, 79, 39), 5).pieces) == 0


def test_turning_fits_more_and_the_wire_can_cut():
    """Sancas giradas se encaixam, e o corte da placa cheia é possível."""
    shape, area = cove_profile("led", 100, 80, 20), (20, 20, 520, 420)
    fixed = fill_sheet([[shape]], area, 5, turn=False)
    free = fill_sheet([[shape]], area, 5)
    check(free, area, 5)
    assert len(free.pieces) > 20 and len(free.pieces) >= len(fixed.pieces)
    plan = plan_job(outers(free), JobSettings(move_to_origin=False))
    assert plan.stats["cut_length"] > 0 and not plan.warnings


def test_obstacle_hole_limit_and_mix():
    """O que já está na placa fica; furos acompanham; peças se alternam."""
    area, wall = (0, 0, 300, 200), rect(100, 50, 100, 100)
    result = fill_sheet([[rect(0, 0, 40, 40)]], area, 5, [wall])
    assert not crowded_pairs(outers(result) + [wall], 4.9)
    assert len(result.pieces) > 12
    holed = fill_sheet([[rect(0, 0, 60, 60), rect(20, 20, 10, 10)]], area, 5)
    for outer, hole in holed.pieces:
        a, b = bounds([outer]), bounds([hole])
        assert a[0] < b[0] and a[1] < b[1] and b[2] < a[2] and b[3] < a[3]
    assert len(fill_sheet([[rect(0, 0, 40, 40)]], area, 5, limit=3).pieces) == 3
    mixed = fill_sheet([[rect(0, 0, 90, 60)], [circle((0, 0), 20)]], area, 5)
    sizes = [len(p[0].points) for p in mixed.pieces]
    assert min(sizes.count(4), len(sizes) - sizes.count(4)) >= 4
    check(mixed, area, 5)


def test_same_shape_is_recognized():
    """Cópias giradas contam como a mesma peça; linhas soltas são unidas."""
    shape = cove_profile("cove", 90, 60, 10)
    turned = translated(rotated(shape, 90, (0, 0)), 300, 10)
    assert shape_key([shape]) == shape_key([turned])
    items, still = split_drawing([shape, turned, rect(500, 0, 20, 20)], [0])
    assert len(items) == 1 and len(still) == 1
    lines = [Contour([(0.0, 0.0), (50.0, 0.0), (50.0, 30.0)], False),
             Contour([(50.0, 30.0), (0.0, 30.0), (0.0, 0.0)], False)]  # fmt: skip
    items, still = split_drawing(lines, [])
    assert len(items) == 1 and items[0][0].closed and not still


def test_form_refuses_what_the_wire_cannot_do():
    """Espaço menor que a passagem do fio não é aceito."""
    good = {"space": "6", "edge": "0", "count": "", "turn": "Não"}
    assert read_form(good, 1.5) == (6, 0, 300, False)
    for bad in ({"space": "0,5"}, {"edge": "-1"}, {"count": "2,5"}):
        with pytest.raises(ValueError):
            read_form({**good, **bad}, 1.5)


def test_button_fills_again_and_undo(app, monkeypatch):  # noqa: F811
    """Preencher de novo refaz as cópias; desfazer volta ao desenho."""
    answers = {"space": "6", "edge": "5", "count": "", "turn": "Sim"}
    monkeypatch.setattr("jetracing.ui.fill.ask_form", lambda *a: dict(answers))
    app.set_block((20, 20, 420, 320))
    app.editor.add([rect(500, 500, 60, 40)])
    first = len(ask_and_fill(app).pieces)
    assert len(app.contours) == first > 20
    answers["space"] = "15"
    app.editor.select(())
    second = len(ask_and_fill(app).pieces)
    assert len(app.contours) == second < first
    assert app.generate()
    app.editor.undo()
    app.editor.undo()
    assert len(app.contours) == 1


def test_button_needs_a_closed_part(app):  # noqa: F811
    """Sem peça fechada, explica o que falta."""
    app.set_block((20, 20, 420, 320))
    assert ask_and_fill(app) is None
    assert app.shown[-1][0] == "showerror" and len(app.contours) == 0
