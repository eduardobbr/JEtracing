"""Testes das ferramentas de desenho com mouse simulado."""

import pytest

from jetracing.core import edit
from jetracing.core.geometry import Contour, bounds
from jetracing.core.text_export import font_file

from .desktop_helpers import app, click, drag, mouse  # noqa: F401


@pytest.fixture
def part(app):  # noqa: F811
    """Retângulo de 300 x 200 com um furo, selecionável."""
    app.editor.add([edit.rectangle((100, 100), (400, 300))])
    app.editor.add([edit.circle((180, 200), 50)])
    app.editor.select(())
    return app


def box(app, index):  # noqa: F811
    """Caixa de um contorno arredondada."""
    return tuple(round(v, 3) for v in bounds([app.contours[index]]))


def test_drag_draws_exact_rectangle(app):  # noqa: F811
    app.editor.choose_tool("rect")
    drag(app, (100, 100), (400, 300))
    assert box(app, 0) == (100, 100, 400, 300)


def test_typed_sizes(app):  # noqa: F811
    for tool, values, expected in (
        ("rect", ("10;10", "200;150"), (10, 10, 210, 160)),
        ("circle", ("500;500", "d100"), (450, 450, 550, 550)),
        ("circle", ("500;500", "25"), (475, 475, 525, 525)),
    ):
        app.editor.choose_tool(tool)
        app.editor.tool.cursor = (900, 900)
        for text in values:
            app.point_entry.insert(0, text)
            app.editor.typed_point()
        assert box(app, -1) == pytest.approx(expected, abs=0.1)
    count = len(app.contours)
    app.editor.choose_tool("circle")
    for text in ("5;5", "abc"):
        app.point_entry.delete(0, "end")
        app.point_entry.insert(0, text)
        app.editor.typed_point()
    assert len(app.contours) == count and "inválido" in app.status.get()


def test_moving_a_part_carries_its_holes(part):
    drag(part, (350, 150), (450, 250))
    assert box(part, 0)[:2] == (200, 200)
    assert box(part, 1)[0] == pytest.approx(230, abs=0.1)
    part.editor.undo()
    assert box(part, 0)[:2] == (100, 100)


def test_resize_and_rotate_handles(part):
    click(part, (350, 150))
    drag(part, (400, 200), (500, 200))
    assert box(part, 0) == (100, 100, 500, 300)
    assert box(part, 1)[2] == pytest.approx(230, abs=0.1)  # O furo não estica.
    part.path_panel.fields["h"].delete(0, "end")
    part.path_panel.fields["h"].insert(0, "100")
    part.path_panel._apply("h")
    assert box(part, 0) == (100, 100, 300, 200)  # Proporção mantida.
    part.path_panel.fields["w"].delete(0, "end")
    part.path_panel.fields["w"].insert(0, "-5")
    part.path_panel._apply("w")
    assert box(part, 0) == (100, 100, 300, 200)
    part.editor.rotate(90)
    assert box(part, 0) == (150, 50, 250, 250)


def test_box_and_shift_selection(part):
    drag(part, (50, 50), (450, 350))
    assert part.editor.selected() == [0, 1]
    click(part, (350, 150), shift=True)
    assert part.editor.selected() == [1]
    click(part, (800, 800))
    assert part.editor.selected() == []


def test_trim_fillet_and_vertices(app):  # noqa: F811
    app.editor.add([edit.rectangle((100, 100), (400, 300))])
    app.editor.choose_tool("fillet")
    app.radius_var.set("40")
    click(app, (400, 300))
    assert len(app.contours[0].points) > 8
    app.editor.undo()
    app.editor.choose_tool("node")
    app.editor.select({0})
    drag(app, (400, 300), (500, 400))
    assert (500, 400) in app.contours[0].points
    app.editor.delete()
    assert len(app.contours[0].points) == 3
    app.editor.undo()
    app.editor.undo()
    app.editor.add([Contour([(50, 200), (450, 200)], False)])
    app.editor.choose_tool("trim")
    click(app, (250, 100))
    assert not app.contours[0].closed and box(app, 0) == (100, 200, 400, 300)


def test_align_array_and_paste(part, monkeypatch):
    part.editor.select({0})
    part.editor.center_on_table()
    assert box(part, 0) == (350, 400, 650, 600)
    part.editor.align("left")
    assert box(part, 0)[0] == 0 and box(part, 1)[0] == pytest.approx(30, abs=0.1)
    answer = {"cols": "3", "rows": "1", "gx": "10", "gy": "10"}
    monkeypatch.setattr("jetracing.ui.editor.ask_form", lambda *a: answer)
    part.editor.array_dialog()
    assert len(part.contours) == 6 and box(part, 2)[0] == 310
    part.editor.copy()
    part.editor.paste()
    assert len(part.contours) == 10


def test_keep_only_selection(part):
    part.editor.add([edit.rectangle((600, 600), (700, 700))])
    part.editor.select({0})
    part.editor.keep_selected()
    assert len(part.contours) == 2 and box(part, 0) == (10, 10, 310, 210)
    part.editor.undo()
    assert len(part.contours) == 3


def test_overlay_of_every_tool(part):
    part.dims_var.set(True)
    for name in part.editor.tools:
        part.editor.choose_tool(name)
        part.editor.select({0})
        for point in ((100, 100), (250, 260), (399, 120)):
            mouse(part, "<Motion>", point)
        part.root.update()
    part.editor.choose_tool("measure")
    click(part, (100, 100))
    click(part, (400, 300))
    assert part.editor.tool.last == ((100, 100), (400, 300))
    assert len(part.contours) == 2


def test_table_and_outside_drawing(app, tmp_path):  # noqa: F811
    app.settings.set_table("600", "400")
    assert app.viewer.table == (0, 0, 600, 400)
    path = tmp_path / "a.svg"
    path.write_text('<svg><rect x="-50" y="-900" width="80" height="20"/></svg>')
    assert app.open_file(str(path))
    assert box(app, 0)[:2] == (10, 10) and app._notice.winfo_manager()
    app.settings.set_table("x", "")
    assert app.viewer.table == (0, 0, 1000, 1000)


def test_font_lookup():
    assert font_file("arial.ttf") == "arial.ttf"
    with pytest.raises(ValueError):
        font_file("Fonte Que Nao Existe")
