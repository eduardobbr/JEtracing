"""Placa de isopor colocada na mesa."""

from typing import List, Optional, Tuple

from .geometry import Contour, bounds, signed_area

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
    best, chosen = 0.0, None
    for i, contour in enumerate(contours):
        box = rectangle_box(contour)
        size = (box[2] - box[0]) * (box[3] - box[1]) if box else 0.0
        if size > best:
            best, chosen = size, i
    if chosen is None or len(contours) < 2:
        return None
    x0, y0, x1, y1 = rectangle_box(contours[chosen]) or (0.0, 0.0, 0.0, 0.0)
    for i, contour in enumerate(contours):
        # Reason: uma linha que divide a placa pode passar um pouco da borda.
        inside = [x0 <= x <= x1 and y0 <= y <= y1 for x, y in contour.points]
        ends = contour.points[0], contour.points[-1]
        middle = ((ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2)
        through = x0 < middle[0] < x1 and y0 < middle[1] < y1
        if i != chosen and not (all(inside) or (not contour.closed and through)):
            return None
    return chosen


def outside(contours: List[Contour], block: Box) -> int:
    """Conta as peças fechadas que passam da placa.

    Args:
        contours (List[Contour]): Peças.
        block (Box): Placa.

    Returns:
        int: Quantidade.
    """
    count = 0
    for contour in contours:
        box = bounds([contour]) if contour.closed else None
        if box and (
            min(box[0] - block[0], box[1] - block[1]) < -0.01
            or max(box[2] - block[2], box[3] - block[3]) > 0.01
        ):
            count += 1
    return count
