"""Comandos de edição da janela principal."""

import logging
from tkinter import messagebox
from typing import TYPE_CHECKING, Callable, Dict, Iterable, List, Optional

from ..core import edit, modify
from ..core.geometry import Contour, Point, bounds, join_contours
from ..core.snap import Box
from ..core.text_export import text_contours
from .dialogs import ask_form, number
from .tools import PointTool, Tool
from .tools_edit import TOOLS

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

log = logging.getLogger("jetracing")
NONE_SELECTED = "Selecione uma ou mais peças primeiro."


class Editor:
    """Altera o desenho, sempre registrando para desfazer."""

    def __init__(self, app: "App") -> None:
        """Inicializa o editor.

        Args:
            app (App): Janela principal.
        """
        self.app = app
        self.history = edit.History()
        self.dirty = False
        self.sides, self.radius = 6, 10.0
        self.clipboard: List[Contour] = []
        self.tools: Dict[str, Tool] = {}
        self.tool: Optional[Tool] = None
        self._text = {"text": "", "height": "50", "font": "Arial", "bold": "Não"}

    def attach(self) -> None:
        """Cria as ferramentas depois que a área de desenho existe."""
        self.tools = {cls.name: cls(self) for cls in TOOLS}
        self.choose_tool("select")

    # Estado ---------------------------------------------------------------

    def say(self, text: str) -> None:
        """Mostra uma mensagem na barra inferior.

        Args:
            text (str): Mensagem.
        """
        self.app.status.set(text)

    def remember(self) -> None:
        """Guarda o desenho atual antes de alterá-lo."""
        self.history.push(self.app.contours)
        self.dirty = True

    def refresh(self, selection: Iterable[int] = (), point=None) -> None:
        """Redesenha depois de uma alteração.

        Args:
            selection (Iterable[int]): Peças que ficam selecionadas.
            point (Optional[int]): Vértice escolhido.
        """
        chosen = set(selection)
        self.app.viewer.selection = set()
        self.app._invalidate()
        self.select(chosen, point)

    def select(self, chosen: Iterable[int], point: Optional[int] = None) -> None:
        """Define a seleção.

        Args:
            chosen (Iterable[int]): Índices.
            point (Optional[int]): Vértice clicado.
        """
        view = self.app.viewer
        view.selection = {i for i in chosen if i < len(self.app.contours)}
        view.selected_point = point if len(view.selection) == 1 else None
        self.app.path_panel.show()
        view.redraw()

    def selected(self) -> List[int]:
        """Índices selecionados.

        Returns:
            List[int]: Índices em ordem.
        """
        return sorted(
            i for i in self.app.viewer.selection if i < len(self.app.contours)
        )

    def with_contents(self) -> List[int]:
        """Seleção mais os furos e desenhos que estão dentro dela.

        Returns:
            List[int]: Índices em ordem.
        """
        result = set(self.selected())
        for i in list(result):
            result |= self.app.viewer.contents.get(i, set())
        return sorted(result)

    def selection_box(self) -> Optional[Box]:
        """Caixa da seleção.

        Returns:
            Optional[Box]: Caixa em mm.
        """
        return bounds([self.app.contours[i] for i in self.selected()])

    def choose_tool(self, name: str) -> None:
        """Ativa uma ferramenta.

        Args:
            name (str): Nome da ferramenta.
        """
        if self.tool:
            self.tool.cancel()
        self.tool = self.tools[name]
        view = self.app.viewer
        view.tool, view.snap = self.tool, None
        view.config(cursor=self.tool.pointer)
        self.app.tool_var.set(name)
        if name not in ("select", "pan") and self.app.plan:
            self.app._invalidate()  # Volta à vista do desenho.
        self.app.draw_bar.show_tool(self.tool)
        self.say(self.tool.hint)
        view.overlay()

    def options_changed(self) -> None:
        """Lê imã, grade, cotas, lados e raio da barra de opções."""
        view = self.app.viewer
        view.snap_on = self.app.snap_var.get()
        view.show_all = self.app.dims_var.get()
        try:
            view.grid = max(number(self.app.grid_var.get()), 0.0)
        except ValueError:
            pass
        try:
            self.sides = min(max(int(self.app.sides_var.get()), 3), 200)
        except ValueError:
            pass
        try:
            self.radius = max(number(self.app.radius_var.get()), 0.0)
        except ValueError:
            pass
        view.overlay()

    # Criação --------------------------------------------------------------

    def add(self, contours: List[Contour]) -> None:
        """Acrescenta figuras desenhadas e as seleciona.

        Args:
            contours (List[Contour]): Novos contornos.
        """
        self.remember()
        start = len(self.app.contours)
        self.app.contours.extend(contours)
        self.refresh(range(start, len(self.app.contours)))

    def typed_point(self) -> None:
        """Usa a medida digitada na ferramenta ativa."""
        try:
            self.tool.typed(self.app.point_entry.get())
        except ValueError as exc:
            self.say(str(exc))
            return
        self.app.point_entry.delete(0, "end")
        self.app.viewer.focus_set()
        self.app.viewer.overlay()

    def ask_text(self, position: Point) -> None:
        """Pergunta o texto, a altura e a fonte e insere os contornos.

        Args:
            position (Point): Início da linha de base.
        """
        last = self._text
        answer = ask_form(
            self.app.root,
            "Texto",
            [
                ("text", "Texto", last["text"], None),
                ("height", "Altura das maiúsculas (mm)", last["height"], None),
                ("font", "Fonte", last["font"], self.app.font_names()),
                ("bold", "Negrito", last["bold"], ("Não", "Sim")),
            ],
        )
        if not answer:
            return
        self._text = answer
        self.say("Carregando a fonte...")
        self.app.root.update_idletasks()
        try:
            shapes = text_contours(
                answer["text"], number(answer["height"]), position,
                answer["font"], answer["bold"] == "Sim",
            )  # fmt: skip
        except ValueError as exc:
            self.say("Texto não criado")
            messagebox.showerror("Texto", str(exc), parent=self.app.root)
            return
        self.add(shapes)
        self.choose_tool("select")

    # Edição ---------------------------------------------------------------

    def _replace(self, chosen: List[int], new: List[Contour]) -> None:
        """Troca contornos mantendo a seleção atual."""
        keep = self.selected()
        self.remember()
        for i, contour in zip(chosen, new):
            self.app.contours[i] = contour
        self.refresh(keep)

    def _rigid(self, change: Callable[[Contour, Point], Contour]) -> None:
        """Aplica uma mudança à seleção junto com o que há dentro dela."""
        box = self.selection_box()
        if not box:
            self.say(NONE_SELECTED)
            return
        center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        group = self.with_contents()
        self._replace(group, [change(self.app.contours[i], center) for i in group])

    def move(self, dx: float, dy: float) -> None:
        """Move a seleção.

        Args:
            dx (float): Deslocamento X.
            dy (float): Deslocamento Y.
        """
        self._rigid(lambda c, _: edit.translated(c, dx, dy))

    def rotate(self, angle: float) -> None:
        """Gira a seleção em torno do centro.

        Args:
            angle (float): Graus no sentido anti-horário.
        """
        self._rigid(lambda c, center: edit.rotated(c, angle, center))

    def mirror(self, horizontal: bool) -> None:
        """Espelha a seleção.

        Args:
            horizontal (bool): Inverte esquerda e direita.
        """
        self._rigid(lambda c, center: edit.mirrored(c, horizontal, center))

    def resize(self, box: Box) -> None:
        """Ajusta a seleção para ocupar uma caixa.

        Args:
            box (Box): Nova caixa em mm.

        Raises:
            ValueError: Se a largura ou a altura não for positiva.
        """
        chosen = self.selected()
        if chosen:
            new = modify.fit_to_box([self.app.contours[i] for i in chosen], box)
            self._replace(chosen, new)

    def align(self, how: str) -> None:
        """Alinha a seleção entre si, ou com a mesa se for uma só peça.

        Args:
            how (str): Ver ``modify.align``.
        """
        chosen = self.selected()
        if not chosen:
            self.say(NONE_SELECTED)
            return
        contours, contents = self.app.contours, self.app.viewer.contents
        # Reason: furos acompanham a peça externa e não se alinham sozinhos.
        inner = set().union(*(contents.get(i, set()) for i in chosen))
        outer = [i for i in chosen if i not in inner]
        aligned = modify.align([contours[i] for i in outer], how, self.app.viewer.area)
        new: Dict[int, Contour] = {}
        for i, contour in zip(outer, aligned):
            dx = contour.points[0][0] - contours[i].points[0][0]
            dy = contour.points[0][1] - contours[i].points[0][1]
            for k in {i} | contents.get(i, set()):
                new[k] = edit.translated(contours[k], dx, dy)
        self._replace(list(new), list(new.values()))

    def center_on_table(self) -> None:
        """Centraliza a seleção inteira na mesa, sem mudar o arranjo."""
        box, table = self.selection_box(), self.app.viewer.area
        if box:
            self.move(
                (table[0] + table[2] - box[0] - box[2]) / 2,
                (table[1] + table[3] - box[1] - box[3]) / 2,
            )

    def keep_selected(self) -> None:
        """Deixa só a seleção, no canto da mesa; desfazer traz o resto."""
        box, group = self.selection_box(), self.with_contents()
        if not box:
            self.say(NONE_SELECTED)
            return
        self.remember()
        dx, dy = 10 - box[0], 10 - box[1]
        self.app.contours = [
            edit.translated(self.app.contours[i], dx, dy) for i in group
        ]
        self.refresh(range(len(group)))
        self.app.notify([])
        self.app.viewer.fit_table()
        self.say("Só a seleção ficou na mesa. Desfazer traz o desenho completo.")

    def copy(self) -> None:
        """Copia a seleção."""
        group = self.with_contents()
        if group:
            self.clipboard = [self.app.contours[i] for i in group]
            self.say("%d contorno(s) copiado(s)." % len(group))

    def paste(self) -> None:
        """Cola ao lado do original; colar de novo desloca mais."""
        if self.clipboard:
            self.clipboard = [edit.translated(c, 10, 10) for c in self.clipboard]
            self.add(list(self.clipboard))

    def duplicate(self) -> None:
        """Copia a seleção ao lado."""
        group = self.with_contents()
        if not group:
            self.say(NONE_SELECTED)
            return
        self.add([edit.translated(self.app.contours[i], 10, 10) for i in group])

    def array_dialog(self) -> None:
        """Repete a seleção em linhas e colunas."""
        group = [self.app.contours[i] for i in self.with_contents()]
        answer = self._form(
            "Repetir em grade",
            [
                ("cols", "Colunas", "2", None),
                ("rows", "Linhas", "2", None),
                ("gx", "Distância entre colunas (mm)", "10", None),
                ("gy", "Distância entre linhas (mm)", "10", None),
            ],
        )
        if answer:
            self._create(
                lambda: modify.array_copies(
                    group, int(number(answer["cols"])), int(number(answer["rows"])),
                    number(answer["gx"]), number(answer["gy"]),
                )
            )  # fmt: skip

    def offset_dialog(self) -> None:
        """Cria contornos paralelos à seleção."""
        group = [self.app.contours[i] for i in self.selected()]
        answer = self._form(
            "Contorno paralelo",
            [("gap", "Distância (mm); negativa = para dentro", "10", None)],
        )
        if answer:
            self._create(
                lambda: [
                    new
                    for c in group
                    for new in modify.parallel(c, number(answer["gap"]))
                ]
            )

    def _form(self, title: str, fields) -> Optional[Dict[str, str]]:
        """Abre um formulário que depende de haver seleção."""
        if not self.selected():
            self.say(NONE_SELECTED)
            return None
        return ask_form(self.app.root, title, fields)

    def _create(self, make: Callable[[], List[Contour]]) -> None:
        """Acrescenta o resultado de ``make`` ou mostra o erro."""
        try:
            new = make()
        except ValueError as exc:
            messagebox.showerror("Confira os dados", str(exc), parent=self.app.root)
            return
        if new:
            self.add(new)

    def join(self) -> None:
        """Une linhas e arcos selecionados que se tocam."""
        chosen = {i for i in self.selected() if not self.app.contours[i].closed}
        if not chosen:
            self.say("Selecione linhas ou arcos abertos para unir.")
            return
        joined, _ = join_contours([self.app.contours[i] for i in sorted(chosen)])
        self.remember()
        keep = [c for i, c in enumerate(self.app.contours) if i not in chosen]
        self.app.contours[:] = keep + joined
        self.refresh(range(len(keep), len(self.app.contours)))
        self.say("%d linha(s) viraram %d contorno(s)." % (len(chosen), len(joined)))

    def replace_at(self, index: int, new: List[Contour]) -> None:
        """Troca um contorno por outros.

        Args:
            index (int): Contorno.
            new (List[Contour]): Substitutos; vazio apaga.
        """
        self.remember()
        self.app.contours[index : index + 1] = new
        self.refresh()

    def change_vertex(self, change: Callable[[Contour], Contour], point: int) -> None:
        """Altera a peça selecionada mantendo um vértice escolhido.

        Args:
            change (Callable): Recebe e devolve o contorno.
            point (int): Vértice que fica escolhido.
        """
        index = self.selected()[0]
        self.remember()
        self.app.contours[index] = change(self.app.contours[index])
        self.refresh({index}, point)

    def delete(self) -> None:
        """Apaga a seleção, ou só o vértice na ferramenta Vértices."""
        chosen = self.selected()
        if not chosen:
            return
        point = self.app.viewer.selected_point
        if self.tool.name == "node" and point is not None:
            new = modify.remove_vertex(self.app.contours[chosen[0]], point)
            if new:
                self.change_vertex(lambda _c: new, min(point, len(new.points) - 1))
            else:
                self.say("A peça não pode ter menos pontos.")
            return
        self.remember()
        self.app.contours[:] = [
            c for i, c in enumerate(self.app.contours) if i not in chosen
        ]
        self.refresh()

    def select_all(self) -> None:
        """Seleciona tudo."""
        self.choose_tool("select")
        self.select(range(len(self.app.contours)))

    def cancel(self) -> None:
        """Descarta a ação em andamento; sem ação, volta a Selecionar."""
        if self.tool.cancel():
            self.app.viewer.overlay()
        elif self.tool.name != "select":
            self.choose_tool("select")
        else:
            self.select(())

    def backspace(self) -> None:
        """Volta um ponto da figura ou apaga a seleção."""
        if isinstance(self.tool, PointTool):
            self.tool.backspace()
            self.app.viewer.overlay()
        else:
            self.delete()

    def nudge(self, x: int, y: int, big: bool) -> None:
        """Move com as setas.

        Args:
            x (int): -1, 0 ou 1.
            y (int): -1, 0 ou 1.
            big (bool): Passo dez vezes maior.
        """
        if self.selected():
            step = (self.app.viewer.grid or 1.0) * (10 if big else 1)
            self.move(x * step, y * step)

    def undo(self) -> None:
        """Desfaz."""
        self._restore(self.history.undo(self.app.contours))

    def redo(self) -> None:
        """Refaz."""
        self._restore(self.history.redo(self.app.contours))

    def _restore(self, contours: Optional[List[Contour]]) -> None:
        """Troca o desenho por um estado do histórico."""
        self.tool.cancel()
        if contours is not None:
            self.app.contours, self.dirty = contours, True
            self.refresh()
