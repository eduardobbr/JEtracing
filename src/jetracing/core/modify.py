"""Operações avançadas: aparar, arredondar, paralela, alinhar e repetir."""

import math
from dataclasses import replace
from typing import Dict, List, Optional, Tuple

import numpy as np

from .edit import transform, translated
from .geometry import Contour, Point, arc_points, bounds, distance, make_contour
from .geometry import offset_polygon
from .snap import Box, segment_intersection


def stretched(contour: Contour, fx: float, fy: float, about: Point) -> Contour:
    """Redimensiona com fatores diferentes em X e Y.

    Args:
        contour (Contour): Original.
        fx (float): Fator horizontal.
        fy (float): Fator vertical.
        about (Point): Ponto fixo.

    Returns:
        Contour: Cópia.
    """
    x0, y0 = about
    return transform(contour, lambda p: (x0 + (p[0] - x0) * fx, y0 + (p[1] - y0) * fy))


def fit_to_box(contours: List[Contour], target: Box) -> List[Contour]:
    """Leva um grupo a ocupar exatamente uma caixa.

    Args:
        contours (List[Contour]): Grupo.
        target (Box): Nova caixa.

    Returns:
        List[Contour]: Cópias.

    Raises:
        ValueError: Se a largura ou a altura não for positiva.
    """
    box = bounds(contours)
    if box is None:
        return []
    factors = []
    for axis in (0, 1):
        old, new = box[axis + 2] - box[axis], target[axis + 2] - target[axis]
        if old < 1e-9:
            factors.append(1.0)
        elif new > 1e-6:
            factors.append(new / old)
        else:
            raise ValueError("A medida deve ser maior que zero.")
    dx, dy = target[0] - box[0], target[1] - box[1]
    return [
        translated(stretched(c, factors[0], factors[1], (box[0], box[1])), dx, dy)
        for c in contours
    ]


def fillet(contour: Contour, index: int, radius: float) -> Contour:
    """Arredonda um canto.

    Args:
        contour (Contour): Contorno.
        index (int): Vértice do canto.
        radius (float): Raio em mm.

    Returns:
        Contour: Cópia com o canto arredondado.

    Raises:
        ValueError: Se não houver canto ou o raio não couber.
    """
    pts = contour.points
    count = len(pts)
    if not radius > 0:
        raise ValueError("O raio deve ser maior que zero.")
    if not contour.closed and index in (0, count - 1):
        raise ValueError("A ponta de uma linha não pode ser arredondada.")
    cur, prev, nxt = pts[index], pts[index - 1], pts[(index + 1) % count]
    l1, l2 = distance(cur, prev), distance(cur, nxt)
    u = ((prev[0] - cur[0]) / l1, (prev[1] - cur[1]) / l1)
    v = ((nxt[0] - cur[0]) / l2, (nxt[1] - cur[1]) / l2)
    half = math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))) / 2
    if half < 1e-3 or half > math.pi / 2 - 1e-3:
        raise ValueError("Este ponto não é um canto.")
    cut = radius / math.tan(half)
    if cut > min(l1, l2) + 1e-6:
        raise ValueError(
            "O raio não cabe neste canto (máximo %.1f mm)."
            % (min(l1, l2) * math.tan(half))
        )
    a = (cur[0] + u[0] * cut, cur[1] + u[1] * cut)
    size = math.hypot(u[0] + v[0], u[1] + v[1])
    reach = radius / math.sin(half)
    cx = cur[0] + (u[0] + v[0]) / size * reach
    cy = cur[1] + (u[1] + v[1]) / size * reach
    cross = u[0] * v[1] - u[1] * v[0]
    sweep = math.degrees(math.pi - 2 * half) * (-1 if cross > 0 else 1)
    start = math.degrees(math.atan2(a[1] - cy, a[0] - cx))
    arc = arc_points(cx, cy, radius, start, sweep)
    result = make_contour(
        pts[:index] + arc + pts[index + 1 :], contour.closed, contour.layer
    )
    if result is None:
        raise ValueError("Não foi possível arredondar.")
    return result


