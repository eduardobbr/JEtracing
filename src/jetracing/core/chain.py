"""Corte em corrente: passa para a peça vizinha no meio do corte.

Ao chegar a uma quina com outra peça por perto, o fio segue até ela, corta o
contorno inteiro, volta e continua de onde parou. Assim, peças empilhadas têm
as laterais cortadas numa subida só, e o deslocamento é quase só o vão entre
elas. O caminho do X0 Y0 até o conjunto é o de ``TourPlanner``.
"""

import math
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .bridges import Bridge, Spot, find_bridges
from .geometry import Contour, Point, signed_area
from .settings import JobSettings
from .tour import Step, TourPlanner


class ChainPlanner(TourPlanner):
    """Planeja peças fechadas ligadas umas às outras por passagens curtas."""

    def __init__(self, settings: JobSettings, longest: float = math.inf) -> None:
        """Inicializa o planejador.

        Args:
            settings (JobSettings): Configurações validadas.
            longest (float): Maior passagem entre peças, em mm.
        """
        super().__init__(settings)
        self._longest = longest
        self._apart = settings.lead_gap
        self._links: Dict[int, List[Tuple[Spot, Bridge]]] = {}

    def _prepare(self, parts: Sequence[Contour]) -> None:
        """Escolhe as passagens e impede que outros caminhos as cruzem."""
        self._links = {k: [] for k in range(len(parts))}
        tracks: List[Contour] = []
        for bridge in find_bridges(parts, self.gap, self._longest, self._apart):
            for k, spot in zip(bridge.parts, bridge.spots):
                self._links[k].append((spot, bridge))
            tracks += [Contour(p, False) for p in (bridge.straight, bridge.aside)]
        for level in self.levels:
            level.world.add_parts(tracks)

    def _linked(self, k: int) -> Set[int]:
        """Peças cortadas junto com a indicada, inclusive ela."""
        found, todo = {k}, [k]
        while todo:
            for _, bridge in self._links[todo.pop()]:
                fresh = set(bridge.parts) - found
                found |= fresh
                todo += fresh
        return found

    def _ring(self, part: Contour, k: int, index: int) -> List[Step]:
        """Contorno da peça, com o desvio até as vizinhas."""
        steps: List[Step] = [("lead", part.points[index], False)]
        # Reason: pilha própria; uma fila de centenas de peças estouraria a
        # recursão do Python. Cada item é uma peça com o corte em andamento e o
        # caminho de volta à anterior.
        stack = [(k, iter(self._laps(k, (index, 0.0), None)), [])]
        while stack:
            here, laps, back = stack[-1]
            lap = next(laps, None)
            if lap is None:
                stack.pop()
                steps += _hop(back, True)
                continue
            point, bridge = lap
            if bridge is None:
                steps.append(("cut", point, False))
                continue
            go, back = bridge.straight, bridge.aside[::-1]
            if bridge.parts[0] != here:
                go, back = back, go
            steps += _hop(go)
            side = 1 if bridge.parts[0] == here else 0
            other = bridge.parts[side]
            rest = iter(self._laps(other, bridge.spots[side], bridge))
            stack.append((other, rest, back))
        return steps

    def _laps(
        self, k: int, start: Spot, origin: Optional[Bridge]
    ) -> List[Tuple[Point, Optional[Bridge]]]:
        """Uma volta na peça: pontos a cortar e passagens a seguir.

        Args:
            k (int): Peça.
            start (Spot): Onde a volta começa e termina.
            origin (Optional[Bridge]): Passagem por onde o fio chegou.

        Returns:
            List[tuple]: Ponto e passagem; sem passagem, o ponto é cortado.
        """
        part = self._parts[k]
        stops: Dict[Spot, Point] = {(i, 0.0): p for i, p in enumerate(part.points)}
        doors: Dict[Spot, Bridge] = {}
        for spot, bridge in self._links[k]:
            stops.setdefault(spot, bridge.ends[0 if bridge.parts[0] == k else 1])
            if bridge is not origin:
                doors[spot] = bridge
        order = sorted(stops)
        clockwise = True if part.clockwise is None else part.clockwise
        # Reason: no sentido horário, a ida e a volta das passagens não se cruzam.
        if clockwise != (signed_area(part.points) < 0):
            order.reverse()
        first = order.index(start)
        laps: List[Tuple[Point, Optional[Bridge]]] = []
        for spot in order[first + 1 :] + order[: first + 1]:
            laps.append((stops[spot], None))
            if spot in doors:
                laps.append((stops[spot], doors[spot]))
        return laps


def _hop(path: List[Point], out: bool = False) -> List[Step]:
    """Movimentos de uma passagem; as pontas tocam as peças.

    Reason: a volta é uma saída, mas termina em outra peça, a que o fio precisa
    chegar na velocidade de corte.
    """
    last = len(path) - 1
    return [
        ("lead" if i in (1, last) else "travel", point, out and i < last)
        for i, point in enumerate(path)
        if i
    ]
