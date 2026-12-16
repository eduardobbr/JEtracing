"""Lápis: desenho à mão livre."""

from typing import TYPE_CHECKING, List

from ..core.freehand import freehand
from ..core.geometry import Point, distance
from . import dims, theme
from .tools import Tool

if TYPE_CHECKING:  # pragma: no cover
    from .viewer import MouseEvent


class PencilTool(Tool):
    """Desenha enquanto o mouse é arrastado."""

    name, label, icon, shortcut = "pencil", "Lápis", "pencil", "B"
    hint = (
        "Segure o botão e desenhe à vontade. Ao soltar, o traço fecha sozinho e vira "
        "uma peça; de borda a borda, divide a placa."
    )
    pointer = "pencil"

    def press(self, ev: "MouseEvent") -> None:
        """Começa o traço."""
        self.points: List[Point] = [ev.p]

    def drag(self, ev: "MouseEvent") -> None:
        """Acrescenta a posição do mouse."""
        if self.points and distance(self.points[-1], ev.p) * self.view.scale_px >= 2:
            self.points.append(ev.p)

    def release(self, ev: "MouseEvent", moved: bool) -> None:
        """Suaviza o traço e cria a peça."""
        points, self.points = self.points, []
        shape = freehand(points, 1.5 / self.view.scale_px, self.view.block)
        if shape:
            self.ed.add([shape])
        else:
            self.ed.say("Segure o botão do mouse e arraste para desenhar.")

    def cancel(self) -> bool:
        """Descarta o traço.

        Returns:
            bool: True se havia um.
        """
        busy, self.points = bool(self.points), []
        return busy

    def overlay(self) -> None:
        """Mostra o traço, ou as medidas da peça recém-criada."""
        if len(self.points) > 1:
            self.view.create_line(
                *self.view.flat(self.points, False), fill=theme.ACCENT, width=2,
                tags=dims.TAG,
            )  # fmt: skip
        elif not self.points:
            self.ed.tools["select"].measure_selection()
