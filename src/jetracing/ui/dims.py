"""Desenho de cotas sobre a área de trabalho."""

import math
import tkinter as tk
from typing import Optional, Tuple

from ..core.geometry import Point, distance
from . import theme

TAG = "overlay"
FONT = ("Helvetica", 11)


def fmt(value: float, places: int = 2) -> str:
    """Formata uma medida sem zeros sobrando e com vírgula.

    Args:
        value (float): Valor.
        places (int): Casas decimais.

    Returns:
        str: Texto, como ``12,5``.
    """
    text = ("%.*f" % (places, value)).rstrip("0").rstrip(".")
    return ("0" if text in ("-0", "") else text).replace(".", ",")


def label(canvas, x: float, y: float, text: str, color: str, anchor=tk.CENTER) -> None:
    """Escreve um texto com fundo branco.

    Args:
        canvas (Viewer): Área de desenho.
        x (float): Pixel X.
        y (float): Pixel Y.
        text (str): Texto.
        color (str): Cor.
        anchor (str): Âncora do Tk.
    """
    item = canvas.create_text(
        x, y, text=text, fill=color, font=FONT, anchor=anchor, tags=TAG
    )
    x0, y0, x1, y1 = canvas.bbox(item)
    back = canvas.create_rectangle(
        x0 - 3, y0 - 1, x1 + 3, y1 + 1, fill="#ffffff", outline=color, tags=TAG
    )
    canvas.tag_raise(item, back)


def dimension(
    canvas,
    a: Point,
    b: Point,
    offset: float = 0.0,
    text: Optional[str] = None,
    color: str = theme.DIMENSION,
    min_px: float = 22.0,
) -> None:
    """Desenha uma cota entre dois pontos do desenho.

    Args:
        canvas (Viewer): Área de desenho.
        a (Point): Início em mm.
        b (Point): Fim em mm.
        offset (float): Afastamento em pixels; positivo é à esquerda de a-b.
        text (Optional[str]): Texto; o padrão é a distância.
        color (str): Cor.
        min_px (float): Tamanho mínimo na tela para mostrar.
    """
    pa, pb = canvas.to_screen(a), canvas.to_screen(b)
    size = distance(pa, pb)
    if size < min_px:
        return
    ux, uy = (pb[0] - pa[0]) / size, (pb[1] - pa[1]) / size
    nx, ny = uy * offset, -ux * offset
    qa, qb = (pa[0] + nx, pa[1] + ny), (pb[0] + nx, pb[1] + ny)
    if abs(offset) > 1:
        grow = 1 + 5 / abs(offset)
        for p in (pa, pb):
            canvas.create_line(
                p[0] + nx * 0.2, p[1] + ny * 0.2, p[0] + nx * grow, p[1] + ny * grow,
                fill=color, tags=TAG,
            )  # fmt: skip
    canvas.create_line(
        *qa, *qb, fill=color, arrow=tk.BOTH, arrowshape=(8, 9, 3), tags=TAG
    )
    text = fmt(distance(a, b)) if text is None else text
    x, y = (qa[0] + qb[0]) / 2, (qa[1] + qb[1]) / 2
    if size * abs(ux) + 8 < 7 * len(text) and abs(uy) < 0.5:
        y += -16 if offset >= 0 else 16  # Texto maior que a cota: sai da linha.
    label(canvas, x, y, text, color)


def box_dimensions(canvas, box: Tuple[float, float, float, float]) -> None:
    """Cotas de largura (embaixo) e altura (à direita) de uma caixa.

    Args:
        canvas (Viewer): Área de desenho.
        box (tuple): Caixa em mm.
    """
    x0, y0, x1, y1 = box
    if x1 - x0 > 1e-6:
        dimension(canvas, (x0, y0), (x1, y0), -24, min_px=8)
    if y1 - y0 > 1e-6:
        dimension(canvas, (x1, y0), (x1, y1), -30, min_px=8)


def angle_of(a: Point, b: Point) -> float:
    """Ângulo de a até b.

    Args:
        a (Point): Início.
        b (Point): Fim.

    Returns:
        float: Graus entre 0 e 360.
    """
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360
