"""Deslocamentos do fio sem atravessar as peças."""

import heapq
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from .geometry import Contour, Point, distance, offset_polygon, signed_area

_TRIM = 1e-3


def segments_of(points: List[Point], closed: bool) -> np.ndarray:
    """Converte uma sequência de pontos em matriz de segmentos.

    Args:
        points (List[Point]): Pontos.
        closed (bool): Se deve incluir o segmento de fechamento.

    Returns:
        np.ndarray: Matriz N x 4 (x1, y1, x2, y2).
    """
    pts = list(points) + ([points[0]] if closed else [])
    arr = np.asarray(pts, dtype=float)
    return np.hstack([arr[:-1], arr[1:]])


def crossing_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Testa quais segmentos de ``a`` tocam ou cruzam os de ``b``.

    Args:
        a (np.ndarray): Matriz N x 4.
        b (np.ndarray): Matriz M x 4.

    Returns:
        np.ndarray: Matriz booleana N x M.
    """
    ax, ay, bx, by = (a[:, i, None] for i in range(4))
    cx, cy, dx, dy = (b[None, :, i] for i in range(4))
    o1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    o2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    o3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    o4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    # Reason: caixas disjuntas descartam segmentos alinhados que não se tocam.
    overlap = (
        (np.minimum(ax, bx) <= np.maximum(cx, dx))
        & (np.maximum(ax, bx) >= np.minimum(cx, dx))
        & (np.minimum(ay, by) <= np.maximum(cy, dy))
        & (np.maximum(ay, by) >= np.minimum(cy, dy))
    )
    return overlap & (o1 * o2 <= 0) & (o3 * o4 <= 0)


def simplify_ring(points: List[Point], tolerance: float) -> List[Point]:
    """Reduz os vértices de um anel (Douglas-Peucker).

    Args:
        points (List[Point]): Anel fechado sem ponto repetido.
        tolerance (float): Desvio máximo.

    Returns:
        List[Point]: Anel simplificado.
    """
    if len(points) < 5:
        return list(points)
    far = max(range(len(points)), key=lambda i: distance(points[0], points[i]))
    ring = np.asarray(points + [points[0]], dtype=float)
    keep = {0, far}
    stack = [(0, far), (far, len(points))]
    while stack:
        lo, hi = stack.pop()
        if hi - lo < 2:
            continue
        base = ring[hi] - ring[lo]
        rel = ring[lo + 1 : hi] - ring[lo]
        size = float(np.hypot(base[0], base[1]))
        if size < 1e-9:
            dist = np.hypot(rel[:, 0], rel[:, 1])
        else:
            dist = np.abs(base[0] * rel[:, 1] - base[1] * rel[:, 0]) / size
        pos = int(np.argmax(dist))
        if dist[pos] > tolerance:
            mid = lo + 1 + pos
            keep.add(mid)
            stack += [(lo, mid), (mid, hi)]
    return [points[i] for i in sorted(keep) if i < len(points)]


class _Obstacle:
    """Segmentos de uma peça e os pontos por onde se pode contorná-la."""

    def __init__(self, contour: Contour, clearance: float) -> None:
        """Calcula os pontos de desvio.

        Args:
            contour (Contour): Peça.
            clearance (float): Distância desejada, em mm.
        """
        self.ring = contour.points
        self.segments = segments_of(contour.points, contour.closed)
        xs, ys = [p[0] for p in contour.points], [p[1] for p in contour.points]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        nodes: List[Tuple[float, ...]] = []
        rings = offset_polygon(contour.points, clearance) if contour.closed else []
        for ring in rings:
            ring = simplify_ring(ring, clearance / 3.0)
            if signed_area(ring) < 0:
                ring.reverse()
            # Reason: só vértices convexos participam de caminhos mínimos.
            for i, cur in enumerate(ring):
                prev, nxt = ring[i - 1], ring[(i + 1) % len(ring)]
                turn = (cur[0] - prev[0]) * (nxt[1] - cur[1]) - (cur[1] - prev[1]) * (
                    nxt[0] - cur[0]
                )
                if turn > 0:
                    nodes.append(cur + prev + nxt)
        table = np.asarray(nodes, dtype=float).reshape(-1, 6)
        self.nodes, self.sides = table[:, :2], table[:, 2:]


def obstacle_from(ring: List[Point], clearance: float) -> _Obstacle:
    """Cria um obstáculo a partir de um anel.

    Args:
        ring (List[Point]): Anel fechado.
        clearance (float): Distância dos pontos de desvio até o anel.

    Returns:
        _Obstacle: Obstáculo pronto para o ``Router``.
    """
    return _Obstacle(Contour(ring, True), clearance)


def _near_boxes(rays: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """Marca quais trechos podem tocar quais retângulos.

    Args:
        rays (np.ndarray): Matriz N x 4.
        boxes (np.ndarray): Matriz M x 4 ``(min_x, min_y, max_x, max_y)``.

    Returns:
        np.ndarray: Matriz booleana N x M.
    """
    ax, ay, bx, by = (rays[:, i, None] for i in range(4))
    x0, y0, x1, y1 = (boxes[None, :, i] for i in range(4))
    near = (
        (np.minimum(ax, bx) <= x1)
        & (np.maximum(ax, bx) >= x0)
        & (np.minimum(ay, by) <= y1)
        & (np.maximum(ay, by) >= y0)
    )
    # Reason: se os quatro cantos estão do mesmo lado da reta, ela passa longe.
    dx, dy = bx - ax, by - ay
    low = np.minimum(dx * (y0 - ay), dx * (y1 - ay)) - np.maximum(
        dy * (x0 - ax), dy * (x1 - ax)
    )
    high = np.maximum(dx * (y0 - ay), dx * (y1 - ay)) - np.minimum(
        dy * (x0 - ax), dy * (x1 - ax)
    )
    return near & (low <= 0) & (high >= 0)


def _visible(
    origin: Point, targets: np.ndarray, obstacles: List[_Obstacle]
) -> np.ndarray:
    """Testa quais alvos são alcançados em linha reta.

    Args:
        origin (Point): Ponto de partida.
        targets (np.ndarray): Matriz N x 2.
        obstacles (List[_Obstacle]): Peças a considerar.

    Returns:
        np.ndarray: Vetor booleano.
    """
    result = np.ones(len(targets), dtype=bool)
    if len(targets) == 0 or not obstacles:
        return result
    rays = _rays(origin, targets)
    near = _near_boxes(rays, np.asarray([o.box for o in obstacles]))
    for column in np.nonzero(near.any(axis=0))[0]:
        todo = np.nonzero(result & near[:, column])[0]
        if len(todo):
            hits = crossing_matrix(rays[todo], obstacles[column].segments).any(axis=1)
            result[todo[hits]] = False
    return result


def _rays(origin: Point, targets: np.ndarray) -> np.ndarray:
    """Monta segmentos da origem aos alvos, com as pontas recuadas.

    Reason: as pontas encostam na peça; recuar evita um falso cruzamento.

    Args:
        origin (Point): Ponto de partida.
        targets (np.ndarray): Matriz N x 2.

    Returns:
        np.ndarray: Matriz N x 4.
    """
    start = np.tile(np.asarray(origin, dtype=float), (len(targets), 1))
    delta = targets - start
    size = np.hypot(delta[:, 0], delta[:, 1])
    unit = delta / np.maximum(size, 1e-12)[:, None]
    trim = np.minimum(_TRIM, size / 4)[:, None] * unit
    return np.hstack([start + trim, targets - trim])


def _tangent(ray: np.ndarray, sides: np.ndarray) -> np.ndarray:
    """Testa se retas passam raspando um canto, sem entrar na peça.

    Reason: um caminho mínimo só dobra em cantos que ele tangencia; descartar
    os demais evita a maior parte dos testes de visibilidade.

    Args:
        ray (np.ndarray): Direções N x 2.
        sides (np.ndarray): Vetores do canto aos dois vizinhos, N x 4.

    Returns:
        np.ndarray: Vetor booleano.
    """
    one = ray[:, 0] * sides[:, 1] - ray[:, 1] * sides[:, 0]
    two = ray[:, 0] * sides[:, 3] - ray[:, 1] * sides[:, 2]
    return one * two >= -1e-9


class Router:
    """Encontra caminhos que contornam as peças (grafo de visibilidade)."""

    def __init__(self, obstacles: List[Contour], clearance: float) -> None:
        """Prepara os obstáculos.

        Args:
            obstacles (List[Contour]): Contornos que não podem ser cruzados.
            clearance (float): Distância desejada das peças, em mm.
        """
        self.obstacles = [_Obstacle(c, clearance) for c in obstacles]

    def _hits(self, a: Point, b: Point) -> Set[int]:
        """Peças cruzadas por um trecho reto.

        Args:
            a (Point): Início.
            b (Point): Fim.

        Returns:
            Set[int]: Índices das peças.
        """
        if not self.obstacles:
            return set()
        ray = _rays(a, np.asarray([b], dtype=float))
        near = _near_boxes(ray, np.asarray([o.box for o in self.obstacles]))[0]
        return {
            int(i)
            for i in np.nonzero(near)[0]
            if crossing_matrix(ray, self.obstacles[i].segments).any()
        }

    def is_clear(self, a: Point, b: Point) -> bool:
        """Informa se o trecho reto não cruza nenhuma peça.

        Args:
            a (Point): Início.
            b (Point): Fim.

        Returns:
            bool: True se estiver livre.
        """
        return not self._hits(a, b)

    def route(self, a: Point, b: Point) -> Optional[List[Point]]:
        """Calcula um caminho curto e livre entre dois pontos.

        Reason: começa só com as peças que estão na reta e acrescenta outras
        apenas se o desvio encostar nelas; testar todas seria muito lento.

        Args:
            a (Point): Início.
            b (Point): Fim.

        Returns:
            Optional[List[Point]]: Pontos após ``a`` até ``b``; None se não há.
        """
        if distance(a, b) < 1e-9:
            return []
        path: Optional[List[Point]] = [b]
        active: Set[int] = set()
        while path is not None:
            legs = zip([a] + path, path)
            found = set().union(*(self._hits(p, q) for p, q in legs))
            if not found:
                return path
            if found <= active:
                return None
            active |= found
            chosen = [self.obstacles[i] for i in sorted(active)]
            path = self._search(a, b, chosen, True) or self._search(a, b, chosen, False)
        return None

    @staticmethod
    def _search(
        a: Point, b: Point, obstacles: List[_Obstacle], only_tangent: bool
    ) -> Optional[List[Point]]:
        """Busca A* entre os pontos de desvio das peças indicadas.

        Args:
            a (Point): Início.
            b (Point): Fim.
            obstacles (List[_Obstacle]): Peças consideradas.
            only_tangent (bool): Se só considera trechos que tangenciam os cantos.

        Returns:
            Optional[List[Point]]: Caminho após ``a``, ou None.
        """
        nodes = np.vstack([o.nodes for o in obstacles] + [np.asarray([b])])
        goal = len(nodes) - 1
        around = np.vstack([o.sides for o in obstacles] + [np.zeros((1, 4))])
        around[:goal] -= np.hstack([nodes[:goal], nodes[:goal]])
        rest = np.hypot(nodes[:, 0] - b[0], nodes[:, 1] - b[1])
        best = np.full(len(nodes), np.inf)
        previous: Dict[int, int] = {}
        done = set()
        heap: List[Tuple[float, int]] = [(0.0, -1)]
        while heap:
            _, cur = heapq.heappop(heap)
            if cur in done:
                continue
            done.add(cur)
            if cur == goal:
                path = []
                while cur != -1:
                    path.append((float(nodes[cur][0]), float(nodes[cur][1])))
                    cur = previous[cur]
                return path[::-1]
            here = a if cur == -1 else (float(nodes[cur][0]), float(nodes[cur][1]))
            base = 0.0 if cur == -1 else best[cur]
            cost = base + np.hypot(nodes[:, 0] - here[0], nodes[:, 1] - here[1])
            # Reason: só testa a visibilidade de quem pode melhorar o caminho.
            options = np.nonzero((cost < best - 1e-9) & (cost + rest < best[goal]))[0]
            # Reason: o início e o fim podem estar rente à peça, por dentro do
            # anel de desvio, de onde nenhum canto é tangente.
            if only_tangent and cur != -1 and len(options):
                rays = nodes[options] - np.asarray(here)
                keep = _tangent(rays, around[options])
                keep &= _tangent(rays, np.repeat(around[cur][None], len(rays), 0))
                keep |= options == goal
                options = options[keep]
            clear = _visible(here, nodes[options], obstacles)
            for i in options[clear]:
                best[i] = cost[i]
                previous[int(i)] = cur
                heapq.heappush(heap, (float(cost[i] + rest[i]), int(i)))
        return None
