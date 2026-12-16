"""Placa de isopor colocada na mesa."""

from typing import List, Optional, Tuple

from .geometry import Contour, bounds, signed_area
from .nesting import build_tree

Box = Tuple[float, float, float, float]


def rectangle_box(contour: Contour) -> Optional[Box]:
    """Caixa de um contorno, se ele for um retângulo sem giro.

    Args:
        contour (Contour): Contorno.

    Returns:
        Optional[Box]: ``(min_x, min_y, max_x, max_y)``, ou None.
    """
    box = bounds([contour])
    if not box or not contour.closed:
        return None
    area = (box[2] - box[0]) * (box[3] - box[1])
    # Reason: só um retângulo preenche a própria caixa; aceita pontos a mais.
    return (
        box if area > 0 and abs(signed_area(contour.points)) > 0.9999 * area else None
    )


def find_block(contours: List[Contour]) -> Optional[int]:
    """Procura um retângulo que parece ser a placa: todo o desenho está nele.

    Args:
        contours (List[Contour]): Desenho.

    Returns:
        Optional[int]: Índice do retângulo, ou None.
    """
    roots = build_tree(contours)
    if len(roots) != 1 or not roots[0].children:
        return None
    if rectangle_box(roots[0].contour) is None:
        return None
    return next(i for i, c in enumerate(contours) if c is roots[0].contour)


def outside(contours: List[Contour], block: Box) -> int:
    """Conta as peças que passam da placa.

    Args:
        contours (List[Contour]): Peças.
        block (Box): Placa.

    Returns:
        int: Quantidade.
    """
    count = 0
    for contour in contours:
        box = bounds([contour])
        if box and (
            min(box[0] - block[0], box[1] - block[1]) < -0.01
            or max(box[2] - block[2], box[3] - block[3]) > 0.01
        ):
            count += 1
    return count
