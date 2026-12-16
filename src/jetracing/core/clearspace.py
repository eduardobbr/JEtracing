"""Espaço livre para o fio: distâncias e regiões proibidas."""

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np
import pyclipper

from .geometry import Contour, Point, bounds, distance
from .router import Router, crossing_matrix, obstacle_from, segments_of, simplify_ring

_SCALE = 10000.0


def point_gaps(points: np.ndarray, segs: np.ndarray) -> np.ndarray:
    """Distância de cada ponto a cada segmento.

    Args:
        points (np.ndarray): Matriz N x 2.
        segs (np.ndarray): Matriz M x 4.

    Returns:
        np.ndarray: Matriz N x M.
    """
    a, d = segs[None, :, :2], (segs[:, 2:] - segs[:, :2])[None]
    size = np.maximum((d**2).sum(axis=2), 1e-18)
    rel = points[:, None, :] - a
    t = np.clip((rel * d).sum(axis=2) / size, 0.0, 1.0)
    off = rel - t[:, :, None] * d
    return np.hypot(off[:, :, 0], off[:, :, 1])


def segment_gaps(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Distância entre segmentos; 0 quando se cruzam.

    Args:
        a (np.ndarray): Matriz N x 4.
        b (np.ndarray): Matriz M x 4.

    Returns:
        np.ndarray: Matriz N x M.
    """
    gaps = np.minimum(
        np.minimum(point_gaps(a[:, :2], b), point_gaps(a[:, 2:], b)),
        np.minimum(point_gaps(b[:, :2], a), point_gaps(b[:, 2:], a)).T,
    )
    return np.where(crossing_matrix(a, b), 0.0, gaps)


def near_box(segs: np.ndarray, box: Sequence[float], reach: float) -> np.ndarray:
    """Filtra os segmentos que podem estar perto de uma caixa.

    Args:
        segs (np.ndarray): Matriz M x 4.
        box (Sequence[float]): ``(min_x, min_y, max_x, max_y)``.
        reach (float): Distância de interesse.

    Returns:
        np.ndarray: Segmentos próximos.
    """
    mask = (
        (np.minimum(segs[:, 0], segs[:, 2]) <= box[2] + reach)
        & (np.maximum(segs[:, 0], segs[:, 2]) >= box[0] - reach)
        & (np.minimum(segs[:, 1], segs[:, 3]) <= box[3] + reach)
        & (np.maximum(segs[:, 1], segs[:, 3]) >= box[1] - reach)
    )
    return segs[mask]


def is_free(segs: np.ndarray, lines: np.ndarray, gap: float) -> bool:
    """Informa se os segmentos ficam a pelo menos ``gap`` das linhas.

    Args:
        segs (np.ndarray): Matriz N x 4.
        lines (np.ndarray): Matriz M x 4.
        gap (float): Distância mínima.

    Returns:
        bool: True se houver espaço.
    """
    for seg in segs:
        box = (min(seg[0], seg[2]), min(seg[1], seg[3]),
               max(seg[0], seg[2]), max(seg[1], seg[3]))  # fmt: skip
        close = near_box(lines, box, gap)
        for i in range(0, len(close), 20000):
            if segment_gaps(seg[None], close[i : i + 20000]).min() < gap:
                return False
    return True


def crowded_pairs(contours: List[Contour], gap: float) -> List[Tuple[int, int]]:
    """Contornos que passam perto demais um do outro.

    Args:
        contours (List[Contour]): Contornos a cortar.
        gap (float): Distância mínima.

    Returns:
        List[Tuple[int, int]]: Pares de índices.
    """
    boxes = np.asarray([bounds([c]) for c in contours])
    segs = [segments_of(c.points, c.closed) for c in contours]
    result = []
    for i in range(len(contours)):
        rest = boxes[i + 1 :]
        close = (
            (rest[:, 0] <= boxes[i][2] + gap)
            & (rest[:, 2] >= boxes[i][0] - gap)
            & (rest[:, 1] <= boxes[i][3] + gap)
            & (rest[:, 3] >= boxes[i][1] - gap)
        )
        for j in np.nonzero(close)[0] + i + 1:
            mine = near_box(segs[i], boxes[j], gap)
            theirs = near_box(segs[j], boxes[i], gap)
            if len(mine) and len(theirs) and not is_free(mine, theirs, gap):
                result.append((i, int(j)))
    return result


def crosses_itself(contour: Contour) -> bool:
    """Informa se um contorno passa por cima dele mesmo.

    Args:
        contour (Contour): Contorno.

    Returns:
        bool: True se dois trechos não vizinhos se tocam.
    """
    segs = segments_of(contour.points, contour.closed)
    count = len(segs)
    for lo in range(0, count, 500):
        hits = crossing_matrix(segs[lo : lo + 500], segs)
        rows, cols = np.nonzero(hits)
        apart = np.abs(rows + lo - cols)
        if contour.closed:
            apart = np.minimum(apart, count - apart)
        if (apart > 1).any():
            return True
    return False


def _inflate(points: Sequence[Point], closed: bool, size: float) -> List[List[Point]]:
    """Engorda um contorno ou caminho, com cantos redondos."""
    tool = pyclipper.PyclipperOffset(2.0, size * 0.02 * _SCALE)
    path = [(int(round(x * _SCALE)), int(round(y * _SCALE))) for x, y in points]
    if closed and not pyclipper.Orientation(path):
        path.reverse()
    end = pyclipper.ET_CLOSEDPOLYGON if closed else pyclipper.ET_OPENROUND
    tool.AddPath(path, pyclipper.JT_ROUND, end)
    return tool.Execute(size * _SCALE)


def trimmed(points: Sequence[Point], size: float) -> List[Point]:
    """Remove um comprimento do começo de um caminho.

    Args:
        points (Sequence[Point]): Caminho.
        size (float): Comprimento a remover.

    Returns:
        List[Point]: O que resta; vazio se for curto demais.
    """
    rest = list(points)
    while len(rest) > 1:
        length = distance(rest[0], rest[1])
        if length > size:
            t = size / length
            a, b = rest[0], rest[1]
            return [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)] + rest[1:]
        size -= length
        rest.pop(0)
    return []


class World:
    """Regiões proibidas para uma certa distância de segurança.

    Guarda só o contorno externo de cada região: bolsões sem saída contam
    como proibidos, para o fio nunca entrar onde ficaria preso.
    """

    def __init__(self, clearance: float) -> None:
        """Começa vazio.

        Args:
            clearance (float): Distância das peças e de onde o fio passou.
        """
        self.clearance = clearance
        self.router = Router([], clearance)

    def copy(self) -> "World":
        """Cópia independente.

        Returns:
            World: Cópia.
        """
        other = World(self.clearance)
        other.router.obstacles = list(self.router.obstacles)
        return other

    def add(self, points: Sequence[Point], closed: bool, grow: float = 1.0) -> None:
        """Proíbe a vizinhança de uma peça ou de um caminho percorrido.

        Args:
            points (Sequence[Point]): Pontos.
            closed (bool): Se é um contorno fechado.
            grow (float): Multiplica a distância.
        """
        if len(points) == 0:
            return
        # Reason: 5% de folga compensa os arcos feitos de segmentos.
        self._merge(_inflate(points, closed, self.clearance * 1.05 * grow))

    def add_parts(self, parts: Sequence[Contour]) -> None:
        """Proíbe a vizinhança de várias peças de uma vez, o que é mais rápido.

        Args:
            parts (Sequence[Contour]): Peças ou linhas.
        """
        size = self.clearance * 1.05
        self._merge([r for c in parts for r in _inflate(c.points, c.closed, size)])

    def _merge(self, rings: List[List[Point]]) -> None:
        """Junta novas regiões às que já existem."""
        if not rings:
            return
        flat = np.vstack([np.asarray(r, dtype=float) for r in rings]) / _SCALE
        low, high = flat.min(axis=0), flat.max(axis=0)
        keep, merged = [], list(rings)
        for item in self.router.obstacles:
            x0, y0, x1, y1 = item.box
            if x0 > high[0] or x1 < low[0] or y0 > high[1] or y1 < low[1]:
                keep.append(item)
            else:
                merged.append([(int(round(x * _SCALE)), int(round(y * _SCALE)))
                               for x, y in item.ring])  # fmt: skip
        union = pyclipper.Pyclipper()
        union.AddPaths(merged, pyclipper.PT_SUBJECT, True)
        outers = union.Execute(
            pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
        )
        for ring in outers:
            if pyclipper.Orientation(ring):
                points_mm = [(x / _SCALE, y / _SCALE) for x, y in ring]
                points_mm = simplify_ring(points_mm, self.clearance * 0.02)
                keep.append(obstacle_from(points_mm, self.clearance * 0.15))
        self.router.obstacles = keep

    def free(self, points: np.ndarray) -> np.ndarray:
        """Testa quais pontos estão fora de todas as regiões proibidas.

        Args:
            points (np.ndarray): Matriz N x 2.

        Returns:
            np.ndarray: Vetor booleano.
        """
        ok = np.ones(len(points), dtype=bool)
        for item in self.router.obstacles:
            x0, y0, x1, y1 = item.box
            x, y = points[:, 0], points[:, 1]
            todo = np.nonzero(ok & (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1))[0]
            if len(todo):
                s = item.segments
                px, py = x[todo, None], y[todo, None]
                above = (s[None, :, 1] > py) != (s[None, :, 3] > py)
                rise = s[:, 3] - s[:, 1]
                rise = np.where(rise == 0, 1.0, rise)[None]
                at = s[None, :, 0] + (py - s[None, :, 1]) * (
                    (s[:, 2] - s[:, 0])[None] / rise
                )
                ok[todo[((above & (px < at)).sum(axis=1) % 2) == 1]] = False
        return ok

    def route(self, a: Point, b: Point) -> Optional[List[Point]]:
        """Caminho livre entre dois pontos.

        Args:
            a (Point): Início.
            b (Point): Fim.

        Returns:
            Optional[List[Point]]: Pontos depois de ``a``, ou None.
        """
        if not self.free(np.asarray([a, b], dtype=float)).all():
            return None
        return self.router.route(a, b)


def lead_directions(
    contour: Contour, index: int, outside: bool, edge: float = math.pi / 4
) -> Tuple[List[float], float]:
    """Direções, em radianos, por onde o fio pode chegar a um vértice.

    Args:
        contour (Contour): Contorno; se aberto, ``index`` é uma ponta.
        index (int): Vértice.
        outside (bool): Se a sobra fica do lado de fora.
        edge (float): Ângulo mínimo até as bordas da peça.

    Returns:
        tuple: Direções afastadas das bordas e a abertura total.
    """
    pts, cur = contour.points, contour.points[index]
    if contour.closed:
        prev, nxt = pts[index - 1], pts[(index + 1) % len(pts)]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
        if (area > 0) != outside:
            prev, nxt = nxt, prev
    else:
        prev = nxt = pts[1] if index == 0 else pts[-2]
    # Reason: no sentido anti-horário, o lado de fora vai de prev até nxt.
    first = math.atan2(prev[1] - cur[1], prev[0] - cur[0])
    last = math.atan2(nxt[1] - cur[1], nxt[0] - cur[0])
    opening = (last - first) % (2 * math.pi)
    if not contour.closed:
        opening = 2 * math.pi
    if opening < 2 * edge + math.pi / 4 - 1e-6:
        return [], opening
    # Reason: o meio da abertura fica mais longe das bordas; vem primeiro.
    steps = [k / 8.0 for k in (3, 5, 2, 6, 4, 1, 7, 0, 8)]
    room = opening - 2 * edge
    return [first + edge + room * k for k in steps], opening
