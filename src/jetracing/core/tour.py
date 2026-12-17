"""Trajeto por uma árvore de corredores: o fio nunca cruza o próprio caminho.

Cada peça é ligada por um ramo a uma árvore que começa no X0 Y0 e só passa pela
sobra do material. O fio percorre o contorno dessa árvore: vai por um lado de
cada ramo e volta pelo outro. Como é uma curva simples, ele não se cruza, e a
grossura dos ramos garante a distância entre a ida e a volta.
"""

import math
from dataclasses import replace
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pyclipper

from .clearspace import World, lead_directions
from .geometry import Contour, Point, distance
from .nesting import Node
from .planner import HOME, Move, NoPath, ring_from, violations
from .router import simplify_ring
from .settings import JobSettings

_SCALE = 10000.0
_THICK = 0.54  # Meia grossura do ramo, em relação à distância das peças.
_REACH = 1.2  # Comprimento da entrada, em relação à distância do eixo do ramo.
_EDGE = math.radians(62.5)

Step = Tuple[str, Point, bool]  # Tipo do movimento, destino e se é saída.


class _Level:
    """Uma folga possível e as regiões onde o eixo de um ramo não pode passar."""

    def __init__(self, clearance: float, parts: Sequence[Contour]) -> None:
        """Prepara os obstáculos.

        Args:
            clearance (float): Distância entre o fio e as peças.
            parts (Sequence[Contour]): Peças.
        """
        self.half = clearance * _THICK
        self.axis = clearance + self.half
        self.world = World(self.axis)
        self.world.add_parts(parts)


