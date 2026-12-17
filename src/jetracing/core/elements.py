"""Peças de obra que não são perfis de moldura: colunas, arcos e painéis."""

import math
from typing import List

from .geometry import Contour, Point
from .moulding import arc, closed_shape, profile

FLUTES = 20  # Canaletas na volta inteira da coluna.
_DEPTH = 0.07  # Fundura das canaletas, em parte do raio.


def column(w: float, h: float, e: float) -> Contour:
    """Coluna redonda inteira."""
    return closed_shape(arc((w / 2, h / 2), w / 2, h / 2, 0, 360))


def half_column(w: float, h: float, e: float) -> Contour:
    """Meia coluna, com as costas retas embaixo."""
    return closed_shape(arc((w / 2, 0), w / 2, h, 0, 180))


def quarter_column(w: float, h: float, e: float) -> Contour:
    """Quarto de coluna, para cantos."""
    return closed_shape([(0.0, 0.0)] + arc((0, 0), w, h, 0, 90))


def _flutes(cx: float, cy: float, rx: float, ry: float, count: int) -> List[Point]:
    """Volta com canaletas, anti-horária a partir da direita."""
    points = []
    per = 12
    for i in range(count * per + 1):
        turn = 2 * math.pi / FLUTES * i / per
        k = 1 - _DEPTH * math.sin(math.pi * (i % per) / per)
        points.append((cx + rx * k * math.cos(turn), cy + ry * k * math.sin(turn)))
    return points


def fluted_column(w: float, h: float, e: float) -> Contour:
    """Coluna redonda com canaletas."""
    return closed_shape(_flutes(w / 2, h / 2, w / 2, h / 2, FLUTES))


def fluted_half(w: float, h: float, e: float) -> Contour:
    """Meia coluna com canaletas."""
    return closed_shape(_flutes(w / 2, 0, w / 2, h, FLUTES // 2))


def sleeve(w: float, h: float, e: float) -> Contour:
    """Metade de uma capa para coluna redonda; serve também de arco redondo."""
    inner = arc((w / 2, 0), w / 2 - e, h - e, 180, -180)
    return closed_shape(arc((w / 2, 0), w / 2, h, 0, 180) + inner)


def fluted_sleeve(w: float, h: float, e: float) -> Contour:
    """Metade de uma capa de coluna com canaletas por fora."""
    # Reason: a espessura pedida é a do fundo da canaleta, o ponto mais fino.
    rx, ry = w / 2 * (1 - _DEPTH) - e, h * (1 - _DEPTH) - e
    inner = arc((w / 2, 0), rx, ry, 180, -180)
    return closed_shape(_flutes(w / 2, 0, w / 2, h, FLUTES // 2) + inner)


def square_column(w: float, h: float, e: float) -> Contour:
    """Coluna quadrada com os cantos chanfrados."""
    return closed_shape(
        [(e, 0), (w - e, 0), (w, e), (w, h - e)]
        + [(w - e, h), (e, h), (0, h - e), (0, e)]
    )


def pilaster(w: float, h: float, e: float) -> Contour:
    """Pilastra com canaletas na frente e costas retas embaixo."""
    recipe = "L2,0 L0,1 B-1,1.5 L0,.6 B-1,1.5 L0,.6 B-1,1.5 L0,.6 B-1,1.5 L0,1"
    return closed_shape([(w - y, x) for x, y in profile(recipe, h, w, e).points])


def channel(w: float, h: float, e: float) -> Contour:
    """Capa em U para pilar quadrado."""
    return closed_shape(
        [(0, 0), (e, 0), (e, h - e), (w - e, h - e), (w - e, 0), (w, 0), (w, h), (0, h)]
    )


def arch_with_legs(w: float, h: float, e: float) -> Contour:
    """Arco redondo com as laterais retas."""
    rise = min(w / 2, h * 0.6)
    base = h - rise
    outer = arc((w / 2, base), w / 2, rise, 0, 180)
    inner = arc((w / 2, base), w / 2 - e, rise - e, 180, -180)
    return closed_shape([(w, 0.0)] + outer + [(0, 0), (e, 0)] + inner + [(w - e, 0)])


def _pointed(w: float, h: float, left: float) -> List[Point]:
    """Linha de um arco gótico, da direita para a esquerda."""
    tall = h / (w * math.sin(math.pi / 3))
    right_side = arc((left, 0), w, w * tall, 0, 60)
    return right_side + arc((left + w, 0), w, w * tall, 120, 60)[1:]


def gothic_arch(w: float, h: float, e: float) -> Contour:
    """Arco com ponta."""
    inner = _pointed(w - 2 * e, h - 1.2 * e, e)
    return closed_shape(_pointed(w, h, 0.0) + inner[::-1])


def gable(w: float, h: float, e: float) -> Contour:
    """Frontão triangular."""
    return closed_shape([(0, 0), (w, 0), (w, e), (w / 2, h), (0, e)])


def round_gable(w: float, h: float, e: float) -> Contour:
    """Frontão curvo."""
    top = arc((w / 2, e), w / 2, h - e, 0, 180)
    return closed_shape([(0.0, 0.0), (w, 0.0)] + top)


def keystone(w: float, h: float, e: float) -> Contour:
    """Pedra-chave, mais estreita embaixo."""
    return closed_shape([(w * 0.18, 0), (w * 0.82, 0), (w, h), (0, h)])


def _teeth(w: float, count: int, gap: float, low: float, high: float) -> List[Point]:
    """Linha de dentes, da esquerda para a direita; ``gap`` é em dentes."""
    tooth = w / (count + gap * (count - 1))
    points: List[Point] = []
    for i in range(count):
        x = i * tooth * (1 + gap)
        points += [(x, low), (x, high), (x + tooth, high), (x + tooth, low)]
    return points


def dentils(w: float, h: float, e: float) -> Contour:
    """Faixa de dentículos, com a borda inteira em cima."""
    count = max(2, round(w / h))
    return closed_shape(_teeth(w, count, 0.7, h - e, 0.0) + [(w, h), (0.0, h)])


def slats(w: float, h: float, e: float) -> Contour:
    """Painel ripado visto de topo, com as costas embaixo."""
    count = max(2, round(w / (h * 1.6)))
    return closed_shape([(w, 0.0), (0.0, 0.0)] + _teeth(w, count, 0.7, e, h))


def waves(w: float, h: float, e: float) -> Contour:
    """Painel ondulado visto de topo, com as costas embaixo."""
    count = max(2, round(w / (h * 2.5)))
    steps = count * 48
    top = [
        (w * i / steps, e + (h - e) * (1 - math.cos(2 * math.pi * i / 48)) / 2)
        for i in range(steps + 1)
    ]
    return closed_shape([(w, 0.0), (0.0, 0.0)] + top)
