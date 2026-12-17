"""Acabamento do trajeto: avanços, pausas, micro-pontes e velocidades."""

import math
from dataclasses import replace
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .block import Box
from .clearspace import is_free
from .geometry import Contour, Point, bounds, distance, point_in_polygon
from .planner import HOME, Move, violations
from .router import segments_of
from .settings import JobSettings
from .tabs import add_tabs

_SHARPEST = math.radians(150.0)  # Quina fina demais para dar a volta.
_SOFTEST = math.radians(60.0)  # Abaixo disso o atraso do fio quase não aparece.
_PAUSED = math.radians(30.0)
_MARGIN = 3.0  # Folga em volta da placa antes de acelerar, em mm.


def finish_moves(
    moves: List[Move], contours: Sequence[Contour], settings: JobSettings
) -> List[Move]:
    """Aplica avanços, micro-pontes, pausas e velocidades a um trajeto pronto.

    Args:
        moves (List[Move]): Trajeto planejado.
        contours (Sequence[Contour]): Contornos posicionados, com os furos.
        settings (JobSettings): Configurações.

    Returns:
        List[Move]: Trajeto final.
    """
    if all(c.closed for c in contours):
        steps = [_add_loops, _add_end_overcuts] if settings.overcut > 0 else []
        steps += [add_tabs] if settings.tab_count > 0 else []
        for step in steps:
            changed = step(moves, contours, settings)
            # Reason: é um acabamento; se atrapalhar, vale o trajeto sem ele.
            if settings.has_z or not violations(changed, settings.min_gap):
                moves = changed
    if settings.corner_pause > 0:
        moves = _add_pauses(moves, settings.corner_pause)
    size = settings.block_width, settings.block_height
    if min(size) > 0 and not settings.move_to_origin:
        x, y = settings.block_x, settings.block_y
        moves = _speed_up(moves, (x, y, x + size[0], y + size[1]))
    return moves


def speed_of(move: Move, settings: JobSettings) -> float:
    """Velocidade de um movimento com o fio no plano.

    Args:
        move (Move): Movimento.
        settings (JobSettings): Configurações.

    Returns:
        float: Velocidade em mm/min.
    """
    if move.kind == "tab":
        return settings.feed_rate * settings.tab_speed
    leaving = settings.feed_rate * settings.exit_speed if move.out else 0.0
    if move.fast:
        return max(settings.travel_feed, leaving)
    if move.out:
        return leaving
    if move.kind != "travel":
        return settings.feed_rate
    # Reason: dentro do isopor o fio também precisa derreter o caminho; mais
    # rápido que o corte, ele arrasta a espuma e pode arrebentar.
    return min(settings.travel_feed, settings.feed_rate)


def durations(moves: Sequence[Move], settings: JobSettings) -> List[float]:
    """Tempo de cada movimento, com a pausa no fim dele.

    Args:
        moves (Sequence[Move]): Trajeto que sai do X0 Y0.
        settings (JobSettings): Configurações.

    Returns:
        List[float]: Segundos.
    """
    result, last = [], HOME
    for move in moves:
        # Reason: com o fio recuado não há isopor; vale a velocidade configurada.
        raised = move.kind == "rapid"
        speed = settings.travel_feed if raised else speed_of(move, settings)
        result.append(60 * distance(last, (move.x, move.y)) / speed + move.pause)
        last = (move.x, move.y)
    return result


def _turn(a: Point, b: Point, c: Point) -> float:
    """Mudança de direção em ``b``, em radianos e sem sinal."""
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
    return abs(math.atan2(ux * vy - uy * vx, ux * vx + uy * vy))


def _corners(moves: List[Move]) -> List[Tuple[int, Point, Point, Point]]:
    """Encontros de dois cortes: índice do primeiro e os três pontos."""
    points = [HOME] + [(m.x, m.y) for m in moves]
    return [
        (i, points[i], points[i + 1], points[i + 2])
        for i in range(len(moves) - 1)
        if moves[i].kind == "cut" and moves[i + 1].kind == "cut"
    ]


class _Waste:
    """Responde se um ponto cai na sobra: fora das peças ou dentro de um furo."""

    def __init__(self, contours: Sequence[Contour]) -> None:
        """Guarda as caixas, que descartam quase todas as peças."""
        self.contours = contours
        self.boxes = np.asarray([bounds([c]) for c in contours])

    def has(self, p: Point) -> bool:
        """Confere um ponto."""
        b = self.boxes
        near = (
            (b[:, 0] <= p[0])
            & (b[:, 2] >= p[0])
            & (b[:, 1] <= p[1])
            & (b[:, 3] >= p[1])
        )
        hits = (
            point_in_polygon(p, self.contours[i].points) for i in np.nonzero(near)[0]
        )
        return sum(hits) % 2 == 0


def _loop(
    before: Point, corner: Point, after: Point, size: float
) -> Tuple[Point, Point]:
    """Pontas da alça: em frente pelo lado que chega e atrás do que sai."""
    a, b = distance(before, corner), distance(corner, after)
    x, y = corner
    return (
        (x + (x - before[0]) * size / a, y + (y - before[1]) * size / a),
        (x - (after[0] - x) * size / b, y - (after[1] - y) * size / b),
    )


