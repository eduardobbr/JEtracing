"""Testes do caminho econômico: passagens, quinas e velocidades."""

import pytest

from jetracing.core.bridges import find_bridges
from jetracing.core.geometry import Contour, distance, point_in_polygon
from jetracing.core.planner import violations
from jetracing.core.postprocessor import generate_gcode
from jetracing.core.settings import JobSettings
from jetracing.core.toolpath import plan_job


def rect(x, y, w, h, **kw):
    """Retângulo."""
    return Contour([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True, **kw)


def raw(**kw):
    """Configuração sem reposicionar o desenho."""
    return JobSettings(move_to_origin=False, **kw)


def length(plan, kinds):
    """Comprimento dos movimentos de alguns tipos."""
    pos, total = (0.0, 0.0), 0.0
    for m in plan.moves:
        total += distance(pos, (m.x, m.y)) if m.kind in kinds else 0.0
        pos = (m.x, m.y)
    return total


def test_stacked_parts_are_cut_in_one_climb():
    """A lateral das duas peças sai numa subida só."""
    low, high = rect(50, 50, 200, 60), rect(50, 116, 200, 60)
    plan = plan_job([low, high], raw(overcut=0))
    spots = [(round(m.x, 3), round(m.y, 3)) for m in plan.moves]
    assert spots.index((50, 110)) < spots.index((50, 116)) < spots.index((50, 176))
    between = spots[spots.index((50, 110)) : spots.index((50, 176))]
    assert all(x == 50 for x, _ in between)
    assert length(plan, ("cut",)) == pytest.approx(2 * 520)
    # Ida e volta ao X0 Y0 (2 x 71 mm) mais o vão de 6 mm, duas vezes.
    assert length(plan, ("lead", "travel")) < 160
    assert violations(plan.moves, 0.3) == 0


def test_grid_travel_is_almost_only_the_gaps():
    """Em 12 peças, o deslocamento fica perto de 11 vãos mais a chegada."""
    parts = [rect(50 + 46 * i, 50 + 46 * j, 40, 40) for i in range(4) for j in range(3)]
    plan = plan_job(parts, raw(overcut=0))
    assert length(plan, ("cut",)) == pytest.approx(12 * 160)
    assert length(plan, ("lead", "travel")) < 330
    assert violations(plan.moves, 0.3) == 0


def test_no_bridge_through_another_part_or_tight_gap():
    """Sem espaço para ida e volta, não há passagem."""
    assert find_bridges([rect(0, 0, 50, 50)], 0.3) == []
    parts = [rect(0, 0, 50, 50), rect(0, 50.4, 50, 50)]
    assert find_bridges(parts, 0.3) == []
    row = [rect(0, 0, 20, 20), rect(26, -40, 10, 100), rect(42, 0, 20, 20)]
    assert {b.parts for b in find_bridges(row, 0.3)} == {(0, 1), (1, 2)}


def test_chosen_entry_is_kept():
    """A peça com entrada escolhida não é ligada por outro ponto."""
    parts = [rect(50, 50, 80, 40), rect(50, 96, 80, 40, start_index=2)]
    plan = plan_job(parts, raw(overcut=0))
    assert not plan.warnings
    enters = [b for a, b in zip(plan.moves, plan.moves[1:])
              if a.kind == "lead" and b.kind == "cut"]  # fmt: skip
    assert len(enters) == 2


def test_wire_goes_past_outer_corners_only():
    """A alça fica na sobra; a quina de dentro recebe só a pausa."""
    points = [(50, 50), (110, 50), (110, 80), (80, 80), (80, 110), (50, 110)]
    part = Contour([(float(x), float(y)) for x, y in points], True)
    plan = plan_job([part], raw(corner_pause=0.5, overcut_pause=0))
    assert not any(point_in_polygon((m.x, m.y), part.points)
                   for m in plan.moves if m.kind == "lead" and (m.x, m.y) not in points)  # fmt: skip
    corner = [i for i, m in enumerate(plan.moves) if (m.x, m.y) == (110, 80)]
    assert len(corner) == 2 and plan.moves[corner[1]].kind == "lead"
    assert [(m.x, m.y) for m in plan.moves if m.pause] == [(80, 80)]
    assert generate_gcode(plan, raw()).count("G4 P0.5") == 1
    assert violations(plan.moves, 0.3) == 0


def test_loop_does_not_reach_the_neighbor():
    """Com a peça vizinha perto, a alça diminui ou some."""
    parts = [rect(50, 50, 40, 40), rect(91, 50, 40, 40)]
    plan = plan_job(parts, raw(overcut=5))
    assert violations(plan.moves, 0.3) == 0
    assert not any(point_in_polygon((m.x, m.y), c.points)
                   for m in plan.moves if m.kind == "lead" for c in parts
                   if (m.x, m.y) not in c.points)  # fmt: skip


def test_fast_only_outside_the_sheet():
    """O deslocamento só acelera fora da placa."""
    fast = raw(travel_feed=1500, block_x=100, block_y=100, block_width=300,
               block_height=200)  # fmt: skip
    part = rect(150, 150, 60, 40)
    plan = plan_job([part], fast)
    pos, seen = (0.0, 0.0), set()
    for m in plan.moves:
        middle = ((pos[0] + m.x) / 2, (pos[1] + m.y) / 2)
        if m.kind == "travel":
            inside = 100 < middle[0] < 400 and 100 < middle[1] < 300
            assert not (inside and m.fast)
            seen.add(m.fast)
        pos = (m.x, m.y)
    assert seen == {True, False}
    assert "F1500" in generate_gcode(plan, fast)
    blind = raw(travel_feed=1500)
    plan = plan_job([part], blind)
    assert "F1500" not in generate_gcode(plan, blind)
    assert any("placa" in text for text in plan.warnings)


def test_negative_corner_is_refused():
    """Valores negativos não geram trajeto."""
    with pytest.raises(ValueError, match="quinas"):
        plan_job([rect(50, 50, 40, 40)], raw(overcut=-1))
