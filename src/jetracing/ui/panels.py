"""Coluna de ferramentas, barra de opções e painel da peça."""

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, List

from ..core.snap import as_circle
from . import dims, theme
from .dialogs import number
from .theme import icon, icon_button
from .tools_edit import TOOLS

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

DIRECTIONS = {"Automático": None, "Horário": True, "Anti-horário": False}


def build_toolbox(app: "App", parent: ttk.Frame) -> None:
    """Cria a coluna de ferramentas.

    Args:
        app (App): Janela principal.
        parent (ttk.Frame): Onde colocar a coluna.
    """
    box = ttk.Frame(parent, padding=(6, 4))
    box.pack(side=tk.LEFT, fill=tk.Y)
    app.tool_var = tk.StringVar(app.root, value="select")
    low = app.root.winfo_screenheight() < 860
    style = ("Small." if low else "") + "Tool.Toolbutton"
    for tool in TOOLS:
        if tool.name in ("sheetcut", "pencil", "trim", "measure"):
            ttk.Separator(box).pack(fill=tk.X, pady=2 if low else 5)
        button = ttk.Radiobutton(
            box, text=" " + tool.label, image=icon(box, tool.icon), value=tool.name,
            compound=tk.LEFT, variable=app.tool_var, style=style,
            command=lambda n=tool.name: app.editor.choose_tool(n),
        )  # fmt: skip
        button.pack(fill=tk.X, pady=0 if low else 1)
        theme.Tooltip(button, "%s (tecla %s)" % (tool.label, tool.shortcut))


class DrawBar:
    """Barra de opções: medida digitada, imã, grade e cotas."""

    def __init__(self, app: "App", parent: ttk.Frame) -> None:
        """Monta a barra.

        Args:
            app (App): Janela principal.
            parent (ttk.Frame): Painel do desenho.
        """
        bar = ttk.Frame(parent, padding=(8, 5))
        bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.entry_label = ttk.Label(bar, text="Medida")
        self.entry_label.pack(side=tk.LEFT)
        app.point_entry = ttk.Entry(bar, width=13)
        app.point_entry.pack(side=tk.LEFT, padx=(6, 10))
        app.point_entry.bind("<Return>", lambda _e: app.editor.typed_point())
        app.point_entry.bind("<Escape>", lambda _e: app.viewer.focus_set())
        app.sides_var = tk.StringVar(app.root, value="6")
        app.radius_var = tk.StringVar(app.root, value="10")
        self.extras = {}
        for name, label, var, choices in (
            ("polygon", "Lados", app.sides_var, ("3", "4", "5", "6", "8", "12")),
            ("fillet", "Raio", app.radius_var, ("2", "5", "10", "20", "50")),
        ):
            frame = ttk.Frame(bar)
            ttk.Label(frame, text=label).pack(side=tk.LEFT, padx=(0, 4))
            ttk.Combobox(frame, textvariable=var, values=choices, width=5).pack(
                side=tk.LEFT
            )
            self.extras[name] = frame
        right = ttk.Frame(bar)
        right.pack(side=tk.RIGHT)
        app.snap_var = tk.BooleanVar(app.root, value=True)
        app.dims_var = tk.BooleanVar(app.root, value=False)
        app.grid_var = tk.StringVar(app.root, value="1")
        ttk.Checkbutton(right, text="Todas as medidas", variable=app.dims_var).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Checkbutton(right, text="Imã", variable=app.snap_var).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Label(right, text="Grade (mm)").pack(side=tk.LEFT, padx=(8, 4))
        ttk.Combobox(
            right, textvariable=app.grid_var, width=5,
            values=("0", "0,5", "1", "5", "10", "25"),
        ).pack(side=tk.LEFT)  # fmt: skip
        for var in (
            app.sides_var, app.radius_var, app.snap_var, app.dims_var, app.grid_var,
        ):  # fmt: skip
            var.trace_add("write", lambda *_: app.editor.options_changed())
        self.app = app

    def show_tool(self, tool) -> None:
        """Adapta a barra à ferramenta ativa.

        Args:
            tool (Tool): Ferramenta.
        """
        active = bool(tool.entry_label)
        self.entry_label.config(text=tool.entry_label or "Medida")
        self.app.point_entry.delete(0, tk.END)
        self.app.point_entry.config(state=tk.NORMAL if active else tk.DISABLED)
        for name, frame in self.extras.items():
            frame.pack_forget()
            if name == tool.name:
                frame.pack(side=tk.LEFT)


