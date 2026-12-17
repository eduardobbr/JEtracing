"""Preenche a placa com o maior número de peças que couber.

Não existe conta rápida que garanta o máximo absoluto. Aqui várias arrumações
são montadas peça por peça, sempre na posição livre mais ao canto, e vale a que
couber mais. As posições livres são exatas: a região onde a referência de uma
peça pode ficar é a placa menos o "polígono de não encaixe" de cada vizinha.
"""

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np
import pyclipper

from .block import Box
from .clearspace import crowded_pairs
from .edit import rotated, translated
from .geometry import Contour, bounds, signed_area
from .lattice import lattices
from .router import simplify_ring

MOST = 300  # Mais peças que isso deixariam o cálculo do trajeto lento demais.
_SCALE = 1000.0
_BLUR = 0.04  # Simplificação das curvas, em mm; somada ao espaço.
_Paths = List[List[Tuple[int, int]]]
_Placed = List[Tuple["_Shape", Tuple[int, int]]]

# Formas de escolher a próxima posição: posição e tamanho da peça.
_CORNERS: Tuple[Callable[[float, float, float, float], Tuple[float, float]], ...] = (
    lambda x, y, w, h: (y, x),
    lambda x, y, w, h: (x, y),
    lambda x, y, w, h: (y + h, x),
    lambda x, y, w, h: (x + w, y),
)


@dataclass
class Filling:
    """Resultado: as peças e quanto da placa elas ocupam, de 0 a 1."""

    pieces: List[List[Contour]] = field(default_factory=list)
    used: float = 0.0


class _Shape:
    """Uma peça num ângulo, com o canto da caixa em (0, 0)."""

    def __init__(self, item: int, piece: List[Contour], angle: float) -> None:
        """Gira e simplifica o contorno de fora, que é o primeiro."""
        turned = [rotated(c, angle, (0.0, 0.0)) for c in piece] if angle else piece
        x, y, right, top = bounds(turned[:1]) or (0.0, 0.0, 0.0, 0.0)
        self.item, self.width, self.height = item, right - x, top - y
        self.piece = [translated(c, -x, -y) for c in turned]
        ring = simplify_ring(self.piece[0].points, _BLUR)
        self.ring = [(round(a * _SCALE), round(b * _SCALE)) for a, b in ring]

    def key(self) -> Tuple[Tuple[float, float], ...]:
        """Identifica o formato, qualquer que seja o ponto inicial."""
        return tuple(
            sorted((round(x, 1), round(y, 1)) for x, y in self.piece[0].points)
        )


@dataclass
class _Mover:
    """O que é colocado de cada vez: uma peça ou um par encaixado."""

    parts: List[Tuple[_Shape, Tuple[int, int]]]
    width: float
    height: float


def shape_key(piece: List[Contour]) -> Tuple[Tuple[float, float], ...]:
    """Chave igual para peças iguais, mesmo giradas em 90 graus.

    Args:
        piece (List[Contour]): Contorno de fora, seguido dos furos.

    Returns:
        tuple: Chave.
    """
    return min(_Shape(0, piece, angle).key() for angle in (0, 90, 180, 270))


def _union(paths: _Paths) -> _Paths:
    """Junta regiões e tampa os buracos."""
    merged = pyclipper.SimplifyPolygons(paths, pyclipper.PFT_NONZERO)
    return [p for p in merged if pyclipper.Orientation(p)]


def _grown(contour: Contour, size: float) -> _Paths:
    """Contorno com o espaço em volta."""
    tool = pyclipper.PyclipperOffset(2.0, 0.02 * _SCALE)
    closed = contour.closed
    points = simplify_ring(contour.points, _BLUR) if closed else contour.points
    path = [(round(x * _SCALE), round(y * _SCALE)) for x, y in points]
    if closed and not pyclipper.Orientation(path):
        path.reverse()
    end = pyclipper.ET_CLOSEDPOLYGON if closed else pyclipper.ET_OPENROUND
    tool.AddPath(path, pyclipper.JT_ROUND, end)
    return tool.Execute(size * _SCALE)


def _shifted(paths: _Paths, x: int, y: int) -> _Paths:
    """Desloca regiões."""
    return [[(a + x, b + y) for a, b in path] for path in paths]


