"""Base das ferramentas do mouse."""

import math
from typing import TYPE_CHECKING, List, Optional

from ..core import edit
from ..core.geometry import Contour, Point, distance
from . import dims, theme

if TYPE_CHECKING:  # pragma: no cover
    from .editor import Editor
    from .viewer import MouseEvent


class Tool:
    """Base das ferramentas; cada evento do mouse chega a um método."""

    name = ""
    label = ""
    icon = ""
    shortcut = ""
    hint = ""
    entry_label = ""
    pointer = "crosshair"

    def __init__(self, editor: "Editor") -> None:
        """Liga a ferramenta ao editor.

        Args:
            editor (Editor): Editor do desenho.
        """
        self.ed = editor
        self.view = editor.app.viewer
        self.points: List[Point] = []

    def press(self, ev: "MouseEvent") -> None:
        """Botão pressionado."""

    def drag(self, ev: "MouseEvent") -> None:
        """Mouse arrastado com o botão pressionado."""

    def release(self, ev: "MouseEvent", moved: bool) -> None:
        """Botão solto."""

    def hover(self, ev: "MouseEvent") -> None:
        """Mouse movido sem botão."""

    def double(self, ev: "MouseEvent") -> bool:
        """Duplo clique.

        Returns:
            bool: True se foi usado; senão, vale como um clique comum.
        """
        return False

    def overlay(self) -> None:
        """Desenha a pré-visualização e as cotas."""

    def finish(self) -> None:
        """Conclui com Enter."""

    def backspace(self) -> bool:
        """Desfaz um passo da figura.

        Returns:
            bool: True se havia algo a desfazer.
        """
        return False

    def cancel(self) -> bool:
        """Abandona a ação em andamento.

        Returns:
            bool: True se havia algo em andamento.
        """
        return False

    def typed(self, text: str) -> None:
        """Usa um valor digitado.

        Args:
            text (str): Texto do campo de medidas.

        Raises:
            ValueError: Se a ferramenta não aceitar o valor.
        """
        raise ValueError("Escolha uma ferramenta de desenho primeiro.")

    def outline(self, contours: List[Contour], color: str = theme.ACCENT) -> None:
        """Desenha contornos provisórios.

        Args:
            contours (List[Contour]): Figuras.
            color (str): Cor.
        """
        for c in contours:
            self.view.create_line(
                *self.view.flat(c.points, c.closed), fill=color, width=2, tags=dims.TAG
            )


class PointTool(Tool):
    """Ferramenta que monta a figura com pontos clicados ou digitados."""

    needed = 2

    def __init__(self, editor: "Editor") -> None:
        """Inicializa sem pontos.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self.cursor: Point = (0.0, 0.0)
        self._fresh = False

    def _resolve(self, ev: "MouseEvent") -> Point:
        """Aplica imã e, com Shift, a restrição da ferramenta."""
        p = self.view.find_snap(ev, self.points)
        if ev.shift and self.points:
            p = self.constrain(self.points[-1], p)
            self.view.snap = None
        return p

    def constrain(self, a: Point, b: Point) -> Point:
        """Com Shift, prende a direção a múltiplos de 45 graus.

        Args:
            a (Point): Ponto anterior.
            b (Point): Ponto desejado.

        Returns:
            Point: Ponto restrito.
        """
        turn = round(math.atan2(b[1] - a[1], b[0] - a[0]) / (math.pi / 4))
        ux, uy = math.cos(turn * math.pi / 4), math.sin(turn * math.pi / 4)
        size = (b[0] - a[0]) * ux + (b[1] - a[1]) * uy
        return a[0] + ux * size, a[1] + uy * size

    def press(self, ev: "MouseEvent") -> None:
        """Clique acrescenta um ponto."""
        self.cursor = self._resolve(ev)
        self._fresh = not self.points
        self.add_point(self.cursor)

    def drag(self, ev: "MouseEvent") -> None:
        """Arrastar também desenha."""
        self.cursor = self._resolve(ev)

    def release(self, ev: "MouseEvent", moved: bool) -> None:
        """Quem arrastou define o segundo ponto ao soltar."""
        if moved and self._fresh and len(self.points) == 1:
            self.cursor = self._resolve(ev)
            self.add_point(self.cursor)

    def hover(self, ev: "MouseEvent") -> None:
        """Atualiza a pré-visualização."""
        self.cursor = self._resolve(ev)

    def add_point(self, p: Point) -> None:
        """Acrescenta um ponto e conclui a figura quando completa.

        Args:
            p (Point): Ponto em mm.
        """
        if self.points and distance(p, self.points[-1]) < 1e-6:
            return
        self.points.append(p)
        if len(self.points) >= self.needed:
            shape = self.shape(self.points)
            self.points = []
            if shape:
                self.ed.add([shape])
            else:
                self.ed.say("A figura ficou sem tamanho. Tente de novo.")
        self.view.overlay()

    def shape(self, points: List[Point]) -> Optional[Contour]:
        """Figura definida pelos pontos.

        Args:
            points (List[Point]): Pontos clicados.

        Returns:
            Optional[Contour]: Figura, ou None se for degenerada.
        """
        raise NotImplementedError

    def backspace(self) -> bool:
        """Remove o último ponto.

        Returns:
            bool: True se havia pontos.
        """
        if not self.points:
            return False
        self.points.pop()
        return True

    def cancel(self) -> bool:
        """Descarta os pontos.

        Returns:
            bool: True se havia pontos.
        """
        busy, self.points = bool(self.points), []
        return busy

    def typed(self, text: str) -> None:
        """Interpreta o valor digitado como próximo ponto.

        Args:
            text (str): Texto.
        """
        text = text.strip()
        if self.points:
            self.add_point(self.parse_next(text))
        else:
            self.add_point(edit.parse_point(text, None, self.cursor))

    def parse_next(self, text: str) -> Point:
        """Ponto digitado depois do primeiro.

        Args:
            text (str): ``x;y``, ``@dx;dy`` ou comprimento.

        Returns:
            Point: Ponto em mm.
        """
        return edit.parse_point(text, self.points[-1], self.cursor)

    def overlay(self) -> None:
        """Mostra a figura provisória com suas cotas."""
        if not self.points:
            # Reason: a figura recém-desenhada continua mostrando as medidas.
            self.ed.tools["select"].measure_selection()
            return
        if distance(self.points[-1], self.cursor) < 1e-9:
            return
        points = self.points + [self.cursor]
        if len(points) == self.needed:
            shape = self.shape(points)
            if shape:
                self.outline([shape])
        self.measures(points)

    def measures(self, points: List[Point]) -> None:
        """Cotas da figura provisória.

        Args:
            points (List[Point]): Pontos mais a posição do mouse.
        """
