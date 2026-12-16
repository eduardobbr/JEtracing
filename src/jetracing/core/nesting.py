"""Hierarquia entre contornos (peça, furo, ilha) e largura do corte."""

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Tuple

from .geometry import (
    Contour,
    Point,
    bounds,
    distance,
    offset_polygon,
    point_in_polygon,
    signed_area,
)
from .router import crossing_matrix, segments_of

Box = Optional[Tuple[float, float, float, float]]


@dataclass
class Node:
    """Contorno dentro da árvore de peças."""

    contour: Contour
    depth: int = 0
    children: List["Node"] = field(default_factory=list)


def _contains(outer: Contour, inner: Contour, boxes: Dict[int, Box]) -> bool:
    """Testa se ``outer`` contém ``inner`` por votação de pontos.

    Args:
        outer (Contour): Contorno fechado.
        inner (Contour): Qualquer contorno.
        boxes (Dict[int, Box]): Caixas já calculadas, pelo ``id`` do contorno.

    Returns:
        bool: True se a maioria dos pontos testados está dentro.
    """
    box_o, box_i = boxes[id(outer)], boxes[id(inner)]
    if box_o is None or box_i is None:
        return False
    if (
        box_i[0] < box_o[0] - 1e-6
        or box_i[1] < box_o[1] - 1e-6
        or box_i[2] > box_o[2] + 1e-6
        or box_i[3] > box_o[3] + 1e-6
    ):
        return False
    pts = inner.points
    step = max(1, len(pts) // 9)
    # Reason: pontos médios evitam a ambiguidade de vértices sobre a borda.
    samples = [
        ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        for a, b in list(zip(pts, pts[1:]))[::step]
    ]
    votes = sum(point_in_polygon(p, outer.points) for p in samples)
    return votes * 2 > len(samples)


def build_tree(contours: List[Contour]) -> List[Node]:
    """Monta a árvore: profundidade par é peça, ímpar é furo.

    Args:
        contours (List[Contour]): Contornos.

    Returns:
        List[Node]: Nós de nível superior.
    """
    nodes = [Node(c) for c in contours]
    # Reason: recalcular as caixas a cada par custava segundos em desenhos grandes.
    boxes = {id(c): bounds([c]) for c in contours}
    closed = sorted(
        (n for n in nodes if n.contour.closed),
        key=lambda n: -abs(signed_area(n.contour.points)),
    )
    roots: List[Node] = []
    for node in closed + [n for n in nodes if not n.contour.closed]:
        parent: Optional[Node] = None
        siblings = roots
        while True:
            found = next(
                (
                    s
                    for s in siblings
                    if s.contour.closed and _contains(s.contour, node.contour, boxes)
                ),
                None,
            )
            if found is None:
                break
            parent, siblings = found, found.children
        node.depth = parent.depth + 1 if parent else 0
        siblings.append(node)
    return roots


def walk(nodes: List[Node]) -> List[Node]:
    """Lista todos os nós da árvore.

    Args:
        nodes (List[Node]): Raízes.

    Returns:
        List[Node]: Todos os nós.
    """
    result: List[Node] = []
    stack = list(nodes)
    while stack:
        node = stack.pop()
        result.append(node)
        stack.extend(node.children)
    return result


def _nearest_index(points: List[Point], target: Point) -> int:
    """Índice do ponto mais próximo.

    Args:
        points (List[Point]): Candidatos.
        target (Point): Referência.

    Returns:
        int: Índice.
    """
    return min(range(len(points)), key=lambda i: distance(points[i], target))


def apply_kerf(contours: List[Contour], kerf: float) -> Tuple[List[Contour], List[str]]:
    """Compensa a largura do corte: peças crescem, furos encolhem.

    Args:
        contours (List[Contour]): Contornos originais.
        kerf (float): Largura total do corte em mm.

    Returns:
        Tuple[List[Contour], List[str]]: Contornos compensados e avisos.
    """
    if kerf <= 0:
        return contours, []
    result: List[Contour] = []
    lost = opened = 0
    for node in walk(build_tree(contours)):
        src = node.contour
        if not src.closed:
            opened += 1
            result.append(src)
            continue
        delta = kerf / 2.0 * (1 if node.depth % 2 == 0 else -1)
        rings = offset_polygon(src.points, delta)
        lost += not rings
        for ring in rings:
            new = replace(src, points=ring)
            for name in ("start_index", "exit_index"):
                old = getattr(src, name)
                if old is not None:
                    setattr(new, name, _nearest_index(ring, src.points[old]))
            result.append(new)
    warnings = []
    if lost:
        warnings.append(
            "%d furo(s) são menores que a largura do corte e foram ignorados." % lost
        )
    if opened:
        warnings.append(
            "%d caminho(s) aberto(s) sem compensação da largura do corte." % opened
        )
    return result, warnings


def count_crossings(contours: List[Contour]) -> int:
    """Conta pares de contornos que se cruzam.

    Args:
        contours (List[Contour]): Contornos.

    Returns:
        int: Quantidade de pares.
    """
    boxes = [bounds([c]) for c in contours]
    segs = [segments_of(c.points, c.closed) for c in contours]
    total = 0
    for i, a in enumerate(boxes):
        for j in range(i + 1, len(boxes)):
            b = boxes[j]
            if a is None or b is None or a[0] > b[2] or b[0] > a[2]:
                continue
            if a[1] > b[3] or b[1] > a[3] or len(segs[i]) * len(segs[j]) > 4000000:
                continue
            total += bool(crossing_matrix(segs[i], segs[j]).any())
    return total
