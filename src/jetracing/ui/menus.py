"""Menus e atalhos de teclado."""

import tkinter as tk
from typing import TYPE_CHECKING, Callable

from ..core.block import rectangle_box
from .tools import PointTool
from .tools_edit import TOOLS

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

_TYPING = ("TEntry", "Entry", "TCombobox", "Text")


def _modifier(root: tk.Misc) -> str:
    """Tecla de atalho do sistema: Command no Mac, Control nos outros."""
    return "Command" if root.tk.call("tk", "windowingsystem") == "aqua" else "Control"


def build_menu(app: "App") -> None:
    """Cria a barra de menus.

    Args:
        app (App): Janela principal.
    """
    ed, key = app.editor, _modifier(app.root)
    key = "Cmd" if key == "Command" else "Ctrl"
    bar = tk.Menu(app.root)
    for title, items in (
        (
            "Arquivo",
            (
                ("Novo desenho", "N", app.new_drawing),
                ("Abrir desenho...", "O", app.open_dialog),
                ("Salvar desenho (JSON)...", "S", app.save_json),
                ("Exportar DXF...", "", app.save_dxf),
                None,
                ("Salvar G-code...", "G", app.save_dialog),
                None,
                ("Sair", "", app.quit),
            ),
        ),
        (
            "Editar",
            (
                ("Desfazer", "Z", ed.undo),
                ("Refazer", "Y", ed.redo),
                None,
                ("Copiar", "C", ed.copy),
                ("Colar", "V", ed.paste),
                ("Duplicar", "D", ed.duplicate),
                ("Selecionar tudo", "A", ed.select_all),
                ("Apagar", "", ed.delete),
                None,
                ("Inserir modelo...", "", app.models_dialog),
                ("Preencher a placa...", "", app.fill_dialog),
                ("Repetir em grade...", "", ed.array_dialog),
                ("Contorno paralelo...", "", ed.offset_dialog),
                ("Unir linhas", "", ed.join),
                ("Centralizar na placa", "", ed.center_on_table),
                ("Cortar só a seleção", "", ed.keep_selected),
            ),
        ),
        (
            "Exibir",
            (
                ("Aproximar", "", lambda: app.viewer.zoom(True)),
                ("Afastar", "", lambda: app.viewer.zoom(False)),
                ("Enquadrar o desenho", "", lambda: app.viewer.fit()),
                ("Ver a mesa inteira", "", lambda: app.viewer.fit_table()),
                None,
                ("Tamanho da mesa...", "", app.table_dialog),
                ("Placa de isopor...", "", app.block_dialog),
                ("Tirar a placa", "", lambda: app.set_block(None)),
            ),
        ),
    ):
        menu = tk.Menu(bar, tearoff=0)
        for item in items:
            if item is None:
                menu.add_separator()
                continue
            label, letter, command = item
            hint = "%s+%s" % (key, letter) if letter else ""
            menu.add_command(label=label, accelerator=hint, command=command)
        bar.add_cascade(label=title, menu=menu)
    app.root.config(menu=bar)


def bind_keys(app: "App") -> None:
    """Liga os atalhos, que não atuam enquanto se digita num campo.

    Args:
        app (App): Janela principal.
    """
    root, ed, mod = app.root, app.editor, _modifier(app.root)

    def bind(sequence: str, command: Callable, always: bool = False) -> None:
        def handler(event):
            widget = event.widget
            kind = widget.winfo_class() if hasattr(widget, "winfo_class") else ""
            inside = hasattr(widget, "winfo_toplevel")
            if inside and widget.winfo_toplevel() is not root:
                return
            if always or kind not in _TYPING:
                command()

        root.bind(sequence, handler)

    for letter, command, always in (
        ("n", app.new_drawing, True), ("o", app.open_dialog, True),
        ("s", app.save_json, True), ("g", app.save_dialog, True),
        ("z", ed.undo, False), ("y", ed.redo, False), ("c", ed.copy, False),
        ("v", ed.paste, False), ("a", ed.select_all, False),
        ("d", ed.duplicate, False),
    ):  # fmt: skip
        bind("<%s-%s>" % (mod, letter), command, always)
    bind("<F5>", app.cut, True)
    bind("<Delete>", ed.delete)
    bind("<BackSpace>", ed.backspace)
    bind("<Escape>", ed.cancel)
    bind("<Return>", lambda: (ed.tool.finish(), app.viewer.overlay()))
    for name, x, y in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, 1), ("Down", 0, -1)):
        bind("<%s>" % name, lambda x=x, y=y: ed.nudge(x, y, False))
        bind("<Shift-%s>" % name, lambda x=x, y=y: ed.nudge(x, y, True))
    app.viewer.bind("<Key>", lambda event: _canvas_key(app, event))


def _canvas_key(app: "App", event: tk.Event) -> None:
    """Letras trocam de ferramenta; números vão para o campo de medida."""
    char, tool = event.char or "", app.editor.tool
    # Reason: bits 2 (Control) e 3 (Command) indicam atalho, não digitação.
    if not char or event.state & 0b1100:
        return
    drawing = isinstance(tool, PointTool) and bool(tool.points)
    numeric = char in "0123456789@-,." or (char == "d" and tool.name == "circle")
    if numeric and tool.entry_label and (drawing or char != "d"):
        app.point_entry.focus_set()
        app.point_entry.insert(tk.END, char)
        return
    for cls in TOOLS:
        if char.upper() == cls.shortcut:
            app.editor.choose_tool(cls.name)
            return


def popup(app: "App", event: tk.Event) -> None:
    """Abre o menu da peça sob o cursor.

    Args:
        app (App): Janela principal.
        event (tk.Event): Clique do botão direito.
    """
    ed, panel = app.editor, app.path_panel
    if ed.tool.name not in ("select", "node"):
        if ed.tool.name in ("line", "curve") and ed.tool.points:
            ed.tool.finish()  # Como em outros CADs, o botão direito conclui.
        return
    index, point = app.viewer.pick(event.x, event.y)
    if index is not None:
        current = set(ed.selected())
        ed.select(current if index in current else {index}, point)
    menu = tk.Menu(app.root, tearoff=0)
    items = [("Colar", ed.paste)]
    if ed.selected():
        items = [
            ("Cortar só a seleção", ed.keep_selected),
            None,
            ("Entrada do corte aqui", lambda: panel.set_point("start_index")),
            None,
            ("Duplicar", ed.duplicate),
            ("Copiar", ed.copy),
            ("Colar", ed.paste),
            ("Preencher a placa com esta peça...", app.fill_dialog),
            ("Repetir em grade...", ed.array_dialog),
            ("Contorno paralelo...", ed.offset_dialog),
            None,
            ("Girar 90°", lambda: ed.rotate(90)),
            ("Espelhar esquerda/direita", lambda: ed.mirror(True)),
            ("Centralizar na placa", ed.center_on_table),
            None,
            ("Apagar", ed.delete),
        ]
    chosen = ed.selected()
    if len(chosen) == 1 and rectangle_box(app.contours[chosen[0]]):
        items.insert(1, ("É a placa de isopor", lambda: app.use_as_block(chosen[0])))
    for item in items:
        if item is None:
            menu.add_separator()
        else:
            menu.add_command(label=item[0], command=item[1])
    menu.tk_popup(event.x_root, event.y_root)