def parallel(contour: Contour, gap: float) -> List[Contour]:
    """Cria contornos paralelos.

    Args:
        contour (Contour): Contorno fechado.
        gap (float): Distância em mm; negativa vai para dentro.

    Returns:
        List[Contour]: Novos contornos.

    Raises:
        ValueError: Se for aberto ou a forma desaparecer.
    """
    if not contour.closed:
        raise ValueError("A paralela só funciona em contornos fechados.")
    rings = offset_polygon(contour.points, gap)
    if not rings:
        raise ValueError("A distância é grande demais para esta peça.")
    return [Contour(ring, True, contour.layer) for ring in rings]


def trim_span(
    contours: List[Contour], index: int, at: Point
) -> Tuple[List[Point], List[Contour]]:
    """Separa o trecho clicado, entre os cruzamentos vizinhos.

    Args:
        contours (List[Contour]): Desenho.
        index (int): Contorno a aparar.
        at (Point): Ponto clicado.

    Returns:
        tuple: Pontos do trecho a remover e os pedaços que ficam.
    """
    contour = contours[index]
    ring = list(contour.points) + ([contour.points[0]] if contour.closed else [])
    mine = np.hstack([np.asarray(ring[:-1]), np.asarray(ring[1:])])
    cuts: List[Tuple[float, Point]] = []
    for k, other in enumerate(contours):
        if k == index:
            continue
        pts = list(other.points) + ([other.points[0]] if other.closed else [])
        theirs = np.hstack([np.asarray(pts[:-1]), np.asarray(pts[1:])])
        for i, s in enumerate(mine):
            near = (
                (np.minimum(theirs[:, 0], theirs[:, 2]) <= max(s[0], s[2]) + 1e-9)
                & (np.maximum(theirs[:, 0], theirs[:, 2]) >= min(s[0], s[2]) - 1e-9)
                & (np.minimum(theirs[:, 1], theirs[:, 3]) <= max(s[1], s[3]) + 1e-9)
                & (np.maximum(theirs[:, 1], theirs[:, 3]) >= min(s[1], s[3]) - 1e-9)
            )
            for t in theirs[near]:
                q = segment_intersection(s, t)
                if q:
                    size = distance((s[0], s[1]), (s[2], s[3]))
                    cuts.append((i + distance((s[0], s[1]), q) / size, q))
    cuts.sort(key=lambda c: c[0])
    unique: List[Tuple[float, Point]] = []
    for cut in cuts:
        if not unique or distance(unique[-1][1], cut[1]) > 1e-6:
            unique.append(cut)
    if contour.closed and len(unique) > 1:
        if distance(unique[0][1], unique[-1][1]) <= 1e-6:
            unique.pop()
    d = mine[:, 2:] - mine[:, :2]
    t = ((np.asarray(at) - mine[:, :2]) * d).sum(axis=1) / (d**2).sum(axis=1)
    t = np.clip(t, 0, 1)
    gap = np.hypot(*(mine[:, :2] + t[:, None] * d - np.asarray(at)).T)
    seg = int(np.argmin(gap))
    here = seg + float(t[seg])

    def piece(a: Tuple[float, Point], b: Tuple[float, Point]) -> List[Point]:
        """Pontos entre duas posições, na ordem do contorno."""
        inner = [ring[i] for i in range(int(a[0]) + 1, int(math.ceil(b[0])))]
        return [a[1]] + inner + [b[1]]

    first, last = (0.0, ring[0]), (float(len(ring) - 1), ring[-1])
    if contour.closed:
        if len(unique) < 2:
            return ring, []
        for a, b in zip(unique, unique[1:]):
            if a[0] <= here <= b[0]:
                removed = piece(a, b)
                kept = piece(b, last) + piece(first, a)[1:]
                break
        else:
            removed = piece(unique[-1], last) + piece(first, unique[0])[1:]
            kept = piece(unique[0], unique[-1])
        rest = [kept]
    else:
        marks = [first] + unique + [last]
        k = next(i for i in range(len(marks) - 1) if here <= marks[i + 1][0])
        removed = piece(marks[k], marks[k + 1])
        rest = [piece(first, marks[k]), piece(marks[k + 1], last)]
    parts = [make_contour(p, False, contour.layer) for p in rest if len(p) > 1]
    return removed, [p for p in parts if p]


