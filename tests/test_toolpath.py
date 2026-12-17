"""Testes do planejamento e do G-code para Mach3."""

import glob
import os

import numpy as np
import pytest

from jetracing.core.geometry import Contour, arc_points, distance, make_contour
from jetracing.core.postprocessor import generate_gcode, save_gcode
from jetracing.core.clearspace import segment_gaps
from jetracing.core.planner import Move, violations
from jetracing.core.router import Router, segments_of
from jetracing.core.settings import JobSettings, load_settings, save_settings
from jetracing.core.toolpath import plan_job
from jetracing.importers import load_drawing
from jetracing.importers.gcode import parse_gcode

from .conftest import EXAMPLES, ROOT

# Exemplos com linhas que se cruzam: sempre (True) ou só entre os furos (False).
CROSSED = {
    "sample_wing_template.json": True,
    "sample_foam_fuselage.json": False,
    "sample_foam_wing.json": False,
    "sample_sign.dxf": False,
    "sample_sign_outline.dxf": False,
    "sample_simple.svg": False,
    "sample_simple_shape.json": False,
}


def square(x, y, side, **kw):
    """Quadrado anti-horário."""
    pts = [(x, y), (x + side, y), (x + side, y + side), (x, y + side)]
    return Contour(pts, True, **kw)


def circle(x, y, r):
    """Círculo aproximado."""
    return make_contour(arc_points(x, y, r, 0, 360), True)


def raw(**kw):
    """Configuração sem reposicionar o desenho."""
    return JobSettings(move_to_origin=False, **kw)


def edges(plan, kinds):
    """Segmentos do plano filtrados por tipo."""
    pos, result = (0.0, 0.0), []
    for m in plan.moves:
        if m.kind in kinds:
            result.append((pos, (m.x, m.y)))
        pos = (m.x, m.y)
    return result


def covered(plan):
    """Pares de pontos cortados, sem considerar o sentido."""
    segs = edges(plan, ("cut",))
    return {
        frozenset(((round(a[0], 4), round(a[1], 4)), (round(b[0], 4), round(b[1], 4))))
        for a, b in segs
    }


def test_every_edge_is_cut_without_rapids():
    parts = [square(10, 10, 20), square(50, 10, 20), circle(80, 80, 10)]
    plan = plan_job(parts, raw())
    done = covered(plan)
    for part in parts:
        pts = [(round(x, 4), round(y, 4)) for x, y in part.points]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            assert frozenset((a, b)) in done
    assert not edges(plan, ("rapid",))
    assert (plan.moves[-1].x, plan.moves[-1].y) == (0, 0)


def test_travel_goes_around_parts():
    far = [square(200, 10, 20), square(100, 5, 40), square(10, 10, 20)]
    for parts in (far, load_drawing(os.path.join(ROOT, "jetracing_sign.dxf")).contours):
        plan = plan_job(parts, JobSettings())
        router = Router([c for c in plan.contours if c.closed], 1)
        assert not any("atravessam" in w for w in plan.warnings)
        for a, b in edges(plan, ("travel",)):
            assert router.is_clear(a, b)


def test_holes_are_never_reached_through_the_part():
    part, hole = square(10, 10, 100), circle(60, 60, 10)
    plan = plan_job([part, hole], raw())
    assert any("NÃO serão cortados" in w for w in plan.warnings)
    router = Router([part], 1)
    for a, b in edges(plan, ("travel", "lead")):
        assert router.is_clear(a, b)
    assert not any(40 < m.x < 80 and 40 < m.y < 80 for m in plan.moves)
    lifted = plan_job([part, hole], raw(has_z=True))
    assert not lifted.warnings and any(50 < m.x < 70 for m in lifted.moves)


def test_kerf_grows_part_and_shrinks_hole():
    plan = plan_job([square(20, 20, 100), square(60, 60, 20)], raw(kerf=2))
    sizes = sorted(
        max(p[0] for p in c.points) - min(p[0] for p in c.points) for c in plan.contours
    )
    assert sizes == pytest.approx([18, 102], abs=1e-3)
    lost = plan_job([square(20, 20, 100), square(60, 60, 1)], raw(kerf=2))
    assert any("menores" in w for w in lost.warnings)