def _add_loops(
    moves: List[Move], contours: Sequence[Contour], settings: JobSettings
) -> List[Move]:
    """Faz o fio passar da quina, dar a volta na sobra e entrar no outro lado.

    Reason: o meio do fio anda atrasado. Virando em cima da quina ele a
    arredonda e fica parado ali; passando reto, os dois lados saem inteiros.
    """
    gap = settings.min_gap
    points = [HOME] + [(m.x, m.y) for m in moves]
    drawn = [segments_of(c.points, True) for c in contours]
    lines = np.vstack([segments_of(points, False)] + drawn)
    waste, loops = _Waste(contours), {}
    for i, a, b, c in _corners(moves):
        if not _SOFTEST <= _turn(a, b, c) <= _SHARPEST:
            continue
        for size in (settings.overcut, settings.overcut / 2):
            # Reason: menor que isso, a alça inteira seria só contato.
            if size < 2.5 * gap:
                break
            one, two = _loop(a, b, c, size)
            middle = ((one[0] + two[0]) / 2, (one[1] + two[1]) / 2)
            if not all(waste.has(p) for p in (one, middle, two)):
                break
            t = 2 * gap / size
            near = [(b[0] + (p[0] - b[0]) * t, b[1] + (p[1] - b[1]) * t)
                    for p in (one, two)]  # fmt: skip
            legs = segments_of([near[0], one, two, near[1]], False)
            if is_free(legs, lines, gap):
                loops[i] = [one, two, b]
                whole = segments_of([b, one, two, b], False)
                lines = np.vstack([lines, whole])
                break
    result: List[Move] = []
    for i, move in enumerate(moves):
        result.append(move)
        for n, (x, y) in enumerate(loops.get(i, [])):
            # Reason: espera na sobra, onde o calor parado não marca a peça.
            result.append(Move("lead", x, y, pause=0 if n else settings.overcut_pause))
    return result


def _add_end_overcuts(
    moves: List[Move], contours: Sequence[Contour], settings: JobSettings
) -> List[Move]:
    """No fim de cada contorno, segue em frente, espera e só então sai.

    Reason: além de fechar o corte no meio do fio, a saída começa afastada da
    entrada, e a borda não cola.
    """
    gap, size = settings.min_gap, settings.overcut
    points = [HOME] + [(m.x, m.y) for m in moves]
    drawn = [segments_of(c.points, True) for c in contours]
    lines = np.vstack([segments_of(points, False)] + drawn)
    waste = _Waste(contours)
    result: List[Move] = []
    for i, move in enumerate(moves):
        if not (i and move.out and move.kind == "lead" and moves[i - 1].kind == "cut"):
            result.append(move)
            continue
        a, b, c = points[i - 1], points[i], points[i + 1]
        tip = _loop(a, b, c, size)[0]
        back = distance(tip, c)
        fits = size >= 2.5 * gap and back > 2.5 * gap and waste.has(tip)
        fits = fits and _turn(b, tip, c) < _SHARPEST
        if fits:
            s, t = 2 * gap / size, 1 - 2 * gap / back
            near = (b[0] + (tip[0] - b[0]) * s, b[1] + (tip[1] - b[1]) * s)
            far = (tip[0] + (c[0] - tip[0]) * t, tip[1] + (c[1] - tip[1]) * t)
            others = np.delete(lines, i, axis=0)
            fits = is_free(segments_of([near, tip, far], False), others, gap)
        if fits:
            result.append(Move("lead", *tip, pause=settings.overcut_pause))
            result.append(move)
        else:
            # Reason: numa curva, seguir reto raspa a peça; a própria saída faz
            # o avanço, e a espera é na ponta dela.
            result.append(replace(move, pause=settings.overcut_pause))
    return result


def _add_pauses(moves: List[Move], seconds: float) -> List[Move]:
    """Espera o meio do fio chegar, nas quinas que não têm alça."""
    result = list(moves)
    for i, a, b, c in _corners(moves):
        if _turn(a, b, c) >= _PAUSED:
            result[i] = replace(moves[i], pause=seconds)
    return result


def _inside(a: Point, b: Point, box: Box) -> Optional[Tuple[float, float]]:
    """Trecho de um segmento dentro de uma caixa, de 0 a 1; None se não há."""
    low, high = 0.0, 1.0
    for k in (0, 1):
        d = b[k] - a[k]
        if abs(d) < 1e-12:
            if not box[k] <= a[k] <= box[k + 2]:
                return None
            continue
        ends = sorted(((box[k] - a[k]) / d, (box[k + 2] - a[k]) / d))
        low, high = max(low, ends[0]), min(high, ends[1])
    return (low, high) if low < high else None


def _speed_up(moves: List[Move], block: Box) -> List[Move]:
    """Separa os deslocamentos fora da placa, que podem ser rápidos."""
    box = (block[0] - _MARGIN, block[1] - _MARGIN,
           block[2] + _MARGIN, block[3] + _MARGIN)  # fmt: skip
    result: List[Move] = []
    last = HOME
    for move in moves:
        end = (move.x, move.y)
        if move.kind != "travel":
            result.append(move)
        else:
            span = _inside(last, end, box)
            marks = [(1.0, True)]
            if span:
                marks = [(span[0], True), (span[1], False), (1.0, True)]
            done = 0.0
            for t, fast in marks:
                if t - done > 1e-6:
                    x = last[0] + (end[0] - last[0]) * t
                    y = last[1] + (end[1] - last[1]) * t
                    result.append(replace(move, x=x, y=y, fast=fast))
                    done = t
        last = end
    return result
