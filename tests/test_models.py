"""Testes do catálogo de modelos prontos."""

import pytest

from jetracing.core.clearspace import crosses_itself
from jetracing.core.cove import SPACING, cove_profile, place_copies
from jetracing.core.geometry import bounds, signed_area
from jetracing.core.models import (
    GROUPS,
    MODELS,
    build_model,
    edge_label,
    edge_limit,
    group_models,
)
from jetracing.core.moulding import parse, profile
from jetracing.core.settings import JobSettings
from jetracing.core.toolpath import plan_job

from .desktop_helpers import app  # noqa: F401


@pytest.mark.parametrize("model", list(MODELS))
def test_every_model_has_exact_size_and_can_be_cut(model):
    width, height, edge = MODELS[model].size
    shape = build_model(model, width, height, edge)
    assert bounds([shape]) == pytest.approx((0, 0, width, height), abs=1e-6)
    assert shape.closed and not crosses_itself(shape)
    parts = place_copies(shape, 2, (10, 10, 1310, 710), [])
    plan = plan_job(parts, JobSettings(move_to_origin=False))
    assert len(parts) == 2 and not plan.warnings


@pytest.mark.parametrize("model", list(MODELS))
def test_models_accept_other_sizes_up_to_the_edge_limit(model):
    width, height, _ = MODELS[model].size
    for w, h in ((width * 1.7, height), (width, height * 1.5), (width / 2, height / 2)):
        limit = edge_limit(model, w, h)
        for edge in (limit, limit / 8):
            shape = build_model(model, w, h, edge)
            assert bounds([shape]) == pytest.approx((0, 0, w, h), abs=1e-6)
            assert not crosses_itself(shape)
        if edge_label(model):
            with pytest.raises(ValueError, match="no máximo"):
                build_model(model, w, h, limit * 1.05)


def test_catalogue_is_large_and_has_unique_names():
    assert len(MODELS) >= 30
    for group in GROUPS:
        names = [MODELS[key].label for key in group_models(group)]
        assert names and len(names) == len(set(names))


def test_unknown_models_and_recipes_are_refused():
    for values in (("x", 9, 9, 1), ("arch", 0, 9, 1), ("arch", 99, 99, -1)):
        with pytest.raises(ValueError):
            build_model(*values)
    with pytest.raises(ValueError):
        parse("L1,0 X2,2")
    with pytest.raises(ValueError):
        profile("L1,1 e", 100, 20, 30)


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


def test_dialog_inserts_models_ready_to_cut(app):
    from jetracing.ui.models import ModelsDialog

    app.set_block((10, 10, 410, 260))
    dialog = ModelsDialog(app)
    dialog.choose("classic")
    dialog.fields["width"].set("abc")
    dialog.accept()
    assert "inválido" in dialog.message.cget("text") and not app.contours
    dialog.fields["width"].set("100")
    dialog.fields["count"].set("9")
    dialog.choose("ogee")
    dialog.accept()
    assert len(app.contours) == 6
    assert "couberam 6 de 9" in app._notice_text.cget("text")
    assert app.generate() and not app.plan.warnings


def test_dialog_suggests_sizes_and_keeps_typed_ones(app):
    from jetracing.ui.models import ModelsDialog

    dialog = ModelsDialog(app)
    assert set(dialog.cards) == set(MODELS)
    dialog.choose("arch")
    assert dialog.fields["width"].get() == "600"
    dialog.fields["width"].set("700")
    dialog.choose("gable")
    assert dialog.fields["width"].get() == "700"
    dialog.choose("column")
    assert dialog.fields["width"].get() == "300"
    assert str(dialog.entries["edge"].cget("state")) == "disabled"
    dialog.fields["edge"].set("")
    assert dialog.refresh()
    dialog.window.destroy()
