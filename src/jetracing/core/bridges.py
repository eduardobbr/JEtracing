"""Pontes: passagens curtas entre peças vizinhas, no meio do corte delas."""

import math
from dataclasses import dataclass
from typing import List, Sequence, Set, Tuple

import numpy as np

from .clearspace import is_free, point_gaps
from .geometry import Contour, Point, bounds, distance, signed_area
from .router import segments_of
from .snap import corner_indices

_NEIGHBORS = 8  # Vizinhas testadas por peça.
_TRIES = 8  # Passagens testadas por par de peças.
_SAMPLE = 60  # Vértices testados por peça, além dos cantos.
_FLAT = 4.0  # Custo, em mm, de passar pelo meio de um lado e não por uma quina.
_BEND = 1.0  # Custo, em mm, de mudar de direção na quina.

Spot = Tuple[int, float]  # Lado da peça e posição nele, de 0 a 1.


@dataclass
class Bridge:
    """Ida e volta entre duas peças.

    ``straight`` vai reto do ponto da primeira peça ao da segunda; ``aside``
    liga os mesmos pontos por um caminho ao lado.
    """

    parts: Tuple[int, int]
    spots: Tuple[Spot, Spot]
    ends: Tuple[Point, Point]
    straight: List[Point]
    aside: List[Point]

    def lines(self) -> np.ndarray:
        """Segmentos da ida e da volta.

        Returns:
            np.ndarray: Matriz N x 4.
        """
        return np.vstack(
            [segments_of(self.straight, False), segments_of(self.aside, False)]
        )


def lane(p: Point, q: Point, shift: float, gap: float) -> List[Point]:
    """Caminho de um ponto a outro, afastado para a direita.

    Args:
        p (Point): Início.
        q (Point): Fim.
        shift (float): Afastamento da linha reta; 0 segue por ela e negativo
            vai para a esquerda.
        gap (float): Distância mínima.

    Returns:
        List[Point]: Pontos, incluindo as pontas.
    """
    size = distance(p, q)
    ux, uy = (q[0] - p[0]) / size, (q[1] - p[1]) / size
    # Reason: a 45 graus, a volta se afasta da ida antes do fim do contato.
    ramp = min(max(abs(shift), 2 * gap), size / 2)
    marks = [ramp] if ramp > size / 2 - 1e-6 else [ramp, size - ramp]
    middle = [(p[0] + ux * s + uy * shift, p[1] + uy * s - ux * shift) for s in marks]
    return [p] + middle + [q]


def _rest(path: List[Point], contact: float) -> np.ndarray:
    """Caminho sem as pontas, onde ele toca as peças."""
    segs = segments_of(path, False)
    first, last = segs[0], segs[-1]
    for seg, side in ((first, 0), (last, 2)):
        a, b = seg[side : side + 2].copy(), seg[2 - side : 4 - side].copy()
        seg[side : side + 2] = a + (b - a) * min(contact / np.hypot(*(b - a)), 1.0)
    return segs


def _pairs(parts: Sequence[Contour]) -> Set[Tuple[int, int]]:
    """Peças vizinhas, pela distância entre as caixas delas."""
    boxes = np.asarray([bounds([c]) for c in parts])
    found = set()
    for i, box in enumerate(boxes):
        dx = np.maximum(np.maximum(boxes[:, 0] - box[2], box[0] - boxes[:, 2]), 0)
        dy = np.maximum(np.maximum(boxes[:, 1] - box[3], box[1] - boxes[:, 3]), 0)
        near = [int(j) for j in np.argsort(np.hypot(dx, dy), kind="stable") if j != i]
        found |= {(min(i, j), max(i, j)) for j in near[:_NEIGHBORS]}
    return found


