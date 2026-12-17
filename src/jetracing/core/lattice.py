"""Padrões repetidos: a mesma peça, ou um par, em fileiras regulares.

Numa placa cheia de peças iguais, o melhor encaixe quase sempre se repete. Aqui
são procurados os dois passos da repetição que ocupam menos área por peça.
"""

import math
from typing import Dict, Iterator, List, Tuple

import numpy as np
import pyclipper

_SCALE = 1000.0
_KEEP = 6  # Padrões montados de verdade.
_PHASES = 14  # Começos testados em cada direção.
_REACH = 3  # Fileiras vizinhas conferidas.


def _blocked(tile, filler) -> List[List[Tuple[int, int]]]:
    """Passos em que uma repetição encostaria na original."""
    found = []
    for one, (ax, ay) in tile.parts:
        for two, (bx, by) in tile.parts:
            dx, dy = ax - bx, ay - by
            found += [
                [(x + dx, y + dy) for x, y in path]
                for path in filler.forbidden(one, two)
            ]
    return _outer(found)


def _outer(paths) -> List[List[Tuple[int, int]]]:
    """Contornos de fora da união."""
    merged = pyclipper.SimplifyPolygons(paths, pyclipper.PFT_NONZERO)
    return [p for p in merged if pyclipper.Orientation(p)]


def _inside(x: float, y: float, paths) -> bool:
    """Informa se um ponto está dentro de alguma região."""
    point = (int(round(x)), int(round(y)))
    return any(pyclipper.PointInPolygon(point, path) == 1 for path in paths)


def _steps(blocked) -> List[Tuple[float, np.ndarray, np.ndarray]]:
    """Pares de passos, do que ocupa menos área para o que ocupa mais."""
    firsts = []
    for path in blocked:
        ring = np.asarray(path + path[:1], dtype=float)
        around = float(np.hypot(*np.diff(ring, axis=0).T).sum())
        pace = max(around / 120, 1.0)
        for a, b in zip(ring, ring[1:]):
            count = max(1, int(np.hypot(*(b - a)) / pace))
            firsts += [a + (b - a) * k / count for k in range(count)]
    found = []
    for first in firsts:
        # Reason: um passo e o seu oposto dão o mesmo padrão.
        if first[1] < 0 or (first[1] == 0 and first[0] <= 0):
            continue
        row = []
        for k in range(-_REACH, _REACH + 1):
            x, y = (int(round(v * k)) for v in first)
            row += [[(a + x, b + y) for a, b in path] for path in blocked]
        if any(_inside(*(first * k), blocked) for k in range(2, _REACH + 1)):
            continue
        spots = np.asarray([p for path in _outer(row) for p in path], dtype=float)
        cross = first[0] * spots[:, 1] - first[1] * spots[:, 0]
        # Reason: longe da fileira original a união acaba; só o meio vale.
        along = np.abs(spots @ first) / (first @ first)
        cross = np.where((cross > 0) & (along <= 1.5), cross, np.inf)
        best = int(np.argmin(cross))
        if not math.isfinite(cross[best]):
            continue
        second = spots[best]
        twice = any(
            _inside(*(second * 2 + first * k), blocked)
            for k in range(-_REACH, _REACH + 1)
        )
        if not twice:
            found.append((float(cross[best]), first, second))
    return sorted(found, key=lambda item: item[0])


def _spread(tile, first: np.ndarray, second: np.ndarray, filler) -> List:
    """Repete um padrão na área, no começo em que cabem mais peças."""
    x0, y0, x1, y1 = (v * _SCALE for v in filler.area)
    reach = math.hypot(x1 - x0, y1 - y0) + 1
    cell = abs(first[0] * second[1] - first[1] * second[0])
    # Reason: a largura da faixa entre fileiras diz quantas cobrem a placa.
    rows = int(reach * math.hypot(*first) / cell) + 2
    cols = int(reach * math.hypot(*second) / cell) + 2
    if rows * cols > 60000:
        return []
    i, j = np.meshgrid(np.arange(-cols, cols + 1), np.arange(-rows, rows + 1))
    grid = i.reshape(-1, 1) * first + j.reshape(-1, 1) * second
    grid += ((x0 + x1) / 2, (y0 + y1) / 2)
    near = np.abs(grid - ((x0 + x1) / 2, (y0 + y1) / 2)).max(axis=1)
    grid = grid[near < reach]
    best, chosen = 0, []
    for a in np.arange(_PHASES) / _PHASES:
        for b in np.arange(_PHASES) / _PHASES:
            base = grid + first * a + second * b
            masks = []
            for shape, offset in tile.parts:
                low = base + offset
                high = low + (shape.width * _SCALE, shape.height * _SCALE)
                masks.append((low >= (x0, y0)).all(1) & (high <= (x1, y1)).all(1))
            count = int(sum(m.sum() for m in masks))
            if count > best:
                best, chosen = count, list(zip(tile.parts, masks, [base] * len(masks)))
    placed = []
    for (shape, offset), mask, base in chosen:
        rooms = filler.room(shape) if filler.walls else None
        for x, y in np.round(base[mask] + offset).astype(int).tolist():
            # Reason: com áreas vazadas, dentro é um número ímpar de contornos.
            if rooms is None or (
                sum(pyclipper.PointInPolygon((x, y), p) != 0 for p in rooms) % 2
            ):
                placed.append((shape, (x, y)))
    return placed


def lattices(filler, shapes: Dict[int, object], pairs: List) -> Iterator[List]:
    """Arrumações em padrão repetido.

    Args:
        filler (_Filler): Área e regras de encaixe.
        shapes (dict): A peça em cada ângulo.
        pairs (list): Pares encaixados.

    Yields:
        list: Formatos e posições, do padrão mais denso para o menos.
    """
    tiles = [filler.single(shapes[a]) for a in (0, 90) if a in shapes] + pairs
    options = []
    for tile in tiles:
        for size, first, second in _steps(_blocked(tile, filler))[:3]:
            options.append((size / len(tile.parts), len(options), tile, first, second))
    for _, _, tile, first, second in sorted(options, key=lambda o: o[:2])[:_KEEP]:
        placed = _spread(tile, first, second, filler)
        if placed:
            yield placed
