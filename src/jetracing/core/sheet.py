"""Cortes que dividem a placa, de uma borda à outra.

O fio entra por uma borda, segue a linha, sai pela outra e dá a volta por
fora da placa até o próximo corte. Fora da placa não há material, então ali o
caminho pode se repetir sem queimar nada.
"""

import math
from typing import List, Optional, Tuple

import numpy as np

from .block import Box
from .clearspace import point_gaps
from .errors import BadCut, HomeBlocked
from .geometry import Contour, Point, distance
from .planner import HOME, Move
from .router import Router, crossing_matrix, segments_of
from .settings import JobSettings
from .snap import segment_intersection

_AROUND = 5.0  # Distância do fio até a placa ao dar a volta, em mm.
_EDGE = 0.5  # Uma ponta a menos disso da borda conta como na borda.


def across(box: Box, a: Point, b: Point) -> Optional[Contour]:
    """Estende uma reta até as bordas da placa.

    Args:
        box (Box): Placa.
        a (Point): Ponto da reta.
        b (Point): Outro ponto da reta.

    Returns:
        Optional[Contour]: Corte de borda a borda, ou None se não passar nela.
    """
    d = (b[0] - a[0], b[1] - a[1])
    if math.hypot(*d) < 1e-6:
        return None
    low, high = -math.inf, math.inf
    for axis in (0, 1):
        if abs(d[axis]) < 1e-12:
            if not box[axis] < a[axis] < box[axis + 2]:
                return None
            continue
        t = sorted((box[k] - a[axis]) / d[axis] for k in (axis, axis + 2))
        low, high = max(low, t[0]), min(high, t[1])
    if high - low < 1e-9:
        return None
    ends = [(a[0] + t * d[0], a[1] + t * d[1]) for t in (low, high)]
    return Contour(ends, False)


def _outside_point(p: Point, box: Box, gap: float) -> Optional[Point]:
    """Ponto fora da placa, em frente a uma ponta; None se ela é interna."""
    depth = (p[0] - box[0], p[1] - box[1], box[2] - p[0], box[3] - p[1])
    side = min(range(4), key=lambda k: depth[k])
    if depth[side] > _EDGE:
        return None
    if depth[side] < -gap:
        return p
    x, y = p
    if side % 2 == 0:
        x = box[0] - gap if side == 0 else box[2] + gap
    else:
        y = box[1] - gap if side == 1 else box[3] + gap
    return x, y


def _meetings(a: np.ndarray, b: np.ndarray) -> List[Point]:
    """Pontos em que dois cortes se cruzam."""
    rows, cols = np.nonzero(crossing_matrix(a, b))
    found = (segment_intersection(a[i], b[j]) for i, j in zip(rows, cols))
    return [p for p in found if p]


def _check_pairs(cuts: List[Contour], gap: float) -> int:
    """Recusa cortes que andam juntos e conta os que só se cruzam.

    Args:
        cuts (List[Contour]): Cortes.
        gap (float): Distância mínima.

    Returns:
        int: Pontos de cruzamento.

    Raises:
        BadCut: Se dois cortes ficarem próximos fora de um cruzamento.
    """
    total = 0
    lines = [segments_of(c.points, False) for c in cuts]
    for i, mine in enumerate(lines):
        steps = np.maximum(
            np.ceil(np.hypot(*(mine[:, 2:] - mine[:, :2]).T) / max(gap, 0.5)), 1
        ).astype(int)
        spots = np.vstack(
            [
                s[:2] + (s[2:] - s[:2]) * np.linspace(0, 1, n + 1)[:, None]
                for s, n in zip(mine, steps)
            ]
        )
        for j in range(i + 1, len(lines)):
            near = np.concatenate(
                [
                    point_gaps(part, lines[j]).min(axis=1) < gap
                    for part in np.array_split(spots, len(spots) // 5000 + 1)
                ]
            )
            meetings = _meetings(mine, lines[j])
            close = spots[near]
            # Reason: perto de um cruzamento os cortes são próximos por
            # natureza; 4 vezes a distância aceita ângulos de até 15 graus.
            for x, y in meetings:
                close = close[np.hypot(close[:, 0] - x, close[:, 1] - y) > 4 * gap]
            if len(close):
                raise BadCut(
                    "Há dois cortes quase no mesmo lugar, a menos de %s mm um do "
                    "outro; o fio queimaria o isopor. Apague ou afaste um deles."
                    % ("%g" % gap).replace(".", ","),
                    [cuts[i], cuts[j]],
                )
            total += len({(round(x, 1), round(y, 1)) for x, y in meetings})
    return total


def plan_cuts(
    cuts: List[Contour], box: Box, settings: JobSettings
) -> Tuple[List[Move], List[str]]:
    """Planeja os cortes que dividem a placa.

    Args:
        cuts (List[Contour]): Linhas abertas.
        box (Box): Placa.
        settings (JobSettings): Configurações.

    Returns:
        tuple: Movimentos e avisos.

    Raises:
        HomeBlocked: Se a placa estiver em cima do X0 Y0.
        BadCut: Se um corte não puder ser feito.
    """
    if box[0] < 1 and box[1] < 1 and box[2] > -1 and box[3] > -1:
        raise HomeBlocked(
            "A placa está em cima do X0 Y0, de onde o fio sai. Ela precisa ficar um "
            "pouco para dentro da mesa; 10 mm bastam."
        )
    # Reason: dá a volta sem usar coordenadas negativas, se houver espaço.
    room = [v / 2 for v in box[:2] if v >= 1]
    gap = min([_AROUND] + room)
    tips = [[_outside_point(c.points[k], box, gap) for k in (0, -1)] for c in cuts]
    inner = [c for c, pair in zip(cuts, tips) if None in pair]
    if inner:
        raise BadCut(
            "%d linha(s) terminam no meio da placa. O fio teria de voltar pelo mesmo "
            "corte e queimaria o isopor.\n\nLeve a linha até a borda, ou use a "
            "ferramenta Cortar placa, que faz isso sozinha." % len(inner),
            inner,
        )
    crossings = _check_pairs(cuts, settings.min_gap)
    x0, y0, x1, y1 = box
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    router = Router([Contour(corners, True)], gap)
    moves: List[Move] = []
    here = HOME

    def go(kind: str, point: Point, out: bool = False) -> None:
        nonlocal here
        if distance(here, point) > 1e-6:
            moves.append(Move(kind, point[0], point[1], out=out))
            here = point

    def around(goal: Point) -> List[Point]:
        route = router.route(here, goal)
        if route is None:
            raise BadCut("Não há espaço para o fio dar a volta na placa.", cuts)
        return route

    pending = list(range(len(cuts)))
    while pending:
        options = []
        for k in pending:
            for end in (0, 1):
                route = around(tips[k][end])
                size = sum(distance(p, q) for p, q in zip([here] + route, route))
                options.append((size, k, end, route))
        _, k, end, route = min(options, key=lambda o: o[:3])
        pending.remove(k)
        for point in route:
            go("travel", point)
        points = cuts[k].points[::-1] if end else cuts[k].points
        go("lead", points[0])
        for point in points[1:]:
            go("cut", point)
        go("lead", tips[k][1 - end], True)
    for point in around(HOME):
        go("travel", point)
    notes = []
    if crossings:
        notes.append(
            "Os cortes se cruzam em %d ponto(s); só ali o fio passa duas vezes, em "
            "cruz. Os pedaços já soltos podem se mexer: prenda a placa." % crossings
        )
    return moves, notes