class PathPanel:
    """Aba "Peça": medidas, posição, organização e opções de corte."""

    def __init__(self, app: "App", notebook: ttk.Notebook) -> None:
        """Monta a aba.

        Args:
            app (App): Janela principal.
            notebook (ttk.Notebook): Abas da direita.
        """
        self.app = app
        self.widgets: List[ttk.Widget] = []
        self.tab = ttk.Frame(notebook, padding=12)
        notebook.add(self.tab, text="Peça")
        self.label = ttk.Label(self.tab, font=("Helvetica", 14, "bold"))
        self.label.pack(anchor="w")
        self.detail = ttk.Label(self.tab, style="Muted.TLabel", wraplength=270)
        self.detail.pack(anchor="w", pady=(2, 0))
        self._build_sizes()
        ed = app.editor
        self._section("Girar e espelhar")
        row = self._row()
        self.angle = ttk.Entry(row, width=6, justify="right")
        self.angle.insert(0, "90")
        self.angle.pack(side=tk.LEFT)
        self.angle.bind("<Return>", lambda _e: self._rotate())
        ttk.Label(row, text="graus").pack(side=tk.LEFT, padx=(4, 8))
        self._icons(row, (
            ("rotate", "Girar (anti-horário)", self._rotate),
            ("mirror_h", "Espelhar esquerda e direita", lambda: ed.mirror(True)),
            ("mirror_v", "Espelhar em cima e embaixo", lambda: ed.mirror(False)),
        ))  # fmt: skip
        self.widgets.append(self.angle)
        self._section("Alinhar (uma peça: na placa ou na mesa)")
        self._icons(self._row(), [
            ("al_" + how, tip, lambda h=how: ed.align(h))
            for how, tip in (
                ("left", "À esquerda"), ("hcenter", "Centro horizontal"),
                ("right", "À direita"), ("top", "Em cima"),
                ("vcenter", "Centro vertical"), ("bottom", "Embaixo"),
            )
        ] + [("center", "Centralizar na placa ou na mesa", ed.center_on_table)])  # fmt: skip
        self._section("Copiar e montar")
        self._icons(self._row(), (
            ("duplicate", "Duplicar", ed.duplicate),
            ("array", "Repetir em linhas e colunas", ed.array_dialog),
            ("offset", "Contorno paralelo", ed.offset_dialog),
            ("join", "Unir linhas abertas", ed.join),
            ("delete", "Apagar", ed.delete),
        ))  # fmt: skip
        self._build_cut()

    def _section(self, title: str) -> None:
        """Escreve o título de um grupo."""
        ttk.Label(self.tab, text=title, style="Section.TLabel").pack(
            anchor="w", pady=(14, 3)
        )

    def _row(self) -> ttk.Frame:
        """Cria uma linha."""
        row = ttk.Frame(self.tab)
        row.pack(fill=tk.X)
        return row

    def _icons(self, row: ttk.Frame, items) -> None:
        """Cria botões de ícone numa linha."""
        for name, tip, command in items:
            button = icon_button(row, name, tip, command)
            button.pack(side=tk.LEFT, padx=1)
            self.widgets.append(button)

    def _build_sizes(self) -> None:
        """Cria os campos de posição e tamanho."""
        self._section("Posição e tamanho (mm)")
        grid = self._row()
        self.fields = {}
        for i, (key, label) in enumerate(
            (("x", "X"), ("w", "Largura"), ("y", "Y"), ("h", "Altura"))
        ):
            col = i % 2 * 2
            ttk.Label(grid, text=label).grid(row=i // 2, column=col, sticky="w", pady=3)
            entry = ttk.Entry(grid, width=9, justify="right")
            entry.grid(row=i // 2, column=col + 1, padx=(6, 14), pady=3)
            entry.bind("<Return>", lambda _e, k=key: self._apply(k))
            entry.bind("<FocusOut>", lambda _e, k=key: self._apply(k))
            self.fields[key] = entry
            self.widgets.append(entry)
        self.lock = tk.BooleanVar(self.app.root, value=True)
        check = ttk.Checkbutton(self.tab, text="Manter proporção", variable=self.lock)
        check.pack(anchor="w", pady=(4, 0))
        self.widgets.append(check)

    def _build_cut(self) -> None:
        """Cria as opções de entrada e sentido do corte."""
        self._section("Corte desta peça")
        self.point_label = ttk.Label(self.tab, style="Muted.TLabel", wraplength=270)
        self.point_label.pack(anchor="w")
        row = self._row()
        self.point_buttons = []
        for text, command in (("Entrada aqui", lambda: self.set_point("start_index")),):
            button = ttk.Button(row, text=text, command=command, padding=(6, 4))
            button.pack(side=tk.LEFT, padx=(0, 4), pady=4)
            self.point_buttons.append(button)
        row = self._row()
        ttk.Label(row, text="Sentido").pack(side=tk.LEFT)
        self.direction = ttk.Combobox(
            row, values=list(DIRECTIONS), state="readonly", width=13
        )
        self.direction.pack(side=tk.LEFT, padx=8, pady=2)
        button = ttk.Button(row, text="Limpar", command=self.reset, padding=(6, 4))
        button.pack(side=tk.LEFT)
        self.point_buttons.append(button)
        self.direction.bind("<<ComboboxSelected>>", self.set_direction)

    def show(self) -> None:
        """Atualiza o painel conforme a seleção."""
        app, chosen = self.app, self.app.editor.selected()
        one = len(chosen) == 1
        for widget in self.widgets:
            widget.config(state=tk.NORMAL if chosen else tk.DISABLED)
        point = app.viewer.selected_point
        for i, button in enumerate(self.point_buttons):
            usable = one and (i == 1 or point is not None)
            button.config(state=tk.NORMAL if usable else tk.DISABLED)
        self.direction.config(state="readonly" if one else tk.DISABLED)
        self._fill()
        self.direction.set("Automático")
        if not chosen:
            self.label.config(text="Nenhuma peça selecionada")
            self.detail.config(text="Clique numa peça ou escolha uma ferramenta.")
            self.point_label.config(text="")
            return
        if not one:
            self.label.config(text="%d contornos" % len(chosen))
            self.detail.config(text="As medidas são do conjunto.")
            self.point_label.config(text="Escolha uma só peça para definir a entrada.")
            return
        contour = app.contours[chosen[0]]
        circle = as_circle(contour)
        name = (
            "Círculo Ø %s mm" % dims.fmt(2 * circle[1]) if circle
            else "Peça %d" % (chosen[0] + 1) if contour.closed
            else "Linha aberta %d" % (chosen[0] + 1)
        )  # fmt: skip
        self.label.config(text=name)
        inner = len(app.viewer.contents.get(chosen[0], ()))
        self.detail.config(
            text="%d pontos%s" % (
                len(contour.points),
                "; %d contorno(s) dentro se movem junto" % inner if inner else "",
            )
        )  # fmt: skip
        self.point_label.config(
            text="Clique perto do ponto desejado na peça." if point is None
            else "Ponto vermelho: X %s  Y %s"
            % tuple(dims.fmt(v) for v in contour.points[point])
        )  # fmt: skip
        names = {value: name for name, value in DIRECTIONS.items()}
        self.direction.set(names[contour.clockwise])

    def _fill(self) -> None:
        """Escreve posição e tamanho nos campos."""
        box = self.app.editor.selection_box()
        values = (
            {"x": box[0], "y": box[1], "w": box[2] - box[0], "h": box[3] - box[1]}
            if box else {}
        )  # fmt: skip
        self._shown = {k: dims.fmt(v, 3) for k, v in values.items()}
        for key, entry in self.fields.items():
            state = str(entry.cget("state"))
            entry.config(state=tk.NORMAL)
            entry.delete(0, tk.END)
            entry.insert(0, self._shown.get(key, ""))
            entry.config(state=state)

    def _apply(self, key: str) -> None:
        """Aplica a medida digitada num campo."""
        box, text = self.app.editor.selection_box(), self.fields[key].get()
        if not box or text == self._shown.get(key):
            return
        x0, y0, w, h = box[0], box[1], box[2] - box[0], box[3] - box[1]
        try:
            value = number(text)
            if key == "x":
                self.app.editor.move(value - x0, 0)
            elif key == "y":
                self.app.editor.move(0, value - y0)
            else:
                old = w if key == "w" else h
                if old < 1e-9:
                    raise ValueError("Esta medida é zero e não pode mudar.")
                factor = value / old
                if self.lock.get():
                    w, h = w * factor, h * factor
                elif key == "w":
                    w = value
                else:
                    h = value
                if value <= 0:
                    raise ValueError("A medida deve ser maior que zero.")
                self.app.editor.resize((x0, y0, x0 + w, y0 + h))
        except ValueError as exc:
            self.app.status.set(str(exc))
            self._fill()

    def _rotate(self) -> None:
        """Gira pelo ângulo digitado."""
        try:
            self.app.editor.rotate(number(self.angle.get()))
        except ValueError as exc:
            self.app.status.set(str(exc))

    def set_point(self, field: str) -> None:
        """Define a entrada no ponto clicado.

        Args:
            field (str): ``start_index``.
        """
        viewer = self.app.viewer
        point = viewer.selected_point
        if viewer.selected is not None and point is not None:
            self._change(**{field: point})

    def reset(self) -> None:
        """Volta o contorno ao modo automático."""
        if self.app.viewer.selected is not None:
            self._change(start_index=None, exit_index=None, clockwise=None)

    def set_direction(self, _event: tk.Event) -> None:
        """Aplica o sentido escolhido."""
        if self.app.viewer.selected is not None:
            self._change(clockwise=DIRECTIONS[self.direction.get()])

    def _change(self, **values) -> None:
        """Altera opções de corte da peça selecionada."""
        index, point = self.app.viewer.selected, self.app.viewer.selected_point
        self.app.editor.remember()
        for name, value in values.items():
            setattr(self.app.contours[index], name, value)
        self.app.editor.refresh({index}, point)