class _Tree:
    """Pontos da árvore, com a meia grossura do ramo de cada um."""

    def __init__(self, gap: float) -> None:
        """Começa vazia.

        Args:
            gap (float): Distância mínima.
        """
        self.gap = gap
        self.branches: List[Tuple[List[Point], float]] = []
        self.points = np.zeros((0, 2))
        self.halves = np.zeros(0)
        self.goals = np.zeros((0, 2))

    def add(self, path: List[Point], half: float) -> None:
        """Acrescenta um ramo, da ponta até a árvore.

        Args:
            path (List[Point]): Eixo do ramo.
            half (float): Meia grossura.
        """
        first = not self.branches
        self.branches.append((path, half))
        dense = np.asarray(sample(path, half))
        # Reason: emendar junto da ponta atrapalharia a entrada da peça.
        away = np.hypot(dense[:, 0] - path[0][0], dense[:, 1] - path[0][1])
        usable = away > 3 * half + 2 * self.gap
        if first:
            root = np.hypot(dense[:, 0] - path[-1][0], dense[:, 1] - path[-1][1])
            usable &= root > 3 * half + 2 * self.gap
        if not usable.any():
            usable[len(usable) // 2] = True
        self.points = np.vstack([self.points, dense[usable]])
        skip = max(1, int(1.5 / half))
        self.goals = np.vstack([self.goals, dense[usable][::skip]])
        self.halves = np.concatenate([self.halves, np.full(int(usable.sum()), half)])

    def joined(self, path: List[Point], level: _Level) -> List[Point]:
        """Encurta um ramo novo no primeiro lugar em que encontra a árvore.

        Args:
            path (List[Point]): Caminho da peça até a árvore.
            level (_Level): Folga do ramo.

        Returns:
            List[Point]: Ramo que só toca a árvore no fim.
        """
        done = [path[0]]
        for a, b in zip(path, path[1:]):
            for p in sample([a, b], level.half)[1:]:
                gaps = np.hypot(self.points[:, 0] - p[0], self.points[:, 1] - p[1])
                close = gaps - self.halves - level.half - self.gap * 1.1
                k = int(np.argmin(close))
                if close[k] <= 0:
                    goal = (float(self.points[k, 0]), float(self.points[k, 1]))
                    if level.world.router.is_clear(p, goal):
                        return done + [p, goal]
            done.append(b)
        return done


def sample(path: Sequence[Point], step: float) -> List[Point]:
    """Divide um caminho em pontos próximos.

    Args:
        path (Sequence[Point]): Caminho.
        step (float): Distância máxima entre pontos.

    Returns:
        List[Point]: Pontos, incluindo os originais.
    """
    result = [path[0]]
    for a, b in zip(path, path[1:]):
        count = max(1, int(math.ceil(distance(a, b) / step)))
        for k in range(1, count + 1):
            t = k / count
            result.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return result


class TourPlanner:
    """Planeja o corte de peças fechadas sem recuar o fio."""

    def __init__(self, settings: JobSettings, careful: bool = False) -> None:
        """Inicializa o planejador.

        Args:
            settings (JobSettings): Configurações validadas.
            careful (bool): Se confere o trajeto a cada peça ligada e troca a
                entrada que não servir. Mais lento; para peças apertadas.
        """
        self.careful = careful
        self.gap = settings.min_gap
        longest = settings.lead_length / (_REACH * (1 + _THICK))
        # Reason: a ida e a volta de um ramo ficam a duas meias grossuras.
        apart = settings.lead_gap / (2 * _THICK)
        largest = max(2 * self.gap, min(longest, 10.0), apart)
        middle = math.sqrt(largest * self.gap)
        self.sizes = [largest, middle, self.gap * 1.05]
        self.moves: List[Move] = []
        self.changed_entries = 0
        self.levels: List[_Level] = []
        self.tree = _Tree(self.gap)
        self.entries: Dict[int, Tuple[int, Point]] = {}
        self._positive = True
        self._parts: Sequence[Contour] = []

    def run(self, nodes: Sequence[Node]) -> None:
        """Corta todas as peças e volta ao X0 Y0.

        Args:
            nodes (Sequence[Node]): Peças fechadas (sem os furos).

        Raises:
            NoPath: Se alguma peça não puder ser alcançada.
        """
        parts = [n.contour for n in nodes]
        self.levels = [_Level(size, parts) for size in self.sizes]
        self._positive = min(min(p) for c in parts for p in c.points) >= 0
        self._parts = parts
        self._prepare(parts)
        self._grow(parts)
        self._walk(parts)

    def _prepare(self, parts: Sequence[Contour]) -> None:
        """Passo extra antes de ligar as peças; aqui não há nenhum."""

    def _linked(self, k: int) -> Set[int]:
        """Peças cortadas junto com a indicada, inclusive ela."""
        return {k}

    def _ring(self, part: Contour, k: int, index: int) -> List[Step]:
        """Movimentos que cortam uma peça a partir de um vértice."""
        # Reason: no sentido horário, o avanço no fim do corte cai do lado da
        # saída; no outro, ele cruzaria a linha de entrada.
        if part.clockwise is None:
            part = replace(part, clockwise=True)
        return [
            ("cut" if n else "lead", point, False)
            for n, point in enumerate(ring_from(part, index))
        ]

    def _tips(self, part: Contour, level: _Level) -> List[Tuple[int, Point]]:
        """Vértices por onde dá para entrar e a ponta do ramo de cada um.

        Args:
            part (Contour): Peça.
            level (_Level): Folga.

        Returns:
            List[tuple]: Vértice e ponta, na ordem dos vértices.
        """
        count = len(part.points)
        forced = part.start_index
        step = max(1, count // 60)
        wanted = list(range(0, count, step))
        if forced is not None and forced not in wanted:
            wanted.append(forced)
        found: List[Tuple[int, Point]] = []
        size = level.axis * _REACH
        for i in wanted:
            angles, _ = lead_directions(part, i, True, _EDGE)
            x, y = part.points[i]
            found += [
                (i, (x + math.cos(a) * size, y + math.sin(a) * size))
                for a in angles[:5]
            ]
        if not found:
            return []
        ok = level.world.free(np.asarray([tip for _, tip in found]))
        free = [item for item, good in zip(found, ok) if good]
        mine = [item for item in free if item[0] == forced]
        return mine or free

    def _grow(self, parts: Sequence[Contour]) -> None:
        """Liga as peças à árvore, sempre a mais próxima primeiro.

        Args:
            parts (Sequence[Contour]): Peças.

        Raises:
            NoPath: Se sobrar alguma peça sem ligação.
        """
        options: Dict[Tuple[int, int], List[Tuple[int, Point]]] = {}

        def tips(n: int, k: int) -> List[Tuple[int, Point]]:
            # Reason: quase sempre basta a primeira folga, e de poucas peças.
            if (n, k) not in options:
                options[n, k] = self._tips(parts[k], self.levels[n])
            return options[n, k]

        tightest = len(self.levels) - 1
        best = np.full(len(parts), np.inf)
        spots = [
            np.asarray([t for _, t in row] or [HOME])
            for row in (tips(tightest, k) for k in range(len(parts)))
        ]
        pending: Set[int] = set(range(len(parts)))
        fresh = np.asarray([HOME])
        while pending:
            for k in pending:
                gaps = np.hypot(
                    spots[k][:, 0, None] - fresh[None, :, 0],
                    spots[k][:, 1, None] - fresh[None, :, 1],
                )
                best[k] = min(best[k], float(gaps.min()))
            for k in sorted(pending, key=lambda i: best[i]):
                if any(
                    self._connect(k, level, tips(n, k))
                    for n, level in enumerate(self.levels)
                ):
                    break
            else:
                raise NoPath(len(pending))
            pending -= self._linked(k)
            forced = parts[k].start_index
            self.changed_entries += forced is not None and forced != self.entries[k][0]
            fresh = np.asarray(sample(self.tree.branches[-1][0], 2.0))

    def _connect(self, k: int, level: _Level, tips: List[Tuple[int, Point]]) -> bool:
        """Tenta ligar uma peça à árvore com uma certa folga."""
        goals = self.tree.goals
        if not self.tree.branches:
            # Reason: com a raiz um pouco para dentro da mesa, a saída e a volta
            # não usam coordenadas negativas, que podem bater no fim de curso.
            inside = 1.8 * level.half / math.sqrt(2) if self._positive else 0.0
            goals = np.asarray([(HOME[0] + inside, HOME[1] + inside)])
        if not tips:
            return False
        ends = np.asarray([tip for _, tip in tips])
        gaps = np.hypot(
            ends[:, 0, None] - goals[None, :, 0], ends[:, 1, None] - goals[None, :, 1]
        )
        # Reason: a ponta mais próxima pode estar do lado errado de outra peça.
        order = np.argsort(gaps.min(axis=1))
        choices = list(order[:3]) + list(order[3 :: max(1, len(order) // 4)])
        for i in list(order) if self.careful else choices:
            goal = goals[int(np.argmin(gaps[i]))]
            end = (float(goal[0]), float(goal[1]))
            route = level.world.route(tips[i][1], end)
            if not route:
                continue
            path = [tips[i][1]] + route
            if self.tree.branches:
                path = self.tree.joined(path, level)
            if len(path) < 2:
                continue
            tree = self.tree
            before = (list(tree.branches), tree.points, tree.halves, tree.goals)
            tree.add(path, level.half)
            self.entries[k] = tips[i]
            if not self.careful or self._works():
                return True
            tree.branches, tree.points, tree.halves, tree.goals = before
            del self.entries[k]
        return False

    def _works(self) -> bool:
        """Confere se as peças já ligadas dão um trajeto válido."""
        try:
            self._walk(self._parts)
        except NoPath:
            return False
        return not violations(self.moves, self.gap)

    def _outline(self) -> List[Point]:
        """Contorno da árvore engrossada.

        Returns:
            List[Point]: Curva simples e fechada.

        Raises:
            NoPath: Se a árvore não formar uma região só.
        """
        shapes = []
        for path, half in self.tree.branches:
            tool = pyclipper.PyclipperOffset(2.0, half * 0.01 * _SCALE)
            line = [(int(round(x * _SCALE)), int(round(y * _SCALE))) for x, y in path]
            tool.AddPath(line, pyclipper.JT_ROUND, pyclipper.ET_OPENROUND)
            shapes += tool.Execute(half * _SCALE)
        # Reason: engordar e emagrecer arredonda as emendas, onde a ida e a
        # volta ficariam próximas demais.
        fill = self.gap * 0.5 * _SCALE
        for size in (fill, -fill):
            tool = pyclipper.PyclipperOffset(2.0, self.gap * 0.01 * _SCALE)
            union = pyclipper.SimplifyPolygons(shapes, pyclipper.PFT_NONZERO)
            tool.AddPaths(union, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
            shapes = tool.Execute(size)
        outer = [s for s in shapes if pyclipper.Orientation(s)]
        if len(outer) != 1:
            raise NoPath(0)
        ring = [(x / _SCALE, y / _SCALE) for x, y in outer[0]]
        return simplify_ring(ring, self.gap * 0.02)

    def _walk(self, parts: Sequence[Contour]) -> None:
        """Percorre o contorno da árvore, entrando em cada peça.

        Args:
            parts (Sequence[Contour]): Peças.

        Raises:
            NoPath: Se a ponta de algum ramo tiver sido coberta por outro.
        """
        self.moves = []
        ring = _Ring(self._outline())
        first = self.tree.branches[0]
        stops: List[Tuple[float, float, Optional[int]]] = []
        for k, (index, tip) in self.entries.items():
            half = next(h for path, h in self.tree.branches if path[0] == tip)
            spot = parts[k].points[index]
            stops.append(ring.opening(tip, spot, half) + (k,))
        back, root = first[0][-2], first[0][-1]
        away = HOME
        if root == HOME:
            away = (2 * HOME[0] - back[0], 2 * HOME[1] - back[1])
        start, end = ring.opening(root, away, first[1])
        stops.sort(key=lambda s: (s[0] - end) % ring.length)
        self._go("travel", ring.at(end))
        here = end
        for left, right, k in stops:
            if (left - here) % ring.length > (start - here) % ring.length + 1e-6:
                raise NoPath(0)  # Duas pontas sobrepostas.
            self._follow(ring.between(here, left))
            for step in self._ring(parts[k], k, self.entries[k][0]):
                self._go(*step)
            self._go("lead", ring.at(right), True)
            here = right
        for point in ring.between(here, start) + [HOME]:
            self._go("travel", point, True)

    def _follow(self, points: List[Point]) -> None:
        """Desloca por uma sequência de pontos."""
        for point in points:
            self._go("travel", point)

    def _go(self, kind: str, point: Point, out: bool = False) -> None:
        """Acrescenta um movimento, ignorando os de comprimento zero."""
        last = (self.moves[-1].x, self.moves[-1].y) if self.moves else HOME
        if distance(last, point) > 1e-6:
            self.moves.append(Move(kind, point[0], point[1], out=out))


class _Ring:
    """Curva fechada em que cada posição é um comprimento percorrido."""

    def __init__(self, points: List[Point]) -> None:
        """Mede a curva.

        Args:
            points (List[Point]): Curva sem repetir o primeiro ponto.
        """
        self.points = np.asarray(points + [points[0]])
        steps = np.hypot(*np.diff(self.points, axis=0).T)
        self.marks = np.concatenate([[0.0], np.cumsum(steps)])
        self.length = float(self.marks[-1])

    def at(self, position: float) -> Point:
        """Ponto numa posição.

        Args:
            position (float): Comprimento percorrido.

        Returns:
            Point: Ponto.
        """
        s = position % self.length
        x = np.interp(s, self.marks, self.points[:, 0])
        return float(x), float(np.interp(s, self.marks, self.points[:, 1]))

    def between(self, start: float, end: float) -> List[Point]:
        """Pontos de uma posição até outra.

        Args:
            start (float): Início (não incluído).
            end (float): Fim.

        Returns:
            List[Point]: Pontos.
        """
        s, size = start % self.length, (end - start) % self.length
        ahead = (self.marks[:-1] - s) % self.length
        order = np.argsort(ahead)
        inner = [
            (float(self.points[i, 0]), float(self.points[i, 1]))
            for i in order
            if 1e-3 < ahead[i] < size - 1e-3
        ]
        return inner + [self.at(end)]

    def opening(self, tip: Point, toward: Point, half: float) -> Tuple[float, float]:
        """Abertura na ponta de um ramo, por onde o fio sai e entra.

        Args:
            tip (Point): Ponta do ramo.
            toward (Point): Para onde a ponta aponta.
            half (float): Meia grossura do ramo.

        Returns:
            tuple: Posições antes e depois da ponta.
        """
        size = distance(tip, toward)
        ux, uy = (toward[0] - tip[0]) / size, (toward[1] - tip[1]) / size
        rel = self.points - np.asarray(tip)
        along = rel[:, 0] * ux + rel[:, 1] * uy
        side = rel[:, 1] * ux - rel[:, 0] * uy
        # Reason: outro ramo pode cobrir parte da ponta; vale o último lugar em
        # que a linha até a peça sai da região percorrida.
        i = np.nonzero((side[:-1] < 0) != (side[1:] < 0))[0]
        t = side[i] / (side[i] - side[i + 1])
        out = along[i] + t * (along[i + 1] - along[i])
        good = np.nonzero((out > 0) & (out < size))[0]
        if not len(good):
            raise NoPath(0)
        k = good[int(np.argmax(out[good]))]
        step = self.marks[i[k] + 1] - self.marks[i[k]]
        middle = float(self.marks[i[k]] + t[k] * step)
        reach = half * math.pi / 2
        return (middle - reach) % self.length, (middle + reach) % self.length
