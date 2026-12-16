"""Perfis de sanca: vistos de lado, com a parede à esquerda e o teto em cima."""

import math
from typing import List

from .block import Box
from .edit import translated
from .geometry import Contour, Point, bounds, make_contour

MODELS = {
    "cove": "Cavada",
    "round": "Arredondada",
    "ogee": "Ondulada",
    "classic": "Clássica",
    "straight": "Reta",
    "led": "Com aba para LED",
}
SPACING = 6.0  # Vão entre as peças, em mm; cabe a ida e a volta do fio.
_STEPS = 48


def _quarter(a: Point, b: Point, hollow: bool) -> List[Point]:
    """Quarto de elipse de ``a`` até ``b``, para cima e para a direita."""
    w, h = b[0] - a[0], b[1] - a[1]
    turns = [math.pi / 2 * i / _STEPS for i in range(_STEPS + 1)]
    if hollow:
        return [(b[0] - w * math.cos(t), a[1] + h * math.sin(t)) for t in turns]
    return [(a[0] + w * math.sin(t), b[1] - h * math.cos(t)) for t in turns]


def cove_profile(model: str, width: float, height: float, edge: float) -> Contour:
    """Perfil fechado de uma sanca, com o canto inferior esquerdo em (0, 0).

    Args:
        model (str): Chave de ``MODELS``.
        width (float): Quanto avança no teto, em mm.
        height (float): Quanto desce na parede, em mm.
        edge (float): Espessura das bordas, em mm.

    Returns:
        Contour: Perfil.

    Raises:
        ValueError: Se as medidas não formarem uma sanca.
    """
    if model not in MODELS:
        raise ValueError("Modelo de sanca desconhecido.")
    if min(width, height, edge) <= 0:
        raise ValueError("As medidas devem ser maiores que zero.")
    limit = min(width, height) * 0.45
    if edge > limit:
        raise ValueError(
            "A borda é grossa demais para essa sanca. Use no máximo %d mm." % limit
            if limit >= 1
            else "A sanca é pequena demais para essa borda."
        )
    if model == "led":
        points = [(0.0, 0.0), (width, 0.0), (width, height), (width - edge, height)]
        points += [(width - edge, edge), (0.0, edge)]
        return Contour(points, True)
    a, b = (edge, 0.0), (width, height - edge)
    middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    if model == "cove":
        front = _quarter(a, b, True)
    elif model == "round":
        front = _quarter(a, b, False)
    elif model == "ogee":
        front = _quarter(a, middle, False) + _quarter(middle, b, True)
    elif model == "classic":
        step = min(b[0] - a[0], b[1] - a[1]) * 0.15
        low, high = (a[0] + step, a[1] + step), (b[0] - step, b[1] - step)
        front = [a, (a[0], low[1])] + _quarter(low, high, True)
        front += [(high[0], b[1]), b]
    else:
        front = [a, b]
    contour = make_contour(
        [(0.0, 0.0)] + front + [(width, height), (0.0, height)], True
    )
    if contour is None:
        raise ValueError("As medidas não formam uma sanca.")
    return contour


def place_copies(
    shape: Contour, count: int, area: Box, existing: List[Contour]
) -> List[Contour]:
    """Distribui cópias na placa, sem encostar no que já está desenhado.

    Args:
        shape (Contour): Peça.
        count (int): Quantas cópias.
        area (Box): Placa ou mesa.
        existing (List[Contour]): Desenho atual.

    Returns:
        List[Contour]: As cópias que couberam; podem ser menos que ``count``.
    """
    x0, y0, x1, y1 = bounds([shape]) or (0.0, 0.0, 0.0, 0.0)
    w, h = x1 - x0, y1 - y0
    busy = [box for box in (bounds([c]) for c in existing) if box]
    left, bottom = area[0] + SPACING, area[1] + SPACING
    result: List[Contour] = []
    y = bottom
    while y + h <= area[3] - SPACING + 1e-6 and len(result) < count:
        x = left
        while x + w <= area[2] - SPACING + 1e-6 and len(result) < count:
            hit = next(
                (
                    b
                    for b in busy
                    if x < b[2] + SPACING - 1e-6
                    and x + w > b[0] - SPACING + 1e-6
                    and y < b[3] + SPACING - 1e-6
                    and y + h > b[1] - SPACING + 1e-6
                ),
                None,
            )
            if hit:
                x = hit[2] + SPACING
                continue
            result.append(translated(shape, x - x0, y - y0))
            x += w + SPACING
        y += h + SPACING
    return result
