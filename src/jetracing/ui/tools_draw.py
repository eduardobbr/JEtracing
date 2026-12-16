"""Ferramentas de desenho: linha, retângulo, círculo, arco, polígono, texto."""

import math
from typing import TYPE_CHECKING, List, Optional, Tuple

from ..core import edit
from ..core.curves import smooth_curve
from ..core.geometry import Contour, Point, bounds, distance, make_contour
from ..core.snap import SNAP_PX, Snap
from . import dims, theme
from .dialogs import number
from .tools import PointTool

if TYPE_CHECKING:  # pragma: no cover
    from .editor import Editor
    from .viewer import MouseEvent


class LineTool(PointTool):
    """Linhas encadeadas; fecha ao voltar ao início."""

    name, label, icon, shortcut = "line", "Linha", "line", "L"
    hint = (
        "Clique os pontos. Feche no primeiro ponto ou termine com Enter/duplo "
        "clique. Shift: 45°. Backspace: volta um ponto."
    )
    entry_label = "Comprimento, 100<45, @dx;dy ou x;y"
    needed = 10**9

    def build(self, points: List[Point], closed: bool) -> Optional[Contour]:
        """Contorno que passa pelos pontos clicados.

        Args:
            points (List[Point]): Pontos.
            closed (bool): Se volta ao início.

        Returns:
            Optional[Contour]: Figura.
        """
        return make_contour(points, closed)

    def _resolve(self, ev: "MouseEvent") -> Point:
        """Além do imã comum, atrai para o início, o que fecha a peça."""
        p = super()._resolve(ev)
        reach = SNAP_PX / self.view.scale_px
        if len(self.points) > 2 and distance(ev.p, self.points[0]) <= reach:
            self.view.snap = Snap(self.points[0], "fechar")
            return self.points[0]
        return p

    def add_point(self, p: Point) -> None:
        """Acrescenta um ponto; no ponto inicial, fecha a peça.

        Args:
            p (Point): Ponto em mm.
        """
        if len(self.points) > 2 and distance(p, self.points[0]) < 1e-6:
            contour = self.build(self.points, True)
            self.points = []
            if contour:
                self.ed.add([contour])
            return
        super().add_point(p)

    def finish(self) -> None:
        """Conclui como linha aberta."""
        points, self.points = self.points, []
        contour = self.build(points, False) if len(points) > 1 else None
        if contour:
            self.ed.add([contour])

    def double(self, ev: "MouseEvent") -> bool:
        """Duplo clique conclui a linha."""
        busy = bool(self.points)
        self.finish()
        return busy

    def parse_next(self, text: str) -> Point:
        """Aceita também comprimento e ângulo: ``100<45``.

        Args:
            text (str): Texto digitado.

        Returns:
            Point: Ponto em mm.
        """
        if "<" in text:
            size, angle = (number(v) for v in text.split("<", 1))
            a = self.points[-1]
            turn = math.radians(angle)
            return a[0] + size * math.cos(turn), a[1] + size * math.sin(turn)
        return super().parse_next(text)

    def overlay(self) -> None:
        """Mostra os trechos, o comprimento e o ângulo do trecho atual."""
        if not self.points:
            super().overlay()
            return
        view, points = self.view, self.points + [self.cursor]
        view.create_line(*view.flat(points, False), fill=theme.ACCENT, width=2,
                         tags=dims.TAG)  # fmt: skip
        for a, b in zip(self.points, self.points[1:]):
            dims.dimension(view, a, b, 18, min_px=40)
        for p in self.points:
            x, y = view.to_screen(p)
            view.create_rectangle(
                x - 3, y - 3, x + 3, y + 3, fill="white", outline=theme.ACCENT,
                tags=dims.TAG,
            )  # fmt: skip
        a, b = points[-2:]
        if distance(a, b) > 1e-9:
            x, y = view.to_screen(b)
            text = "%s mm  ∠ %s°" % (
                dims.fmt(distance(a, b)), dims.fmt(dims.angle_of(a, b), 1),
            )  # fmt: skip
            dims.label(view, x + 16, y + 30, text, theme.ACCENT, "w")


