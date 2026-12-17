"""Ordem de corte e trajeto do fio, sem passar duas vezes no mesmo lugar.

Regras, quando o fio não recua:

* Fora do contorno que está sendo cortado, o fio nunca fica a menos de
  ``min_gap`` de uma peça nem de um lugar por onde já passou.
* O fio nunca entra numa peça; por isso os furos não são cortados.
* A única coincidência é o ponto em que o contorno começa e termina, sem o
  qual a peça não se soltaria.
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .clearspace import World, is_free, lead_directions, near_box, segment_gaps, trimmed
from .geometry import Contour, Point, bounds, distance, signed_area
from .nesting import Node
from .router import segments_of
from .settings import JobSettings

HOME: Point = (0.0, 0.0)
_PREFERRED = 2.0  # Distância das peças quando há espaço de sobra, em mm.
_CONTACT = 2.0  # Trecho de contato com o contorno, em múltiplos de min_gap.
_APART = math.pi / 4 - 1e-6


class NoPath(ValueError):
    """Não existe caminho que respeite a distância mínima."""


@dataclass
class Move:
    """Movimento até (x, y).

    ``kind``: ``cut`` (contorno), ``lead`` (entrada ou saída), ``travel``
    (deslocamento com o fio no plano), ``tab`` (desvio de uma micro-ponte) ou
    ``rapid`` (fio recuado). ``fast`` marca
    o deslocamento fora do isopor; ``out``, uma saída; ``pause`` é a espera, em segundos, no fim.
    """

    kind: str
    x: float
    y: float
    fast: bool = False
    pause: float = 0.0
    out: bool = False


def _spread(a: float, b: float) -> float:
    """Ângulo entre duas direções."""
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def _segment(a: Point, b: Point) -> np.ndarray:
    """Segmento como matriz 1 x 4."""
    return np.asarray([[a[0], a[1], b[0], b[1]]], dtype=float)


def ring_from(contour: Contour, start: int) -> List[Point]:
    """Pontos de um contorno percorrido uma única vez.

    Args:
        contour (Contour): Contorno.
        start (int): Vértice inicial; se aberto, uma das pontas.

    Returns:
        List[Point]: Pontos na ordem de corte; se fechado, repete o primeiro.
    """
    pts = list(contour.points)
    if contour.closed:
        pts = pts[start:] + pts[:start]
        clockwise = signed_area(pts) < 0
        if contour.clockwise is not None and contour.clockwise != clockwise:
            pts = [pts[0]] + pts[:0:-1]
        pts.append(pts[0])
    elif start != 0:
        pts.reverse()
    return pts


class Planner:
    """Transforma contornos em movimentos."""

    def __init__(
        self, settings: JobSettings, reserve: bool = True, tight: bool = False
    ) -> None:
        """Inicializa o planejador.

        Args:
            settings (JobSettings): Configurações validadas.
            reserve (bool): Se guarda espaço em volta do X0 Y0 para a volta.
            tight (bool): Se usa só a distância mínima, o que cabe em menos
                espaço.
        """
        self.settings = settings
        self.gap = settings.min_gap
        self.lead = max(settings.lead_length, 3 * self.gap)
        largest = max(self.gap, min(_PREFERRED, self.lead / 1.5))
        middle = math.sqrt(largest * self.gap)
        sizes = [self.gap] if tight else [largest, middle, self.gap]
        self.reserve = reserve
        self.moves: List[Move] = []
        self.position: Point = HOME
        self.changed_entries = 0
        self.worlds = [World(size) for size in sizes]
        self._parts: List[Contour] = []
        self._pieces: List[List[Point]] = []
        self._lines = np.zeros((0, 4))

    def _go(self, kind: str, point: Point, out: bool = False) -> None:
        """Acrescenta um movimento, ignorando os de comprimento zero."""
        if distance(self.position, point) > 1e-6:
            self.moves.append(Move(kind, point[0], point[1], out=out))
            self.position = point

    # Escolha da entrada -----------------------------------------------------

    def _candidates(self, contour: Contour, outside: bool) -> List[int]:
        """Vértices por onde começar, do preferido ao menos conveniente."""
        count = len(contour.points)
        if contour.closed:
            options = [
                i for i in range(count) if lead_directions(contour, i, outside)[0]
            ]
        else:
            options = [0, count - 1]
        options.sort(key=lambda i: distance(self.position, contour.points[i]))
        # Reason: em curvas com centenas de pontos, uma amostra basta.
        step = max(1, len(options) // 24)
        options = options[:8] + options[8::step]
        forced = contour.start_index
        if forced is not None and (contour.closed or forced in (0, count - 1)):
            options = [forced] + [i for i in options if i != forced]
        return options

    def _tip(self, at: Point, angle: float, length: float) -> Point:
        """Ponta da entrada ou saída."""
        return at[0] + math.cos(angle) * length, at[1] + math.sin(angle) * length

    def _lead_is_free(self, at: Point, tip: Point) -> bool:
        """Confere a entrada contra tudo, fora o trecho de contato."""
        t = min(_CONTACT * self.gap / distance(at, tip), 1.0)
        near = (at[0] + (tip[0] - at[0]) * t, at[1] + (tip[1] - at[1]) * t)
        return is_free(_segment(near, tip), self._lines, self.gap)

    def _leads(
        self,
        world: World,
        contour: Contour,
        index: int,
        outside: bool,
        length: Optional[float] = None,
    ) -> List[Tuple[float, Point]]:
        """Entradas ou saídas possíveis num vértice.

        Args:
            world (World): Regiões proibidas.
            contour (Contour): Contorno.
            index (int): Vértice.
            outside (bool): Se a sobra fica do lado de fora.
            length (float): Comprimento; None calcula pelo espaço.

        Returns:
            List[tuple]: Direção e ponta, da melhor para a pior.
        """
        at = contour.points[index]
        angles, _ = lead_directions(contour, index, outside)
        if not angles:
            return []
        if length is None:
            length = self.lead if world is self.worlds[0] else 0.0
        length = max(length, world.clearance * 1.5)
        tips = [self._tip(at, a, length) for a in angles]
        ok = world.free(np.asarray(tips))
        found = [(a, p) for a, p, good in zip(angles, tips, ok) if good]
        found = [(a, p) for a, p in found if self._lead_is_free(at, p)]
        # Reason: coordenadas negativas podem bater no fim de curso.
        return sorted(found, key=lambda item: min(item[1]) < 0)

    # Corte sem recuo ------------------------------------------------------------

    def _commit(self, worlds: List[World], piece: List[Point], trim: str) -> None:
        """Registra um caminho percorrido como região proibida.

        Args:
            worlds (List[World]): Mundos a atualizar.
            piece (List[Point]): Caminho.
            trim (str): ``end`` deixa a ponta final livre, para o fio sair
                dela; ``start`` faz o mesmo com o X0 Y0.
        """
        for world in worlds:
            size = world.clearance * 1.25
            path = piece
            if trim == "end":
                path = trimmed(piece[::-1], size)
            elif trim == "start":
                path = trimmed(piece, size)
            world.add(path, False)

    def _try_item(self, node: Node, index: int) -> bool:
        """Tenta cortar uma peça começando num vértice.

        Args:
            node (Node): Peça.
            index (int): Vértice de entrada.

        Returns:
            bool: True se cortou; senão nada muda.
        """
        contour = node.contour
        last = index
        if not contour.closed:
            last = len(contour.points) - 1 - index
        for world in self.worlds:
            entries = self._leads(world, contour, index, True)
            for angle, tip in entries[:3]:
                exits = self._leads(world, contour, last, True)
                if contour.closed:
                    exits = [e for e in exits if _spread(e[0], angle) >= _APART]
                route = world.route(self.position, tip) if exits else None
                if route is None:
                    continue
                piece = [self.position] + route + [contour.points[index]]
                if self._finish_item(contour, piece, index, last, angle):
                    return True
        return False

    def _finish_item(
        self, contour: Contour, piece: List[Point], index: int, last: int, angle: float
    ) -> bool:
        """Reserva o caminho de chegada e procura uma saída livre."""
        worlds = [w.copy() for w in self.worlds]
        first = not self._pieces
        self._commit(worlds, piece, "start" if first else "")
        if first and self.reserve:
            for world in worlds:
                world.add([HOME, (1e-3, 0.0)], False, 2.2)
        before = self._lines
        self._lines = np.vstack([before, segments_of(piece, False)])
        old, self.worlds = self.worlds, worlds
        for world in worlds:
            exits = [
                e
                for e in self._leads(world, contour, last, True)
                if not contour.closed or _spread(e[0], angle) >= _APART
            ]
            if not exits:
                continue
            tip = max(exits, key=lambda e: _spread(e[0], angle))[1]
            for point in piece[1:-2]:
                self._go("travel", point)
            if len(piece) > 2:
                self._go("travel", piece[-2])
            self._go("lead", piece[-1])
            self._cut(contour, index)
            self._go("lead", tip, True)
            out = [contour.points[last], tip]
            self._commit(worlds, out, "end")
            self._pieces += [piece, out]
            self._lines = np.vstack([self._lines, segments_of(out, False)])
            return True
        self._lines, self.worlds = before, old
        return False

    def _cut(self, contour: Contour, start: int) -> None:
        """Percorre o contorno uma única vez."""
        for point in ring_from(contour, start):
            self._go("cut", point)

    def run(self, nodes: Sequence[Node]) -> None:
        """Corta todas as peças e volta ao X0 Y0.

        Args:
            nodes (Sequence[Node]): Peças (sem os furos).

        Raises:
            NoPath: Se alguma peça não puder ser alcançada.
        """
        self._parts = [n.contour for n in nodes]
        self._lines = np.vstack([segments_of(c.points, c.closed) for c in self._parts])
        for world in self.worlds:
            world.add_parts(self._parts)
        pending = list(nodes)
        while pending:
            for node in sorted(pending, key=self._distance_to):
                options = self._candidates(node.contour, True)
                done = next((i for i in options if self._try_item(node, i)), None)
                if done is not None:
                    forced = node.contour.start_index
                    self.changed_entries += forced is not None and forced != done
                    pending.remove(node)
                    break
            else:
                raise NoPath(len(pending))
        self._return_home()

    def _distance_to(self, node: Node) -> float:
        """Distância da posição atual até a peça, pelos vértices."""
        pts = np.asarray(node.contour.points)
        x, y = self.position
        return float(np.hypot(pts[:, 0] - x, pts[:, 1] - y).min())

    def _return_home(self) -> None:
        """Volta ao X0 Y0 por um caminho ainda não usado."""
        for old in self.worlds:
            world = World(old.clearance)
            world.add_parts(self._parts)
            for piece in self._pieces[1:-1]:
                world.add(piece, False)
            self._commit([world], self._pieces[0], "start")
            self._commit([world], self._pieces[-1], "end")
            route = world.route(self.position, HOME)
            if route is not None:
                for point in route:
                    self._go("travel", point, True)
                return
        raise NoPath(0)

    # Corte com recuo ---------------------------------------------------------------

    def run_with_z(self, nodes: List[Node]) -> None:
        """Corta de dentro para fora, recuando o fio entre contornos.

        Args:
            nodes (List[Node]): Contornos irmãos.
        """
        pending = list(nodes)
        while pending:
            node = min(pending, key=self._distance_to)
            pending.remove(node)
            self.run_with_z(node.children)
            self._cut_with_z(node)

    def prepare_z(self, contours: List[Contour]) -> None:
        """Registra as linhas que as entradas não podem tocar.

        Args:
            contours (List[Contour]): Todos os contornos.
        """
        self._lines = np.vstack([segments_of(c.points, c.closed) for c in contours])

    def _cut_with_z(self, node: Node) -> None:
        """Corta um contorno com entrada e saída por linhas diferentes."""
        contour, outside = node.contour, node.depth % 2 == 0
        options = self._candidates(contour, outside) or [0]
        world = World(self.gap)
        # Reason: num furo pequeno a entrada inteira não cabe; tenta uma mais curta.
        sizes = (self.lead, 3 * self.gap)
        for index, size in ((i, s) for i in options for s in sizes):
            last = index if contour.closed else len(contour.points) - 1 - index
            leads = self._leads(world, contour, index, outside, size)
            exits = self._leads(world, contour, last, outside, size)
            pair = next(
                (
                    (a[1], b[1])
                    for a in leads
                    for b in exits
                    if not contour.closed or _spread(a[0], b[0]) >= _APART
                ),
                None,
            )
            if pair and self.settings.lead_length > 0:
                break
        else:
            index, pair = options[0], None  # Sem espaço: desce sobre a linha.
        forced = contour.start_index
        self.changed_entries += forced is not None and forced != index
        self._go("rapid", pair[0] if pair else contour.points[index])
        self._go("lead", contour.points[index])
        self._cut(contour, index)
        if pair:
            self._go("lead", pair[1], True)
            for tip, i in ((pair[0], index), (pair[1], last)):
                track = _segment(tip, contour.points[i])
                self._lines = np.vstack([self._lines, track])


def violations(moves: List[Move], gap: float) -> int:
    """Confere o trajeto pronto, sem usar nada do planejamento.

    Args:
        moves (List[Move]): Trajeto que sai do X0 Y0.
        gap (float): Distância mínima.

    Returns:
        int: Deslocamentos, entradas ou saídas perto demais de outra linha.
    """
    if not moves:
        return 0
    points = [HOME] + [(m.x, m.y) for m in moves]
    full = segments_of(points, False)
    kinds = [m.kind for m in moves]
    short = full.copy()
    cut = _CONTACT * gap
    used = np.ones(len(full), dtype=bool)
    for i, kind in enumerate(kinds):
        if kind != "lead":
            continue
        a, b = full[i, :2], full[i, 2:]
        t = min(cut / np.hypot(*(b - a)), 1.0)
        # O contato é o fim da entrada ou o começo da saída.
        if i > 0 and kinds[i - 1] == "cut":
            short[i, :2] = a + (b - a) * t
        else:
            short[i, 2:] = b - (b - a) * t
    # A volta termina no X0 Y0, de onde o fio saiu: o final não conta.
    left, i = cut * 4 / 3, len(full) - 1
    while i > 0 and kinds[i] == "travel" and left > 0:
        a, b = full[i, :2], full[i, 2:]
        size = float(np.hypot(*(b - a)))
        if size > left:
            short[i, 2:] = b - (b - a) * left / size
            break
        used[i], left, i = False, left - size, i - 1
    sizes = np.hypot(full[:, 2] - full[:, 0], full[:, 3] - full[:, 1])
    ends = np.cumsum(sizes)
    starts = ends - sizes
    cuts = np.asarray([k == "cut" for k in kinds])
    bad = 0
    for i, kind in enumerate(kinds):
        if kind not in ("travel", "lead") or not used[i]:
            continue
        # Reason: numa curva ou canto, trechos seguidos são próximos por natureza.
        # Voltar sobre a própria linha é pego pelo ângulo, logo abaixo.
        apart = np.maximum(starts - ends[i], starts[i] - ends)
        rest = ((apart > 4 * gap) | cuts) & used
        rest[i] = False
        others = short[rest]
        if i + 1 < len(kinds) and not cuts[i + 1]:
            u, v = full[i, 2:] - full[i, :2], full[i + 1, 2:] - full[i + 1, :2]
            if (u * v).sum() < -0.87 * sizes[i] * sizes[i + 1]:
                bad += 1
                continue
        box = (min(short[i, 0], short[i, 2]), min(short[i, 1], short[i, 3]),
               max(short[i, 0], short[i, 2]), max(short[i, 1], short[i, 3]))  # fmt: skip
        others = near_box(others, box, gap)
        for lo in range(0, len(others), 20000):
            # Reason: 3% de tolerância cobre só arredondamentos.
            if segment_gaps(short[i][None], others[lo : lo + 20000]).min() < gap * 0.97:
                bad += 1
                break
    return bad


def part_boxes(contours: List[Contour]) -> str:
    """Descreve onde estão algumas peças, para as mensagens de erro.

    Args:
        contours (List[Contour]): Peças.

    Returns:
        str: Texto como ``X 10 Y 20``.
    """
    texts = []
    for contour in contours[:3]:
        box = bounds([contour])
        if box:
            texts.append("X %.0f Y %.0f" % (box[0], box[1]))
    return "; ".join(texts)
