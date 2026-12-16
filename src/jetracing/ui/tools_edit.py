"""Ferramentas de edição: vértices, aparar, arredondar e mover a vista."""

from typing import TYPE_CHECKING, List, Optional, Tuple

from ..core import curves, modify
from ..core.geometry import Contour, Point, distance
from ..core.snap import corner_indices
from . import dims, theme
from .dialogs import number
from .tools import Tool
from .tools_draw import DRAW_TOOLS, MeasureTool
from .tools_free import PencilTool
from .tools_select import SelectTool
from .tools_sheet import SheetCutTool

if TYPE_CHECKING:  # pragma: no cover
    from .viewer import MouseEvent


class NodeTool(Tool):
    """Edita os vértices de uma peça."""

    name, label, icon, shortcut = "node", "Vértices", "node", "N"
    hint = (
        "Arraste um vértice. Duplo clique na linha cria um ponto. Delete apaga o "
        "ponto escolhido."
    )
    pointer = "arrow"

    def __init__(self, editor) -> None:
        """Inicializa sem vértice.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self._grab: Optional[int] = None
        self._target: Optional[Point] = None

    def _vertex_at(self, ev: "MouseEvent") -> Optional[int]:
        """Vértice da peça selecionada sob o mouse."""
        chosen = self.ed.selected()
        if len(chosen) != 1:
            return None
        pts = self.view.contours[chosen[0]].points
        k = min(range(len(pts)), key=lambda i: distance(pts[i], ev.p))
        return k if distance(pts[k], ev.p) * self.view.scale_px <= 9 else None

    def press(self, ev: "MouseEvent") -> None:
        """Pega um vértice ou escolhe outra peça."""
        self._grab = self._vertex_at(ev)
        self._target = None
        if self._grab is not None:
            self.ed.select(self.ed.selected(), self._grab)
            return
        index, _ = self.view.pick(ev.x, ev.y)
        self.ed.select(() if index is None else {index})

    def drag(self, ev: "MouseEvent") -> None:
        """Mostra a nova posição."""
        if self._grab is not None:
            i = self.ed.selected()[0]
            pts = self.view.contours[i].points
            near = [pts[self._grab - 1], pts[(self._grab + 1) % len(pts)]]
            self._target = self.view.find_snap(ev, near, {i})

    def release(self, ev: "MouseEvent", moved: bool) -> None:
        """Aplica o movimento do vértice."""
        grab, target = self._grab, self._target
        self._grab = self._target = None
        self.view.snap = None
        if moved and grab is not None and target:
            self.ed.change_vertex(lambda c: modify.move_vertex(c, grab, target), grab)

    def double(self, ev: "MouseEvent") -> bool:
        """Cria um vértice na linha."""
        if self._vertex_at(ev) is None and len(self.ed.selected()) == 1:
            contour = self.view.contours[self.ed.selected()[0]]
            new, index = modify.insert_vertex(contour, ev.p)
            if distance(new.points[index], ev.p) * self.view.scale_px <= 12:
                self.ed.change_vertex(lambda _c: new, index)
                return True
        return False

    def cancel(self) -> bool:
        """Abandona o arraste.

        Returns:
            bool: True se havia arraste.
        """
        busy, self._grab, self._target = self._target is not None, None, None
        return busy

    def overlay(self) -> None:
        """Mostra vértices e o comprimento dos trechos vizinhos."""
        chosen, view = self.ed.selected(), self.view
        if len(chosen) != 1:
            return
        contour = view.contours[chosen[0]]
        active = view.selected_point
        if active is None:
            self.ed.tools["select"].measure_selection()
        if self._grab is not None and self._target:
            contour = modify.move_vertex(contour, self._grab, self._target)
            self.outline([contour])
        pts, count = contour.points, len(contour.points)
        for i, p in enumerate(pts if count <= 1500 else []):
            x, y = view.to_screen(p)
            size, fill = (5, theme.ACCENT) if i == active else (3, "white")
            view.create_rectangle(
                x - size, y - size, x + size, y + size, fill=fill,
                outline=theme.ACCENT, tags=dims.TAG,
            )  # fmt: skip
        if active is not None and active < count:
            for k in (active - 1, active + 1):
                if contour.closed or 0 <= k < count:
                    dims.dimension(view, pts[active], pts[k % count], 18)


class BendTool(Tool):
    """Transforma um lado reto em curva."""

    name, label, icon, shortcut = "bend", "Curvar lado", "bend", "D"
    hint = (
        "Puxe um lado para curvar. Ou clique no lado, digite a altura da curva e tecle "
        "Enter (negativo: para dentro; 0: reto)."
    )
    entry_label = "Altura da curva (mm)"

    def __init__(self, editor) -> None:
        """Inicializa sem lado.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self._side: Optional[Tuple[int, Tuple[int, int]]] = None
        self._height: Optional[float] = None
        self._chosen = False

    def _find(self, ev: "MouseEvent") -> None:
        """Encontra o lado sob o mouse."""
        self._side = None
        index = self.view.index.nearest_contour(ev.p, 10 / self.view.scale_px)
        if index is not None:
            side = curves.side_at(self.view.contours[index], ev.p)
            self._side = (index, side) if side else None

    def hover(self, ev: "MouseEvent") -> None:
        """Destaca o lado, se nenhum foi escolhido com um clique."""
        if not self._chosen:
            self._find(ev)

    def press(self, ev: "MouseEvent") -> None:
        """Escolhe o lado."""
        self._find(ev)
        self._height, self._chosen = None, self._side is not None

    def drag(self, ev: "MouseEvent") -> None:
        """Calcula a curva que segue o mouse."""
        if self._side:
            index, side = self._side
            height = curves.bulge_of(self.view.contours[index], side, ev.p)
            step = self.view.snap_grid() if self.view.snap_on else 0
            self._height = round(height / step) * step if step else height

    def release(self, ev: "MouseEvent", moved: bool) -> None:
        """Aplica a curva."""
        if moved and self._height is not None:
            self._apply(self._height)
        self._height = None

    def _apply(self, height: float) -> None:
        """Troca o lado pela curva e o mantém escolhido."""
        if self._side:
            index, side = self._side
            new, side = curves.bend(self.view.contours[index], side, height)
            self.ed.replace_at(index, [new])
            self._side = (index, side)

    def typed(self, text: str) -> None:
        """Usa a altura digitada.

        Args:
            text (str): Altura em mm.
        """
        if not self._side or not self._chosen:
            raise ValueError("Clique primeiro no lado que vai virar curva.")
        self._apply(number(text))

    def cancel(self) -> bool:
        """Solta o lado.

        Returns:
            bool: True se havia um escolhido.
        """
        busy, self._chosen = self._chosen, False
        self._side = self._height = None
        return busy

    def overlay(self) -> None:
        """Destaca o lado e mostra a curva com a altura."""
        if not self._side or self._side[0] >= len(self.view.contours):
            self._side, self._chosen = None, False
            return
        index, side = self._side
        contour = self.view.contours[index]
        if max(side) >= len(contour.points):
            self._side, self._chosen = None, False  # O desenho mudou.
            return
        if self._height is not None:
            contour, side = curves.bend(contour, side, self._height)
            self.outline([contour])
        line = curves.side_points(contour, side)
        self.view.create_line(
            *self.view.flat(line, False), fill=theme.ACCENT, width=4, tags=dims.TAG
        )
        if self._height is not None:
            x, y = self.view.to_screen(line[len(line) // 2])
            text = "Altura %s mm" % dims.fmt(self._height)
            dims.label(self.view, x + 16, y - 18, text, theme.ACCENT, "w")


class TrimTool(Tool):
    """Remove o trecho entre dois cruzamentos."""

    name, label, icon, shortcut = "trim", "Aparar", "trim", "X"
    hint = "Passe sobre o trecho (fica vermelho) e clique para remover."

    def __init__(self, editor) -> None:
        """Inicializa sem trecho.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self._span: List[Point] = []
        self._plan: Optional[Tuple[int, List[Contour]]] = None

    def hover(self, ev: "MouseEvent") -> None:
        """Encontra o trecho sob o mouse."""
        self._span, self._plan = [], None
        index = self.view.index.nearest_contour(ev.p, 10 / self.view.scale_px)
        if index is not None:
            self._span, kept = modify.trim_span(self.view.contours, index, ev.p)
            self._plan = (index, kept)

    def press(self, ev: "MouseEvent") -> None:
        """Remove o trecho."""
        self.hover(ev)
        if self._plan:
            index, kept = self._plan
            self._span, self._plan = [], None
            self.ed.replace_at(index, kept)

    def overlay(self) -> None:
        """Destaca o trecho que sairá."""
        if len(self._span) > 1:
            self.view.create_line(
                *self.view.flat(self._span, False), fill=theme.DANGER, width=4,
                tags=dims.TAG,
            )  # fmt: skip


class FilletTool(Tool):
    """Arredonda cantos."""

    name, label, icon, shortcut = "fillet", "Arredondar", "fillet", "F"
    hint = "Escolha o raio na barra de baixo e clique nos cantos."

    def __init__(self, editor) -> None:
        """Inicializa sem canto.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self._corner: Optional[Tuple[int, int]] = None
        self._preview: Optional[Contour] = None

    def hover(self, ev: "MouseEvent") -> None:
        """Encontra o canto mais próximo e calcula o resultado."""
        self._corner = self._preview = None
        reach = 22 / self.view.scale_px
        best = reach
        for i, box in enumerate(self.view.index.boxes):
            if not box or not (
                box[0] - reach <= ev.p[0] <= box[2] + reach
                and box[1] - reach <= ev.p[1] <= box[3] + reach
            ):
                continue
            contour = self.view.contours[i]
            for k in corner_indices(contour):
                gap = distance(contour.points[k], ev.p)
                if gap < best:
                    best, self._corner = gap, (i, k)
        if self._corner:
            i, k = self._corner
            try:
                self._preview = modify.fillet(self.view.contours[i], k, self.ed.radius)
            except ValueError as exc:
                self.ed.say(str(exc))

    def press(self, ev: "MouseEvent") -> None:
        """Arredonda o canto."""
        self.hover(ev)
        if self._corner and self._preview:
            index, new = self._corner[0], self._preview
            self._corner = self._preview = None
            self.ed.replace_at(index, [new])

    def overlay(self) -> None:
        """Mostra o canto arredondado antes do clique."""
        if self._preview and self._corner:
            self.outline([self._preview])
            i, k = self._corner
            x, y = self.view.to_screen(self.view.contours[i].points[k])
            text = "R %s" % dims.fmt(self.ed.radius)
            dims.label(self.view, x + 14, y - 18, text, theme.ACCENT, "w")


class PanTool(Tool):
    """Arrasta a vista."""

    name, label, icon, shortcut = "pan", "Mover vista", "pan", "H"
    hint = "Arraste para mover a vista. O botão direito faz o mesmo em toda ferramenta."
    pointer = "fleur"
    _last: Optional[Tuple[float, float]] = None

    def press(self, ev: "MouseEvent") -> None:
        """Guarda a posição inicial."""
        self._last = (ev.x, ev.y)

    def drag(self, ev: "MouseEvent") -> None:
        """Desloca a vista."""
        if self._last:
            self.view.shift_view(ev.x - self._last[0], ev.y - self._last[1])
        self._last = (ev.x, ev.y)


TOOLS = (SelectTool, NodeTool, SheetCutTool, PencilTool) + DRAW_TOOLS + (BendTool, TrimTool, FilletTool, MeasureTool, PanTool)  # fmt: skip
