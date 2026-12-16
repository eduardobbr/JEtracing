"""Testes da janela desktop (ignorados se não houver tela)."""

import json
import os

import pytest

from jetracing.core.geometry import Contour
from jetracing.main import self_test

from .conftest import EXAMPLES
from .desktop_helpers import app, click  # noqa: F401

SAMPLE = os.path.join(EXAMPLES, "sample_simple_shape.json")


def test_open_generate_and_save(app, monkeypatch, tmp_path):
    assert app.open_file(SAMPLE)
    target = str(tmp_path / "saída.tap")
    monkeypatch.setattr(
        "jetracing.ui.files.filedialog.asksaveasfilename", lambda **k: target
    )
    app.save_dialog()
    with open(target, "rb") as handle:
        assert handle.read().endswith(b"M30\r\n")
    app.viewer.set_progress(0.5)
    app.root.update()


def test_changes_discard_old_gcode(app):
    app.open_file(SAMPLE)
    app.generate()
    assert app.gcode
    app.settings._vars["feed_rate"].set("450,5")
    assert app.gcode == "" and app.plan is None
    app.generate()
    assert "F450.500" in app.gcode


def test_click_selects_and_sets_entry(app):
    app.open_file(SAMPLE)
    app.root.update()
    corner = app.viewer.contours[0].points[2]
    index, point = app.viewer.pick(*app.viewer.to_screen(corner))
    app.editor.select({index}, point)
    assert (app.viewer.selected, app.viewer.selected_point) == (0, 2)
    assert app.contours[0].start_index is None  # Clicar não altera nada.
    app.path_panel.set_point("start_index")
    assert app.contours[0].start_index == 2
    count = len(app.contours)
    app.editor.delete()
    assert len(app.contours) == count - 1 and app.viewer.selected is None


def test_json_keeps_choices(app, monkeypatch, tmp_path):
    app.open_file(SAMPLE)
    app.contours[0].start_index = 1
    target = str(tmp_path / "d.json")
    monkeypatch.setattr(
        "jetracing.ui.files.filedialog.asksaveasfilename", lambda **k: target
    )
    app.save_json()
    with open(target, encoding="utf-8") as handle:
        assert json.load(handle)["shapes"][0]["start_index"] == 1
    app.open_file(target)
    assert app.contours[0].start_index == 1


def test_errors_are_shown_and_keep_current_drawing(app, tmp_path):
    app.open_file(SAMPLE)
    bad = tmp_path / "x.dxf"
    bad.write_text("nada")
    assert not app.open_file(str(bad))
    assert app.shown[-1][0] == "showerror" and app.contours
    app.settings._vars["kerf"].set("abc")
    assert not app.generate()
    assert "kerf" in app.shown[-1][1][1]


def test_self_test(tmp_path, app):
    report = str(tmp_path / "r.txt")
    assert self_test(report) == 0


def test_draw_from_scratch_edit_undo_and_cut(app):
    app.editor.choose_tool("rect")
    app.tool_var.set("rect")
    for text in ("0;0", "@100;50"):
        app.point_entry.insert(0, text)
        app.editor.typed_point()
    app.editor.choose_tool("circle")
    click(app, (50, 25))
    click(app, (60, 25))
    assert len(app.contours) == 2 and all(c.closed for c in app.contours)
    app.editor.move(5, 0)
    assert app.contours[1].points[0][0] == pytest.approx(65, abs=1)
    app.editor.undo()
    app.editor.undo()
    assert len(app.contours) == 1
    app.editor.redo()
    assert len(app.contours) == 2
    assert app.generate() and "M30" in app.gcode


def test_line_tool_closes_and_join(app):
    app.editor.choose_tool("line")
    for point in ((0, 0), (40, 0), (40, 40), (0, 0)):
        app.editor.tool.add_point(point)
    assert len(app.contours) == 1 and app.contours[0].closed
    for pair in (((100, 0), (150, 0)), ((150, 0), (150, 50))):
        for point in pair:
            app.editor.tool.add_point(point)
        app.editor.tool.finish()
    app.editor.select_all()
    app.editor.join()
    assert len(app.contours) == 2


def test_text_and_dxf_export(app, monkeypatch, tmp_path):
    answer = {"text": "Ola", "height": "40", "font": "Arial", "bold": "Não"}
    monkeypatch.setattr("jetracing.ui.editor.ask_form", lambda *a: answer)
    app.editor.choose_tool("text")
    app.editor.tool.add_point((20, 20))
    app.root.update()
    assert len(app.contours) >= 4
    target = str(tmp_path / "t.dxf")
    monkeypatch.setattr(
        "jetracing.ui.files.filedialog.asksaveasfilename", lambda **k: target
    )
    app.save_dxf()
    count = len(app.contours)
    assert not app.editor.dirty and app.open_file(target)
    assert len(app.contours) == count


def test_part_on_home_is_moved_with_permission(app, monkeypatch):
    app.open_file(SAMPLE)
    monkeypatch.setattr("jetracing.ui.app.messagebox.askyesno", lambda *a, **k: False)
    before = list(app.contours[0].points)
    assert not app.generate() and app.contours[0].points == before
    monkeypatch.setattr(
        "jetracing.ui.app.messagebox.askyesno", lambda t, *a, **k: "X0" in t
    )
    assert app.generate()
    assert min(x for c in app.contours for x, _ in c.points) == pytest.approx(10)
    app.editor.undo()
    assert app.contours[0].points == before


def test_touching_parts_are_selected(app):
    pts = [(20, 20), (60, 20), (60, 60), (20, 60)]
    for dx in (0, 40, 200):
        app.contours.append(Contour([(x + dx, y) for x, y in pts], True))
    assert not app.generate()
    assert app.shown[-1][1][0] == "Peças encostadas"
    assert set(app.editor.selected()) == {0, 1}