class CurveTool(LineTool):
    """Curva livre que passa pelos pontos clicados."""

    name, label, icon, shortcut = "curve", "Curva livre", "curve", "U"
    hint = (
        "Clique os pontos por onde a curva passa. Feche no primeiro ponto ou termine "
        "com Enter/duplo clique. Backspace: volta um ponto."
    )

    def build(self, points: List[Point], closed: bool) -> Optional[Contour]:
        """Curva suave pelos pontos."""
        return smooth_curve(points, closed)

    def overlay(self) -> None:
        """Mostra a curva como ela vai ficar."""
        if not self.points:
            super().overlay()
            return
        closing = len(self.points) > 2 and self.cursor == self.points[0]
        shape = self.build(self.points + [self.cursor], closing)
        if shape:
            self.outline([shape])
            box = bounds([shape])
            if box and len(self.points) > 1:
                dims.box_dimensions(self.view, box)
        for p in self.points:
            x, y = self.view.to_screen(p)
            self.view.create_oval(
                x - 4, y - 4, x + 4, y + 4, fill="white", outline=theme.ACCENT,
                tags=dims.TAG,
            )  # fmt: skip


class RectTool(PointTool):
    """Retângulo por dois cantos."""

    name, label, icon, shortcut = "rect", "Retângulo", "rect", "R"
    hint = (
        "Arraste ou clique dois cantos. Shift: quadrado. Digite 100;50 para o tamanho."
    )
    entry_label = "Largura;altura"

    def constrain(self, a: Point, b: Point) -> Point:
        """Com Shift, faz um quadrado.

        Args:
            a (Point): Primeiro canto.
            b (Point): Canto desejado.

        Returns:
            Point: Canto do quadrado.
        """
        size = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        return (
            a[0] + math.copysign(size, b[0] - a[0]),
            a[1] + math.copysign(size, b[1] - a[1]),
        )

    def shape(self, points: List[Point]) -> Optional[Contour]:
        """Retângulo entre os cantos."""
        return edit.rectangle(points[0], points[1])

    def parse_next(self, text: str) -> Point:
        """Interpreta ``largura;altura`` no sentido em que o mouse está.

        Args:
            text (str): Texto digitado; um só número faz um quadrado.

        Returns:
            Point: Canto oposto.
        """
        if text.startswith("@"):
            return super().parse_next(text)
        values = [number(v) for v in text.split(";")]
        if len(values) > 2 or min(values) <= 0:
            raise ValueError("Use largura;altura, por exemplo 100;50.")
        a, c = self.points[0], self.cursor
        return (
            a[0] + (values[0] if c[0] >= a[0] else -values[0]),
            a[1] + (values[-1] if c[1] >= a[1] else -values[-1]),
        )

    def measures(self, points: List[Point]) -> None:
        """Cotas de largura e altura."""
        (x0, y0), (x1, y1) = points
        dims.box_dimensions(
            self.view, (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        )


class CircleTool(PointTool):
    """Círculo por centro e raio."""

    name, label, icon, shortcut = "circle", "Círculo", "circle", "C"
    hint = "Clique o centro e depois a borda. Digite o raio, ou d100 para o diâmetro."
    entry_label = "Raio ou d + diâmetro"

    def shape(self, points: List[Point]) -> Optional[Contour]:
        """Círculo pelo centro e um ponto da borda."""
        return edit.circle(points[0], distance(points[0], points[1]))

    def parse_next(self, text: str) -> Point:
        """Interpreta raio ou diâmetro.

        Args:
            text (str): ``50`` ou ``d100``.

        Returns:
            Point: Ponto da borda.
        """
        low = text.lower()
        size = number(low[1:]) / 2 if low.startswith("d") else number(low)
        if size <= 0:
            raise ValueError("O raio deve ser maior que zero.")
        return self.points[0][0] + size, self.points[0][1]

    def measures(self, points: List[Point]) -> None:
        """Cota do raio e do diâmetro."""
        size = distance(points[0], points[1])
        text = "R %s  (Ø %s)" % (dims.fmt(size), dims.fmt(2 * size))
        dims.dimension(self.view, points[0], points[1], 0, text, min_px=6)


class ArcTool(PointTool):
    """Arco por início, fim e curvatura."""

    name, label, icon, shortcut = "arc", "Arco", "arc", "A"
    hint = "Clique o início, o fim e por onde o arco passa."
    entry_label = "Comprimento, @dx;dy ou x;y"
    needed = 3

    def shape(self, points: List[Point]) -> Optional[Contour]:
        """Arco; pontos alinhados viram uma linha reta."""
        a, b, through = points
        return edit.arc_through(a, through, b) or make_contour([a, b], False)

    def measures(self, points: List[Point]) -> None:
        """Cota da corda e do raio."""
        if len(points) == 2:
            self.outline([Contour(points, False)], theme.TAN)
        dims.dimension(self.view, points[0], points[1], 18)
        if len(points) == 3:
            radius = _radius(points)
            if radius:
                x, y = self.view.to_screen(points[2])
                text = "R %s" % dims.fmt(radius)
                dims.label(self.view, x + 16, y + 26, text, theme.DIMENSION, "w")


class PolygonTool(PointTool):
    """Polígono regular por centro e vértice."""

    name, label, icon, shortcut = "polygon", "Polígono", "polygon", "P"
    hint = "Clique o centro e um vértice. Escolha os lados na barra de baixo."
    entry_label = "Raio"

    def shape(self, points: List[Point]) -> Optional[Contour]:
        """Polígono com o número de lados da barra."""
        return edit.polygon(points[0], points[1], self.ed.sides)

    def measures(self, points: List[Point]) -> None:
        """Cota do raio e do lado."""
        size = distance(points[0], points[1])
        dims.dimension(
            self.view, points[0], points[1], 0, "R %s" % dims.fmt(size), min_px=6
        )
        ring = self.shape(points)
        if ring:
            dims.dimension(self.view, ring.points[1], ring.points[0], 18)


class TextTool(PointTool):
    """Texto convertido em contornos de corte."""

    name, label, icon, shortcut = "text", "Texto", "text", "T"
    hint = "Clique onde o texto começa."
    entry_label = "Posição x;y"
    needed = 1

    def add_point(self, p: Point) -> None:
        """Abre a janela de texto na posição clicada.

        Args:
            p (Point): Início da linha de base.
        """
        # Reason: a janela fecha o clique atual; aguardar evita arraste preso.
        self.ed.app.root.after_idle(lambda: self.ed.ask_text(p))


class MeasureTool(PointTool):
    """Mede entre dois pontos sem alterar o desenho."""

    name, label, icon, shortcut = "measure", "Medir", "measure", "M"
    hint = "Clique dois pontos para medir. A medida fica na tela até o próximo clique."

    def __init__(self, editor: "Editor") -> None:
        """Inicializa sem medida.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self.last: Optional[Tuple[Point, Point]] = None

    def add_point(self, p: Point) -> None:
        """Guarda o ponto; o segundo conclui a medida.

        Args:
            p (Point): Ponto em mm.
        """
        if self.points:
            self.last, self.points = (self.points[0], p), []
        else:
            self.last, self.points = None, [p]

    def cancel(self) -> bool:
        """Limpa a medida.

        Returns:
            bool: True se havia medida.
        """
        busy = bool(self.points or self.last)
        self.points, self.last = [], None
        return busy

    def overlay(self) -> None:
        """Mostra distância, diferenças em X e Y e ângulo."""
        pair = (self.points[0], self.cursor) if self.points else self.last
        if not pair or distance(*pair) < 1e-9:
            return
        a, b = pair
        dims.dimension(self.view, a, b, 0, min_px=1)
        x, y = self.view.to_screen(b)
        text = "ΔX %s   ΔY %s   ∠ %s°" % (
            dims.fmt(abs(b[0] - a[0])), dims.fmt(abs(b[1] - a[1])),
            dims.fmt(dims.angle_of(a, b), 1),
        )  # fmt: skip
        dims.label(self.view, x + 16, y + 30, text, theme.MUTED, "w")


def _radius(points: List[Point]) -> Optional[float]:
    """Raio do círculo que passa por três pontos."""
    a, b, c = points
    area = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2
    if area < 1e-9:
        return None
    return distance(a, b) * distance(b, c) * distance(a, c) / (4 * area)


DRAW_TOOLS = (LineTool, CurveTool, RectTool, CircleTool, ArcTool, PolygonTool, TextTool)
