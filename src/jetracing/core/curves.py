"""Curvas livres e lados curvados."""

import math
from typing import List, Optional, Tuple

import numpy as np

from .edit import arc_through
from .geometry import Contour, Point, distance, make_contour, signed_area
from .snap import corner_indices


def smooth_curve(points: List[Point], closed: bool) -> Optional[Contour]:
    """Curva suave que passa por todos os pontos.

    Usa Catmull-Rom centrípeta, que não faz laços entre pontos próximos.

    Args:
        points (List[Point]): Pontos por onde a curva passa.
        closed (bool): Se volta ao primeiro ponto.

    Returns:
        Optional[Contour]: Curva, ou None se não houver pontos suficientes.
    """
    pts = [
        p for i, p in enumerate(points) if not i or distance(p, points[i - 1]) > 1e-6
    ]
    if closed and len(pts) > 1 and distance(pts[0], pts[-1]) < 1e-6:
        pts.pop()
    if len(pts) < 3:
        return make_contour(pts, False) if len(pts) == 2 else None
    if closed:
        path = [pts[-1]] + pts + pts[:2]
    else:
        path = [_mirror(pts[0], pts[1])] + pts + [_mirror(pts[-1], pts[-2])]
    knots = np.asarray(path, dtype=float)
    result: List[Point] = []
    for i in range(1, len(knots) - 2):
        p0, p1, p2, p3 = knots[i - 1 : i + 3]
        a, b, c = (math.sqrt(distance(u, v)) for u, v in ((p0, p1), (p1, p2), (p2, p3)))
        m1 = b * ((p1 - p0) / a - (p2 - p0) / (a + b) + (p2 - p1) / b)
        m2 = b * ((p2 - p1) / b - (p3 - p1) / (b + c) + (p3 - p2) / c)
        count = min(max(int(4 * b), 12), 80)
        t = (np.arange(count) / count)[:, None]
        spot = (
            (2 * t**3 - 3 * t**2 + 1) * p1
            + (t**3 - 2 * t**2 + t) * m1
            + (3 * t**2 - 2 * t**3) * p2
            + (t**3 - t**2) * m2
        )
        result += [(float(x), float(y)) for x, y in spot]
    if not closed:
        result.append(pts[-1])
    return make_contour(result, closed)


def _mirror(center: Point, p: Point) -> Point:
    """Ponto simétrico, que prolonga a ponta de uma curva aberta."""
    return 2 * center[0] - p[0], 2 * center[1] - p[1]


def side_at(contour: Contour, p: Point) -> Optional[Tuple[int, int]]:
    """Lado, de canto a canto, mais próximo de um ponto.

    Args:
        contour (Contour): Peça ou linha.
        p (Point): Posição do mouse.

    Returns:
        Optional[tuple]: Índices dos cantos, ou None se não houver cantos.
    """
    corners, pts = corner_indices(contour), contour.points
    if len(corners) < 2:
        return None
    count = len(pts)
    best, nearest = math.inf, 0
    for k in range(count if contour.closed else count - 1):
        (ax, ay), (bx, by) = pts[k], pts[(k + 1) % count]
        dx, dy = bx - ax, by - ay
        t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1.0)
        t = min(max(t, 0.0), 1.0)
        gap = distance(p, (ax + t * dx, ay + t * dy))
        if gap < best:
            best, nearest = gap, k
    start = max((c for c in corners if c <= nearest), default=corners[-1])
    end = min((c for c in corners if c > nearest), default=corners[0])
    return start, end


def side_points(contour: Contour, side: Tuple[int, int]) -> List[Point]:
    """Pontos de um lado.

    Args:
        contour (Contour): Peça ou linha.
        side (tuple): Índices dos cantos.

    Returns:
        List[Point]: Do primeiro ao segundo canto.
    """
    start, end = side
    if end > start:
        return contour.points[start : end + 1]
    return contour.points[start:] + contour.points[: end + 1]


def bulge_of(contour: Contour, side: Tuple[int, int], p: Point) -> float:
    """Altura da barriga para que o lado passe na direção de um ponto.

    Args:
        contour (Contour): Peça ou linha.
        side (tuple): Índices dos cantos.
        p (Point): Posição do mouse.

    Returns:
        float: Altura em mm; positiva para fora da peça.
    """
    a, normal = contour.points[side[0]], _normal(contour, side)
    return (p[0] - a[0]) * normal[0] + (p[1] - a[1]) * normal[1]


def _normal(contour: Contour, side: Tuple[int, int]) -> Point:
    """Direção, de comprimento 1, que sai da peça pelo lado."""
    a, b = contour.points[side[0]], contour.points[side[1]]
    size = distance(a, b) or 1.0
    turn = -1.0 if contour.closed and signed_area(contour.points) < 0 else 1.0
    return turn * (b[1] - a[1]) / size, -turn * (b[0] - a[0]) / size


def bend(
    contour: Contour, side: Tuple[int, int], height: float
) -> Tuple[Contour, Tuple[int, int]]:
    """Troca um lado por um arco.

    Args:
        contour (Contour): Peça ou linha.
        side (tuple): Índices dos cantos.
        height (float): Altura da barriga; positiva para fora, 0 deixa reto.

    Returns:
        tuple: Contorno novo e os índices do mesmo lado nele.
    """
    a, b = contour.points[side[0]], contour.points[side[1]]
    nx, ny = _normal(contour, side)
    middle = ((a[0] + b[0]) / 2 + nx * height, (a[1] + b[1]) / 2 + ny * height)
    arc = arc_through(a, middle, b) if abs(height) > 0.01 else None
    inner = arc.points[1:-1] if arc else []
    start, end = side
    if contour.closed:
        rest = end
        points = [a] + inner
        while rest != start:
            points.append(contour.points[rest])
            rest = (rest + 1) % len(contour.points)
        new_side = (0, len(inner) + 1)
    else:
        points = contour.points[: start + 1] + inner + contour.points[end:]
        new_side = (start, start + len(inner) + 1)
    new = Contour(points, contour.closed, contour.layer)
    new.clockwise = contour.clockwise
    return new, new_side
