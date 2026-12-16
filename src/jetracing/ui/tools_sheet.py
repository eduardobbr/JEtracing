"""Ferramenta que divide a placa de borda a borda."""

from typing import TYPE_CHECKING, List, Optional

from ..core.block import Box, rectangle_box
from ..core.geometry import Contour, Point
from ..core.sheet import across
from . import dims
from .dialogs import number
from .tools import PointTool

if TYPE_CHECKING:  # pragma: no cover
    from .viewer import MouseEvent


class SheetCutTool(PointTool):
    """Corte reto que atravessa a placa inteira."""

    name, label, icon, shortcut = "sheetcut", "Cortar placa", "sheetcut", "K"
    hint = (
        "Clique dois pontos: o corte vai de borda a borda. Ou digite 100 (a 100 mm da "
        "esquerda) ou h50 (a 50 mm de baixo) e tecle Enter."
    )
    entry_label = "100 ou h50 (mm da borda)"

    def _sheet(self, p: Optional[Point]) -> Optional[Box]:
        """Placa atual; sem ela, usa o maior retângulo, ou o que contém o ponto."""
        if self.view.block:
            return self.view.block
        best, chosen = 0.0, None
        for i, contour in enumerate(self.view.contours):
            box = rectangle_box(contour)
            if not box:
                continue
            inside = p is None or (
                box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]
            )
            size = (box[2] - box[0]) * (box[3] - box[1])
            if inside and size > best:
                best, chosen = size, i
        if chosen is None:
            return None
        self.ed.app.use_as_block(chosen)
        return self.view.block

    def press(self, ev: "MouseEvent") -> None:
        """Marca um ponto do corte; o primeiro escolhe a placa."""
        if not self._sheet(ev.p):
            self.ed.say("Clique dentro da placa, ou use o botão Placa de isopor...")
            return
        super().press(ev)

    def shape(self, points: List[Point]) -> Optional[Contour]:
        """Corte de borda a borda; quase reto vira reto."""
        a, b = points
        dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
        if dx < 0.05 * dy:
            b = (a[0], b[1])
        elif dy < 0.05 * dx:
            b = (b[0], a[1])
        return across(self.view.block, a, b) if self.view.block else None

    def typed(self, text: str) -> None:
        """Cria um corte reto pela distância até a borda.

        Args:
            text (str): ``100`` ou ``v100`` na vertical, ``h50`` na horizontal.
        """
        text = text.strip().lower()
        flat = text.startswith("h")
        value = number(text.lstrip("vh"))
        box = self._sheet(None)
        if not box:
            raise ValueError("Coloque primeiro a placa, no botão Placa de isopor...")
        size = box[3] - box[1] if flat else box[2] - box[0]
        if not 0 < value < size:
            raise ValueError("A distância deve ficar entre 0 e %s mm." % dims.fmt(size))
        if flat:
            y = box[1] + value
            cut = Contour([(box[0], y), (box[2], y)], False)
        else:
            x = box[0] + value
            cut = Contour([(x, box[1]), (x, box[3])], False)
        self.points = []
        self.ed.add([cut])

    def measures(self, points: List[Point]) -> None:
        """Cotas das pontas do corte até o canto da placa."""
        cut, box = self.shape(points), self.view.block
        if not cut or not box:
            return
        for x, y in cut.points:
            if min(abs(y - box[1]), abs(y - box[3])) < 1e-6:
                dims.dimension(self.view, (box[0], y), (x, y), 0, min_px=20)
                dims.dimension(self.view, (x, y), (box[2], y), 0, min_px=20)
            else:
                dims.dimension(self.view, (x, box[1]), (x, y), 0, min_px=20)
                dims.dimension(self.view, (x, y), (x, box[3]), 0, min_px=20)