class _Filler:
    """Monta arrumações para um conjunto de peças e uma área."""

    def __init__(
        self, items: List[List[Contour]], area: Box, spacing: float,
        obstacles: Sequence[Contour], turn: bool,
    ) -> None:  # fmt: skip
        """Prepara as peças em cada ângulo."""
        self.area, self.space = area, spacing + 2 * _BLUR
        self.shapes: List[Dict[int, _Shape]] = []
        for k, piece in enumerate(items):
            angles: Dict[int, _Shape] = {}
            seen = set()
            for angle in (0, 90, 180, 270) if turn else (0,):
                shape = _Shape(k, piece, angle)
                # Reason: um retângulo girado em 180 graus é o mesmo retângulo.
                if shape.key() not in seen:
                    seen.add(shape.key())
                    angles[angle] = shape
            self.shapes.append(angles)
        self.walls = [p for c in obstacles for p in _grown(c, self.space)]
        self._forbidden: Dict[Tuple[int, int], _Paths] = {}

    def single(self, shape: _Shape) -> _Mover:
        """Uma peça sozinha."""
        return _Mover([(shape, (0, 0))], shape.width, shape.height)

    def room(self, shape: _Shape) -> _Paths:
        """Posições livres de uma peça na placa ainda sem peças novas."""
        return self._room(self.single(shape), [])

    def forbidden(self, fixed: _Shape, moving: _Shape) -> _Paths:
        """Onde ``moving`` não pode ficar, com ``fixed`` na origem."""
        key = (id(fixed), id(moving))
        if key not in self._forbidden:
            base = _grown(fixed.piece[0], self.space)
            self._forbidden[key] = self._around(base, moving)
        return self._forbidden[key]

    @staticmethod
    def _around(base: _Paths, moving: _Shape) -> _Paths:
        """Polígono de não encaixe em volta de uma região."""
        mirror = [(-x, -y) for x, y in moving.ring]
        found: _Paths = []
        for path in base:
            found += pyclipper.MinkowskiSum(mirror, path, True)
        return _union(found)

    def pairs(self, item: int, most: int = 1) -> List[_Mover]:
        """Pares da mesma peça, uma virada em relação à outra.

        Args:
            item (int): Peça.
            most (int): Quantos encaixes diferentes em cada ângulo.

        Returns:
            list: Pares, dos que ocupam menos espaço para os que ocupam mais.
        """
        found = []
        shapes = self.shapes[item]
        for angle in (0, 90):
            one, two = shapes.get(angle), shapes.get(angle + 180)
            if not one or not two:
                continue
            spots = []
            for path in self.forbidden(one, two):
                ring = np.asarray(path + path[:1], dtype=float)
                for a, b in zip(ring, ring[1:]):
                    steps = max(1, int(np.hypot(*(b - a)) / _SCALE / 4))
                    spots += [a + (b - a) * k / steps for k in range(steps)]
            at = np.asarray(spots) / _SCALE
            low = np.minimum(at, 0)
            high = np.maximum(at + (two.width, two.height), (one.width, one.height))
            sizes = high - low
            picked: List[int] = []
            for best in np.argsort(sizes[:, 0] * sizes[:, 1]):
                # Reason: encaixes a menos de 8 mm um do outro são quase iguais.
                if len(picked) == most:
                    break
                if any(np.hypot(*(at[best] - at[k])) < 8 for k in picked):
                    continue
                picked.append(int(best))
                x, y = -low[best]
                first = (round(x * _SCALE), round(y * _SCALE))
                second = tuple(round(v) + f for v, f in zip(spots[best], first))
                width, height = sizes[best]
                parts = [(one, first), (two, second)]
                found.append(_Mover(parts, float(width), float(height)))
        return found

    def build(
        self,
        stages: List[List[List[_Mover]]],
        corner: int,
        limit: int,
        begin: Sequence[Tuple[_Shape, Tuple[int, int]]] = (),
    ) -> List[Tuple[_Shape, Tuple[int, int]]]:
        """Coloca peças até não caber mais.

        Args:
            stages (list): Etapas; em cada uma, as opções de cada peça.
            corner (int): Critério de ``_CORNERS``.
            limit (int): Máximo de peças.
            begin (Sequence): Peças já colocadas.

        Returns:
            list: Formatos e posições.
        """
        placed: List[Tuple[_Shape, Tuple[int, int]]] = list(begin)[:limit]
        for groups in stages:
            rooms = [[(m, self._room(m, placed)) for m in g] for g in groups]
            turns = list(range(len(groups)))
            while turns:
                for k in list(turns):
                    spot = self._best(rooms[k], corner)
                    if spot is None or len(placed) + len(spot[0].parts) > limit:
                        turns.remove(k)
                        continue
                    mover, x, y = spot
                    fresh = [(s, (x + a, y + b)) for s, (a, b) in mover.parts]
                    placed += fresh
                    rooms = [
                        [(m, self._without(room, m, fresh)) for m, room in row]
                        for row in rooms
                    ]
        return placed

    def _room(self, mover: _Mover, placed: list) -> _Paths:
        """Posições livres na placa."""
        x0, y0, x1, y1 = self.area
        right, top = x1 - mover.width, y1 - mover.height
        if right < x0 - 1e-6 or top < y0 - 1e-6:
            return []
        # Reason: um milésimo a mais evita região sem área no encaixe exato.
        a, b = round(x0 * _SCALE), round(y0 * _SCALE)
        c, d = max(round(right * _SCALE), a) + 1, max(round(top * _SCALE), b) + 1
        room: _Paths = [[(a, b), (c, b), (c, d), (a, d)]]
        for shape, (dx, dy) in mover.parts:
            walls = self._around(self.walls, shape) if self.walls else []
            room = _cut(room, _shifted(walls, -dx, -dy))
        return self._without(room, mover, placed)

    def _without(self, room: _Paths, mover: _Mover, fresh: list) -> _Paths:
        """Tira das posições livres as que encostam em peças novas."""
        if not room:
            return room
        walls: _Paths = []
        for shape, (dx, dy) in mover.parts:
            for other, (x, y) in fresh:
                walls += _shifted(self.forbidden(other, shape), x - dx, y - dy)
        return _cut(room, walls)

    @staticmethod
    def _best(
        options: List[Tuple[_Mover, _Paths]], corner: int
    ) -> Optional[Tuple[_Mover, int, int]]:
        """Posição mais ao canto entre as opções."""
        best, chosen = None, None
        for mover, room in options:
            w, h = mover.width * _SCALE, mover.height * _SCALE
            for path in room:
                for x, y in path:
                    score = _CORNERS[corner](x, y, w, h)
                    if best is None or score < best:
                        best, chosen = score, (mover, x, y)
        return chosen


