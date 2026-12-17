"""Micro-pontes: desvios rápidos que pulam um pedaço do contorno.

O fio quente corta em todo lugar por onde passa, inclusive no desvio. Por isso
cada um deixa um ressalto na peça, para destacar ou lixar; ele não prende a
peça ao bloco como a ponte de uma fresa faria.
"""

from typing import Dict, List, Sequence, Tuple

import numpy as np

from .clearspace import is_free
from .geometry import Contour, Point, distance, point_in_polygon
from .planner import HOME, Move
from .router import segments_of
from .settings import JobSettings

_SAFE = 3.0  # Distância do desvio até as pontas do lado, em mm.


def add_tabs(
    moves: List[Move], contours: Sequence[Contour], settings: JobSettings
) -> List[Move]:
    """Troca trechos do contorno por desvios pela sobra.

    Args:
        moves (List[Move]): Trajeto.
        contours (Sequence[Contour]): Contornos fechados, com os furos.
        settings (JobSettings): Configurações.

    Returns:
        List[Move]: Trajeto com os desvios que couberam.
    """
    size, height, gap = settings.tab_length, settings.tab_height, settings.min_gap
    if height < 2.5 * gap:
        return moves
    points = [HOME] + [(m.x, m.y) for m in moves]
    lines = np.vstack(
        [segments_of(points, False)] + [segments_of(c.points, True) for c in contours]
    )
    cuts = [i for i, m in enumerate(moves) if m.kind == "cut"]
    found: Dict[int, List[Tuple[float, List[Point]]]] = {}
    for contour in contours:
        for middle, way in _places(contour, int(settings.tab_count), size):
            for i in cuts:
                a, b = points[i], points[i + 1]
                at = _along(a, b, middle)
                if at is None or not size / 2 + _SAFE <= at <= distance(a, b) - (
                    size / 2 + _SAFE
                ):
                    continue
                path = _detour(middle, way, size, height, contours)
                if not path:
                    break
                if distance(a, path[0]) > distance(a, path[-1]):
                    path.reverse()
                t = 2 * gap / height
                near = [(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
                        for p, q in ((path[0], path[1]), (path[3], path[2]))]  # fmt: skip
                legs = segments_of([near[0], path[1], path[2], near[1]], False)
                if is_free(legs, lines, gap):
                    found.setdefault(i, []).append((at, path))
                    lines = np.vstack([lines, segments_of(path, False)])
                break
    result: List[Move] = []
    for i, move in enumerate(moves):
        for _, path in sorted(found.get(i, []), key=lambda item: item[0]):
            result.append(Move("cut", *path[0]))
            result += [Move("tab", *p) for p in path[1:]]
        result.append(move)
    return result


def _places(
    contour: Contour, count: int, size: float
) -> List[Tuple[Point, Tuple[float, float]]]:
    """Espalha os desvios pelos lados retos mais longos.

    Args:
        contour (Contour): Contorno fechado.
        count (int): Quantos desvios.
        size (float): Comprimento de cada um.

    Returns:
        list: Centro e direção do lado de cada desvio.
    """
    sides = segments_of(contour.points, True)
    sizes = np.hypot(sides[:, 2] - sides[:, 0], sides[:, 3] - sides[:, 1])
    used = np.zeros(len(sides), dtype=int)
    for _ in range(count):
        share = sizes / (used + 1)
        # Reason: cada desvio precisa de espaço até o próximo e até a quina.
        share[sizes / (used + 2) < size + 2 * _SAFE] = 0
        if share.max() <= 0:
            break
        used[int(share.argmax())] += 1
    result = []
    for k in np.nonzero(used)[0]:
        (ax, ay, bx, by), total = sides[k], float(sizes[k])
        for n in range(used[k]):
            t = (n + 1) / (used[k] + 1)
            middle = (float(ax + (bx - ax) * t), float(ay + (by - ay) * t))
            result.append((middle, (float(bx - ax) / total, float(by - ay) / total)))
    return result


def _along(a: Point, b: Point, p: Point):
    """Distância de ``a`` até ``p`` sobre o segmento; None se fora dele."""
    size = distance(a, b)
    if size < 1e-9:
        return None
    ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
    x, y = p[0] - a[0], p[1] - a[1]
    if abs(x * uy - y * ux) > 1e-4 or not 0 <= x * ux + y * uy <= size:
        return None
    return x * ux + y * uy


def _detour(
    middle: Point,
    way: Tuple[float, float],
    size: float,
    height: float,
    contours: Sequence[Contour],
) -> List[Point]:
    """Quatro pontos do desvio, para o lado da sobra; vazio se não há sobra."""
    (x, y), (ux, uy) = middle, way
    # Reason: "para cima" entraria na peça nos lados de baixo. Com uma vizinha
    # muito perto, os dois lados caem em alguma peça, e não há desvio.
    for side in (height, -height):
        test = (x - uy * side, y + ux * side)
        if sum(point_in_polygon(test, c.points) for c in contours) % 2 == 0:
            break
    else:
        return []
    ends = [(x + ux * s, y + uy * s) for s in (-size / 2, size / 2)]
    tops = [(px - uy * side, py + ux * side) for px, py in ends]
    return [ends[0], tops[0], tops[1], ends[1]]