def test_entry_and_direction_are_respected_without_recutting():
    part = square(10, 10, 20, start_index=2, exit_index=3, clockwise=True)
    plan = plan_job([part], raw())
    cuts = [(m.x, m.y) for m in plan.moves if m.kind == "cut"]
    assert cuts == [(30, 10), (10, 10), (10, 30), (30, 30)]
    assert any("saída escolhida foi ignorada" in w for w in plan.warnings)


def test_open_lines_are_cut_once_from_end_to_end():
    parts = [Contour([(20, 50), (120, 60)]), square(150, 20, 40)]
    plan = plan_job(parts, raw())
    assert (
        len([s for s in edges(plan, ("cut",)) if set(s) == {(20, 50), (120, 60)}]) == 1
    )
    assert violations(plan.moves, 0.3) == 0


def leads(plan):
    """Entradas e saídas."""
    return edges(plan, ("lead",))


@pytest.mark.parametrize("has_z", [False, True])
def test_entry_and_exit_use_different_lines(has_z):
    plan = plan_job([square(20, 20, 50)], raw(has_z=has_z, overcut=0))
    (a, start), (end, b) = leads(plan)
    assert start == end and distance(a, b) > 0.6


@pytest.mark.parametrize("gap", [0.3, 1.0, 2.5])
def test_wire_never_gets_close_to_its_own_path(gap):
    parts = [circle(30 + 35 * i, 30 + 35 * j, 10) for i in range(4) for j in range(4)]
    plan = plan_job(parts, raw(min_gap=gap))
    assert violations(plan.moves, gap) == 0
    outside = [s for s in edges(plan, ("travel",))]
    for part in parts:
        ring = segments_of(part.points, True)
        assert segment_gaps(np.asarray([a + b for a, b in outside]), ring).min() >= gap


def test_violations_detects_bad_paths():
    def path(*points):
        return [Move("travel", x, y) for x, y in points]

    assert violations(path((50, 0), (50, 20), (0, 20)), 0.3) == 0
    assert violations(path((50, 0), (50, 0.2), (10, 0.2), (10, 30)), 0.3)  # Paralela.
    assert violations(path((50, 0), (20, 0), (20, 30)), 0.3)  # Volta sobre a linha.
    assert violations(path((50, 50), (50, 0), (0, 40)), 0.3)  # Cruza.


def test_touching_parts_and_blocked_home_are_refused():
    with pytest.raises(ValueError, match="0,3 mm"):
        plan_job([square(10, 10, 20), square(30.1, 10, 20)], raw())
    with pytest.raises(ValueError, match="X0 Y0"):
        plan_job([square(0, 0, 20)], raw())
    assert plan_job([square(10, 10, 20), square(32, 10, 20)], raw()).moves
    with pytest.raises(ValueError, match="distância mínima"):
        plan_job([square(10, 10, 20)], raw(min_gap=0))


def test_loose_lines_that_touch_are_joined():
    pts = [(10, 10), (60, 10), (60, 60), (10, 60), (10, 10)]
    plan = plan_job([Contour([a, b]) for a, b in zip(pts, pts[1:])], raw())
    assert len(plan.contours) == 1 and plan.contours[0].closed


def test_z_machine_lifts_between_contours():
    settings = raw(has_z=True, safe_z=15)
    code = generate_gcode(
        plan_job([square(0, 0, 50), circle(25, 25, 5)], settings), settings
    )
    z = 0.0
    for line in code.splitlines():
        if line.startswith("G0 X"):
            assert z == 15
        if " Z" in line:
            z = float(line.split("Z")[1].split()[0])
    assert z == 15