def _cut(room: _Paths, walls: _Paths) -> _Paths:
    """Diferença entre regiões."""
    if not room or not walls:
        return room
    tool = pyclipper.Pyclipper()
    tool.AddPaths(room, pyclipper.PT_SUBJECT, True)
    tool.AddPaths(walls, pyclipper.PT_CLIP, True)
    return tool.Execute(
        pyclipper.CT_DIFFERENCE, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
    )


def _trials(filler: _Filler, turn: bool, limit: int) -> Iterator[_Placed]:
    """Monta as arrumações, uma de cada vez.

    Args:
        filler (_Filler): Peças e área.
        turn (bool): Se podem girar.
        limit (int): Máximo de peças.

    Yields:
        list: Formatos e posições.
    """
    every = [[filler.single(s) for s in angles.values()] for angles in filler.shapes]
    for stages in _plans(filler, turn):
        yield filler.build(stages, 0, limit)
    if len(filler.shapes) == 1:
        for placed in lattices(filler, filler.shapes[0], filler.pairs(0, 4)):
            # Reason: o padrão deixa sobras nas bordas; ali ainda pode caber.
            yield filler.build([every], 0, limit, placed)
    for corner in range(1, len(_CORNERS)):
        for stages in _plans(filler, turn):
            yield filler.build(stages, corner, limit)


def _plans(filler: _Filler, turn: bool) -> List[List[List[List[_Mover]]]]:
    """Arrumações a testar, das mais promissoras para as menos."""
    count = len(filler.shapes)

    def only(angles: Sequence[int]) -> List[List[_Mover]]:
        rows = []
        for shapes in filler.shapes:
            chosen = [shapes[a] for a in angles if a in shapes] or [shapes[0]]
            rows.append([filler.single(s) for s in chosen])
        return rows

    if not turn:
        return [[only((0,))]]
    every = only((0, 90, 180, 270))
    plans = []
    if count == 1:
        plans = [[[[pair]], every] for pair in filler.pairs(0)]
    plans += [[only(a), every] for a in ((0,), (90,), (0, 180), (90, 270))]
    return plans + [[every]]


def fill_sheet(
    items: List[List[Contour]],
    area: Box,
    spacing: float,
    obstacles: Sequence[Contour] = (),
    turn: bool = True,
    limit: int = MOST,
    budget: float = 15.0,
) -> Filling:
    """Distribui cópias das peças na área, o máximo que couber.

    Args:
        items (list): Peças diferentes; cada uma é o contorno de fora seguido
            dos furos. Com mais de uma, elas são alternadas.
        area (Box): Onde as peças podem ficar, já sem a margem.
        spacing (float): Distância mínima entre as peças, em mm.
        obstacles (Sequence[Contour]): O que já está na placa e fica.
        turn (bool): Se as peças podem girar de 90 em 90 graus.
        limit (int): Máximo de peças.
        budget (float): Tempo, em segundos, para testar arrumações.

    Returns:
        Filling: Melhor arrumação; vazia se nenhuma peça couber.
    """
    filler = _Filler(items, area, spacing, obstacles, turn)
    start, best, lowest = time.monotonic(), [], None
    for placed in _trials(filler, turn, limit):
        counts = [sum(s.item == k for s, _ in placed) for k in range(len(items))]
        # Reason: no empate, vale a que sobra mais placa inteira.
        right = max((x / _SCALE + s.width for s, (x, _) in placed), default=0.0)
        top = max((y / _SCALE + s.height for s, (_, y) in placed), default=0.0)
        spread = (right - area[0]) * (top - area[1])
        score = (-min(counts), -len(placed), spread)
        if lowest is None or score < lowest:
            pieces = [
                [translated(c, x / _SCALE, y / _SCALE) for c in s.piece]
                for s, (x, y) in placed
            ]
            # Reason: conferência independente da montagem.
            if not crowded_pairs([p[0] for p in pieces], spacing * 0.98):
                best, lowest = pieces, score
        if best and time.monotonic() - start > budget:
            break
    whole = (area[2] - area[0]) * (area[3] - area[1])
    taken = sum(abs(signed_area(p[0].points)) for p in best)
    return Filling(best, taken / whole if whole > 0 else 0.0)