class _Shape:
    """Peça com os vértices que servem de passagem."""

    def __init__(self, contour: Contour) -> None:
        """Separa cantos e amostra os demais vértices."""
        self.points = np.asarray(contour.points)
        self.segs = segments_of(contour.points, True)
        self.corners = set(corner_indices(contour, 30.0))
        step = max(1, len(self.points) // _SAMPLE)
        self.picks = sorted(self.corners | set(range(0, len(self.points), step)))

    def locate(self, side: int, p: np.ndarray) -> Tuple[Spot, Point, bool]:
        """Posição de um ponto num lado; perto de um vértice, usa o vértice."""
        a, b = self.segs[side, :2], self.segs[side, 2:]
        t = float(((p - a) @ (b - a)) / max(float((b - a) @ (b - a)), 1e-18))
        size = float(np.hypot(*(b - a)))
        if t * size < 0.01:
            return (side, 0.0), (float(a[0]), float(a[1])), side in self.corners
        if (1 - t) * size < 0.01:
            side = (side + 1) % len(self.points)
            return (side, 0.0), (float(b[0]), float(b[1])), side in self.corners
        spot = a + (b - a) * t
        return (side, t), (float(spot[0]), float(spot[1])), False

    def bends(self, spot: Spot, way: np.ndarray) -> bool:
        """Informa se a passagem não continua nenhum dos lados da quina."""
        here = self.points[spot[0]]
        sides = np.stack([here - self.points[spot[0] - 1],
                          here - self.points[(spot[0] + 1) % len(self.points)]])  # fmt: skip
        sides = sides / np.hypot(*sides.T)[:, None]
        return bool((sides @ way).max() < 0.99)


def _options(i: int, j: int, a: _Shape, b: _Shape) -> List[Tuple[float, Bridge]]:
    """Passagens possíveis entre duas peças, da melhor para a pior."""
    found = []
    for one, two, swap in ((a, b, False), (b, a, True)):
        gaps = point_gaps(one.points[one.picks], two.segs)
        sides = gaps.argmin(axis=1)
        for row in np.argsort(gaps.min(axis=1), kind="stable")[: 4 * _TRIES]:
            index = one.picks[row]
            p = one.points[index]
            side = two.segs[sides[row]]
            way = side[2:] - side[:2]
            t = np.clip((p - side[:2]) @ way / max(float(way @ way), 1e-18), 0, 1)
            spot, q, sharp = two.locate(int(sides[row]), side[:2] + way * t)
            here = (float(p[0]), float(p[1]))
            size = distance(here, q)
            if size < 1e-6:
                continue
            course = (np.asarray(q) - p) / size
            cost = size + _FLAT * ((index not in one.corners) + (not sharp))
            if index in one.corners:
                cost += _BEND * one.bends((index, 0.0), course)
            if sharp:
                cost += _BEND * two.bends(spot, -course)
            ends, spots = (here, q), ((index, 0.0), spot)
            if swap:
                ends, spots = ends[::-1], spots[::-1]
            # Reason: entre passagens iguais, vale a mais perto do X0 Y0.
            found.append(
                (cost + 1e-5 * (here[0] + here[1]), Bridge((i, j), spots, ends, [], []))
            )
    return sorted(found, key=lambda item: item[0])[:_TRIES]


def _overcut_side(bridge: Bridge, shapes: Sequence[_Shape]) -> int:
    """Lado da volta em que o fio sai da peça no sentido em que vinha cortando.

    Returns:
        int: 1 para a direita de quem vai da primeira à segunda peça, -1 para a
            esquerda.
    """
    (px, py), (qx, qy) = bridge.ends
    total = 0.0
    for k, (index, t), end in zip(bridge.parts, bridge.spots, bridge.ends):
        points = shapes[k].points
        # Reason: as peças são cortadas no sentido horário.
        if signed_area([(x, y) for x, y in points]) > 0:
            index = (index + 1) % len(points)
        elif t == 0:
            index -= 1
        ux, uy = end[0] - points[index][0], end[1] - points[index][1]
        total += (ux * (qy - py) - uy * (qx - px)) / max(math.hypot(ux, uy), 1e-9)
    return -1 if total < -1e-6 else 1


def find_bridges(
    parts: Sequence[Contour],
    gap: float,
    longest: float = math.inf,
    apart: float = 1.5,
) -> List[Bridge]:
    """Liga as peças com a menor soma de passagens (árvore geradora mínima).

    Args:
        parts (Sequence[Contour]): Peças fechadas.
        gap (float): Distância mínima do fio.
        longest (float): Maior passagem aceita, em mm.
        apart (float): Distância desejada entre a ida e a volta, em mm.

    Returns:
        List[Bridge]: Passagens que respeitam a distância mínima. Pode faltar
            alguma peça, se não houver passagem livre até ela.
    """
    if len(parts) < 2:
        return []
    shapes = [_Shape(c) for c in parts]
    options = []
    for i, j in sorted(_pairs(parts)):
        # Reason: na peça com entrada escolhida, a passagem mudaria a entrada.
        if parts[i].start_index is not None or parts[j].start_index is not None:
            continue
        options += _options(i, j, shapes[i], shapes[j])
    options.sort(key=lambda item: item[0])
    group = list(range(len(parts)))

    def root(k: int) -> int:
        while group[k] != k:
            group[k] = group[group[k]]
            k = group[k]
        return k

    lines = np.vstack([s.segs for s in shapes])
    used: List[Point] = []
    chosen: List[Bridge] = []
    for _, bridge in options:
        i, j = (root(k) for k in bridge.parts)
        size = distance(*bridge.ends)
        if i == j or size > longest:
            continue
        # Reason: duas passagens no mesmo ponto esquentariam a quina.
        if any(distance(p, u) < 4 * gap for p in bridge.ends for u in used):
            continue
        way = _overcut_side(bridge, shapes)
        sizes = [max(min(apart, size / 3), 1.2 * gap), 1.2 * gap]
        for shift in (s * side for s in sizes for side in (way, -way)):
            bridge.straight = lane(bridge.ends[0], bridge.ends[1], 0.0, gap)
            bridge.aside = lane(bridge.ends[0], bridge.ends[1], shift, gap)
            rest = [_rest(p, 2 * gap) for p in (bridge.straight, bridge.aside)]
            if is_free(np.vstack(rest), lines, gap):
                chosen.append(bridge)
                used += bridge.ends
                lines = np.vstack([lines, bridge.lines()])
                group[i] = j
                break
    return chosen