@pytest.mark.parametrize("has_z", [False, True])
@pytest.mark.parametrize("path", sorted(glob.glob(EXAMPLES + "/*")))
def test_gcode_is_mach3_safe_and_round_trips(path, has_z):
    settings = JobSettings(has_z=has_z)
    contours = load_drawing(path).contours
    if os.path.basename(path) in CROSSED and (has_z or CROSSED[os.path.basename(path)]):
        with pytest.raises(ValueError, match="se tocam"):
            plan_job(contours, settings)
        return
    plan = plan_job(contours, settings)
    code = generate_gcode(plan, settings, "peça (ação).dxf")
    code.encode("ascii")
    lines = code.splitlines()
    assert ";" not in code and "nan" not in code
    assert all(l.count("(") <= 1 for l in lines)
    assert lines.index("M3") < next(
        i for i, l in enumerate(lines) if l.startswith(("G0 X", "G1 X"))
    )
    assert lines[-2:] == ["M5", "M30"]
    assert has_z or not any("Z" in l for l in lines if not l.startswith("("))
    back = parse_gcode(code)
    xs = [p[0] for c in back.contours for p in c.points]
    assert max(xs) == pytest.approx(
        max([m.x for m in plan.moves if m.kind != "rapid"]), abs=0.001
    )


def test_inches_convert_coordinates_and_feed():
    settings = raw(units="inches", feed_rate=254, travel_feed=254, lead_length=0)
    code = generate_gcode(plan_job([square(25.4, 25.4, 25.4)], settings), settings)
    assert "G20" in code and "X2.0000 Y1.0000" in code and "F10.0000" in code


def test_warmup_power_and_dwell_unit():
    settings = raw(wire_power=40, warmup_seconds=5, dwell_in_ms=True)
    code = generate_gcode(plan_job([square(5, 5, 5)], settings), settings)
    assert "M3 S40\nG4 P5000\n" in code


def test_table_limit_warns():
    plan = plan_job([square(0, 0, 500)], JobSettings(table_width=400))
    assert any("mesa" in w for w in plan.warnings)


def test_invalid_jobs():
    with pytest.raises(ValueError, match="nenhum"):
        plan_job([], JobSettings())
    with pytest.raises(ValueError, match="velocidade"):
        plan_job([square(0, 0, 5)], JobSettings(feed_rate=0))
    with pytest.raises(ValueError):
        JobSettings.from_dict({"feed_rate": "abc"})
    with pytest.raises(ValueError):
        JobSettings(kerf=float("nan")).validate()


def test_settings_file(tmp_path):
    path = str(tmp_path / "s.json")
    assert load_settings(path) == JobSettings()
    save_settings(JobSettings.from_dict({"kerf": "1,5", "outra": 1}), path)
    assert load_settings(path).kerf == 1.5
    with open(path, "w") as handle:
        handle.write("[quebrado")
    assert load_settings(path) == JobSettings()


def test_saved_file_uses_windows_line_endings(tmp_path):
    path = str(tmp_path / "a.tap")
    save_gcode("G21\nM30\n", path)
    with open(path, "rb") as handle:
        assert handle.read() == b"G21\r\nM30\r\n"


@pytest.mark.parametrize("corner", [10, 100])
def test_wire_stays_on_the_positive_side_of_the_table(corner):
    parts = [square(corner + 40 * i, corner, 30) for i in range(3)]
    plan = plan_job(parts, raw())
    assert plan.stats["min_x"] >= 0 and plan.stats["min_y"] >= 0
    assert not any("negativas" in w for w in plan.warnings)


@pytest.mark.parametrize("home", [(10, 10), (900, 700)])
def test_tightly_nested_parts_are_cut(home):
    """Pares de trapézios encaixados com cerca de 1 mm de vão."""
    left = [(0, 0), (78, 0), (78, 5), (28.5, 28), (0, 28)]
    right = [(119 - x, 28.4 - y) for x, y in left]
    parts = [
        Contour([(x + home[0], y + home[1] + 29.5 * row) for x, y in shape], True)
        for row in range(5)
        for shape in (left, right)
    ]
    parts.append(
        Contour(
            [
                (home[0] + 120.2 + x, home[1] + 40 + y)
                for x, y in ((0, 0), (28, 0), (28, 78), (0, 78))
            ],
            True,
        )
    )
    plan = plan_job(parts, raw())
    assert violations(plan.moves, 0.3) == 0 and plan.stats["min_x"] >= 0
    with pytest.raises(ValueError, match="o normal é 0,3"):
        plan_job(parts, raw(min_gap=1.5))