def align(contours: List[Contour], how: str, table: Box) -> List[Contour]:
    """Alinha peças entre si, ou com a mesa se houver só uma.

    Args:
        contours (List[Contour]): Peças.
        how (str): ``left``, ``hcenter``, ``right``, ``bottom``, ``vcenter``
            ou ``top``.
        table (Box): Área da mesa.

    Returns:
        List[Contour]: Cópias alinhadas.
    """
    axis = 0 if how in ("left", "hcenter", "right") else 1
    place = {"left": 0, "bottom": 0, "hcenter": 1, "vcenter": 1}.get(how, 2)
    reference = bounds(contours) if len(contours) > 1 else table

    def mark(box: Box) -> float:
        low, high = box[axis], box[axis + 2]
        return (low, (low + high) / 2, high)[place]

    result = []
    for contour in contours:
        box = bounds([contour])
        delta = mark(reference) - mark(box) if box and reference else 0.0
        result.append(
            translated(contour, delta, 0)
            if axis == 0
            else translated(contour, 0, delta)
        )
    return result


def array_copies(
    contours: List[Contour], columns: int, rows: int, gap_x: float, gap_y: float
) -> List[Contour]:
    """Repete um grupo em linhas e colunas.

    Args:
        contours (List[Contour]): Grupo original.
        columns (int): Colunas.
        rows (int): Linhas.
        gap_x (float): Folga horizontal entre cópias.
        gap_y (float): Folga vertical entre cópias.

    Returns:
        List[Contour]: Somente as cópias novas.

    Raises:
        ValueError: Se a quantidade for inválida.
    """
    if columns < 1 or rows < 1 or columns * rows * len(contours) > 5000:
        raise ValueError("Quantidade de cópias inválida.")
    box = bounds(contours)
    if box is None:
        return []
    step_x, step_y = box[2] - box[0] + gap_x, box[3] - box[1] + gap_y
    return [
        translated(c, col * step_x, row * step_y)
        for row in range(rows)
        for col in range(columns)
        if row or col
        for c in contours
    ]


def move_vertex(contour: Contour, index: int, to: Point) -> Contour:
    """Move um vértice.

    Args:
        contour (Contour): Contorno.
        index (int): Vértice.
        to (Point): Nova posição.

    Returns:
        Contour: Cópia.
    """
    points = list(contour.points)
    points[index] = to
    return replace(contour, points=points)


def insert_vertex(contour: Contour, at: Point) -> Tuple[Contour, int]:
    """Insere um vértice no trecho mais próximo.

    Args:
        contour (Contour): Contorno.
        at (Point): Ponto clicado.

    Returns:
        tuple: Cópia e o índice do vértice novo.
    """
    pts = contour.points
    best: Dict[str, float] = {"gap": float("inf"), "i": 0}
    chosen = at
    for i in range(len(pts) if contour.closed else len(pts) - 1):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = ((at[0] - a[0]) * dx + (at[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)
        t = min(max(t, 0.0), 1.0)
        q = (a[0] + t * dx, a[1] + t * dy)
        if distance(q, at) < best["gap"]:
            best, chosen = {"gap": distance(q, at), "i": i + 1}, q
    k = int(best["i"])
    new = replace(contour, points=pts[:k] + [chosen] + pts[k:])
    new.start_index = new.exit_index = None
    return new, k


def remove_vertex(contour: Contour, index: int) -> Optional[Contour]:
    """Remove um vértice.

    Args:
        contour (Contour): Contorno.
        index (int): Vértice.

    Returns:
        Optional[Contour]: Cópia, ou None se sobrarem pontos de menos.
    """
    points = contour.points[:index] + contour.points[index + 1 :]
    if len(points) < (3 if contour.closed else 2):
        return None
    return Contour(points, contour.closed, contour.layer, None, None, contour.clockwise)
