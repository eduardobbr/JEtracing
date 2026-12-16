"""Traço à mão livre transformado em contorno de corte."""

from typing import List, Optional

import numpy as np

from .block import Box
from .curves import smooth_curve
from .geometry import Contour, Point, distance
from .router import crossing_matrix, segments_of
from .snap import segment_intersection


def simplify_path(points: List[Point], tolerance: float) -> List[Point]:
    """Reduz os pontos de um caminho aberto (Douglas-Peucker).

    Args:
        points (List[Point]): Caminho.
        tolerance (float): Desvio máximo.

    Returns:
        List[Point]: Caminho simplificado, com as mesmas pontas.
    """
    path = np.asarray(points, dtype=float)
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi - lo < 2:
            continue
        base, rel = path[hi] - path[lo], path[lo + 1 : hi] - path[lo]
        t = np.clip((rel @ base) / max(float(base @ base), 1e-18), 0.0, 1.0)
        gaps = np.hypot(*(rel - t[:, None] * base).T)
        k = int(np.argmax(gaps))
        if gaps[k] > tolerance:
            keep.add(lo + 1 + k)
            stack += [(lo, lo + 1 + k), (lo + 1 + k, hi)]
    return [points[i] for i in sorted(keep)]


def _main_loop(points: List[Point]) -> List[Point]:
    """Descarta as pontas que sobram quando o traço passa do início."""
    segs = segments_of(points, False)
    best, chosen = 0.6 * float(np.hypot(*(segs[:, 2:] - segs[:, :2]).T).sum()), points
    rows, cols = np.nonzero(crossing_matrix(segs, segs))
    for i, j in zip(rows, cols):
        if j < i + 2:
            continue
        meeting = segment_intersection(segs[i], segs[j])
        if meeting:
            loop = [meeting] + points[i + 1 : j + 1]
            size = sum(distance(a, b) for a, b in zip(loop, loop[1:]))
            if size > best:
                best, chosen = size, loop
    return chosen


def _to_edge(p: Point, box: Box, reach: float) -> Optional[Point]:
    """Leva uma ponta até a borda da placa, se estiver perto ou fora dela."""
    depth = (p[0] - box[0], p[1] - box[1], box[2] - p[0], box[3] - p[1])
    side = min(range(4), key=lambda k: depth[k])
    if depth[side] > reach:
        return None
    if depth[side] < 0:
        return p
    return (box[side], p[1]) if side % 2 == 0 else (p[0], box[side])


def freehand(
    points: List[Point], detail: float, block: Optional[Box]
) -> Optional[Contour]:
    """Suaviza um traço e o deixa pronto para cortar.

    Se as duas pontas chegam à borda da placa, é um corte que a divide. Senão,
    o traço é fechado e vira uma peça.

    Args:
        points (List[Point]): Posições do mouse, em mm.
        detail (float): Tremor a ignorar, em mm.
        block (Optional[Box]): Placa.

    Returns:
        Optional[Contour]: Contorno, ou None se o traço for pequeno demais.
    """
    if len(points) < 3:
        return None
    spread = np.ptp(np.asarray(points), axis=0).max()
    if spread < 6 * detail:
        return None
    path = simplify_path(points, detail)
    if block:
        ends = [_to_edge(p, block, 8 * detail) for p in (path[0], path[-1])]
        if ends[0] and ends[1] and distance(ends[0], ends[1]) > 0.2 * spread:
            return smooth_curve([ends[0]] + path[1:-1] + [ends[1]], False)
    path = _main_loop(path)
    if len(path) > 3 and distance(path[0], path[-1]) < 6 * detail:
        path = path[:-1]
    return smooth_curve(path, True) if len(path) > 2 else None
