"""Testes das sancas prontas."""

import pytest

from jetracing.core.clearspace import crosses_itself
from jetracing.core.cove import MODELS, SPACING, cove_profile, place_copies
from jetracing.core.geometry import bounds, signed_area
from jetracing.core.settings import JobSettings
from jetracing.core.toolpath import plan_job

from .desktop_helpers import app  # noqa: F401


@pytest.mark.parametrize("model", list(MODELS))
def test_every_model_has_exact_size_and_can_be_cut(model):
    shape = cove_profile(model, 120, 80, 12)
    assert bounds([shape]) == pytest.approx((0, 0, 120, 80))
    assert shape.closed and not crosses_itself(shape)
    assert 0 < abs(signed_area(shape.points)) < 120 * 80
    parts = place_copies(shape, 12, (10, 10, 610, 410), [])
    plan = plan_job(parts, JobSettings(move_to_origin=False))
    assert len(parts) == 12 and not plan.warnings


def test_hollow_model_uses_less_material_than_round():
    areas = [
        abs(signed_area(cove_profile(m, 100, 100, 10).points))
        for m in ("cove", "straight", "round")
    ]
    assert areas == sorted(areas)


def test_bad_sizes_are_refused():
    for values in (("cove", 0, 50, 5), ("cove", 100, 50, 40), ("x", 100, 100, 5)):
        with pytest.raises(ValueError):
            cove_profile(*values)


def test_copies_stop_at_the_sheet_and_avoid_existing_parts():
    shape = cove_profile("cove", 100, 100, 10)
    first = place_copies(shape, 1, (0, 0, 230, 230), [])
    rest = place_copies(shape, 9, (0, 0, 230, 230), first)
    assert len(rest) == 3
    boxes = [bounds([c]) for c in first + rest]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            assert max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3]) >= (
                SPACING - 1e-6
            )
    assert place_copies(shape, 1, (0, 0, 50, 50), []) == []


def test_dialog_inserts_coves_ready_to_cut(app):
    from jetracing.ui.cove import CoveDialog

    app.set_block((10, 10, 410, 260))
    dialog = CoveDialog(app)
    dialog.fields["width"].set("abc")
    dialog.accept()
    assert "inválido" in dialog.message.cget("text") and not app.contours
    dialog.fields["width"].set("100")
    dialog.fields["count"].set("9")
    dialog.model.set("ogee")
    dialog.accept()
    assert len(app.contours) == 6
    assert "couberam 6 de 9" in app._notice_text.cget("text")
    assert app.generate() and not app.plan.warnings
