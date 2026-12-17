"""Testes do que ajuda a peça a soltar: avanço, saída e micro-pontes."""

import math

import pytest

from jetracing.core.finish import durations, speed_of
from jetracing.core.geometry import Contour, distance, point_in_polygon
from jetracing.core.planner import violations
from jetracing.core.postprocessor import generate_gcode
from jetracing.core.settings import JobSettings
from jetracing.core.toolpath import plan_job

from .desktop_helpers import app  # noqa: F401


def rect(x, y, w, h):
    """Retângulo."""
    return Contour([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)


def raw(**kw):
    """Configuração sem reposicionar o desenho."""
    return JobSettings(move_to_origin=False, **kw)


def steps(plan):
    """Movimentos com o ponto de partida."""
    last = (0.0, 0.0)
    for move in plan.moves:
        yield last, move
        last = (move.x, move.y)


def test_end_goes_past_waits_and_leaves_fast():
    """No fim: 1,5 mm em frente, pausa, e saída a 1,4 vez a velocidade."""
    settings = raw()
    plan = plan_job([rect(50, 50, 80, 40)], settings)
    last = max(i for i, m in enumerate(plan.moves) if m.kind == "cut")
    end, tip, leave = plan.moves[last : last + 3]
    assert distance((end.x, end.y), (tip.x, tip.y)) == pytest.approx(1.5)
    assert tip.pause == 0.3 and leave.out and leave.kind == "lead"
    code = generate_gcode(plan, settings).splitlines()
    at = max(i for i, line in enumerate(code) if line == "G4 P0.3")
    assert "F420.000" in code[at + 1]
    ms = generate_gcode(plan, raw(dwell_in_ms=True))
    assert "G4 P300\n" in ms and "S" not in ms.split("M3")[1].split("\n")[0]
    assert violations(plan.moves, 0.3) == 0


@pytest.mark.parametrize("gap", [1.5, 3.0])
def test_entry_and_exit_are_apart(gap):
    """As linhas de entrada e de saída ficam afastadas."""
    plan = plan_job([rect(50, 50, 80, 40)], raw(lead_gap=gap))
    enter = plan.moves[0]
    leave = [m for m in plan.moves if m.kind == "lead" and m.out][-1]
    first = next(m for m in plan.moves[1:] if m.kind == "travel")
    assert (
        distance((first.x, first.y), (leave.x, leave.y)) >= gap * 0.99
        or distance((enter.x, enter.y), (leave.x, leave.y)) >= gap
    )


def test_tabs_jump_into_the_waste():
    """Cada micro-ponte pula 3 mm do contorno, 2 mm para fora da peça."""
    part = rect(50, 50, 80, 40)
    settings = raw(tab_count=4)
    plan = plan_job([part], settings)
    tabs = [(a, m) for a, m in steps(plan) if m.kind == "tab"]
    assert len(tabs) == 12
    for _, m in tabs:
        assert not point_in_polygon((m.x, m.y), [(50.01, 50.01), (129.99, 50.01),
                                                 (129.99, 89.99), (50.01, 89.99)])  # fmt: skip
        assert speed_of(m, settings) == 600
    sizes = sorted(round(distance(a, (m.x, m.y)), 3) for a, m in tabs)
    assert sizes == [2.0] * 8 + [3.0] * 4
    cut = sum(distance(a, (m.x, m.y)) for a, m in steps(plan) if m.kind == "cut")
    assert cut == pytest.approx(240 - 4 * 3)
    assert violations(plan.moves, 0.3) == 0


def test_tabs_do_not_fit():
    """Lado curto ou vizinha perto: fica sem micro-ponte, mas corta."""
    plan = plan_job([rect(50, 50, 7, 7)], raw(tab_count=2))
    assert not any(m.kind == "tab" for m in plan.moves)
    parts = [rect(50, 50, 60, 60), rect(111.5, 50, 60, 60)]
    plan = plan_job(parts, raw(tab_count=4))
    assert not any(51 < m.x < 109 and 51 < m.y < 109 for m in plan.moves)
    assert violations(plan.moves, 0.3) == 0


def test_round_part_pauses_outside():
    """Num círculo, seguir reto rasparia a peça; a espera é na saída."""
    ring = [(100 + 30 * math.cos(k / 20 * math.pi), 100 + 30 * math.sin(k / 20 * math.pi))
            for k in range(40)]  # fmt: skip
    plan = plan_job([Contour(ring, True)], raw())
    waits = [m for m in plan.moves if m.pause]
    assert waits and all(not point_in_polygon((m.x, m.y), ring) for m in waits)


@pytest.mark.parametrize(
    "bad", [{"overcut_pause": 300}, {"exit_speed": 0}, {"tab_count": 1.5}]
)
def test_bad_values_are_refused(bad):
    """300 digitado como pausa pararia o fio por 5 minutos."""
    with pytest.raises(ValueError):
        raw(**bad).validate()


def test_time_includes_pauses_and_speeds():
    """O tempo estimado é a soma dos movimentos e das pausas."""
    settings = raw(warmup_seconds=0)
    plan = plan_job([rect(50, 50, 80, 40)], settings)
    assert sum(durations(plan.moves, settings)) == pytest.approx(plan.stats["seconds"])
    still = raw(warmup_seconds=0, overcut_pause=0)
    other = plan_job([rect(50, 50, 80, 40)], still).stats["seconds"]
    assert plan.stats["seconds"] - other == pytest.approx(4 * 0.3)


def test_simulator_waits_at_the_pause(app):  # noqa: F811
    """Durante a pausa o fio fica parado e a tela avisa."""
    app.editor.add([rect(50, 50, 80, 40)])
    assert app.generate()
    view = app.viewer
    i = next(i for i, m in enumerate(view.moves) if m.pause)
    end = view._times[i + 1]
    view.set_progress((end - 0.15) / view._times[-1])
    texts = [view.itemcget(k, "text") for k in view.find_withtag("moves")
             if view.type(k) == "text"]  # fmt: skip
    assert "pausa de 0,3 s" in texts[0]
    view.set_progress((end - 1) / view._times[-1])
    texts = [view.itemcget(k, "text") for k in view.find_withtag("moves")
             if view.type(k) == "text"]  # fmt: skip
    assert "mm/min" in texts[0]


def test_loose_lines_inside_do_not_turn_it_off():
    """Uma linha solta dentro da peça, que não é cortada, não atrapalha."""
    line = Contour([(60.0, 60.0), (90.0, 80.0)], False)
    plan = plan_job([rect(50, 50, 80, 40), line], raw(tab_count=2))
    assert sum(m.pause > 0 for m in plan.moves) == 4
    assert sum(m.kind == "tab" for m in plan.moves) == 6
