"""Geometria básica: contornos, arcos, áreas, união de segmentos e offset."""

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pyclipper

Point = Tuple[float, float]

# Erro máximo (mm) entre a curva real e os segmentos gerados.
FLATTEN_TOLERANCE = 0.02
# Distância (mm) abaixo da qual duas pontas são consideradas o mesmo ponto.
JOIN_TOLERANCE = 0.05
# Reason: o pyclipper trabalha com inteiros; 1e5 preserva 0,00001 mm.
_CLIPPER_SCALE = 1e5


@dataclass
class Contour:
    """Um caminho de corte, aberto ou fechado.

    Em contornos fechados o primeiro ponto não é repetido no final.
    """

    points: List[Point]
    closed: bool = False
    layer: str = ""
    start_index: Optional[int] = None
    exit_index: Optional[int] = None
    clockwise: Optional[bool] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Converte para o formato JSON do JEtracing.

        Returns:
            dict: Forma do tipo ``polyline``.
        """
        return {
            "type": "polyline",
            "points": [[x, y] for x, y in self.points],
            "closed": self.closed,
            "layer": self.layer,
            "start_index": self.start_index,
            "exit_index": self.exit_index,
            "clockwise": self.clockwise,
        }


def distance(a: Point, b: Point) -> float:
    """Calcula a distância entre dois pontos.

    Args:
        a (Point): Primeiro ponto.
        b (Point): Segundo ponto.

    Returns:
        float: Distância euclidiana.
    """
    return math.hypot(b[0] - a[0], b[1] - a[1])


def signed_area(points: List[Point]) -> float:
    """Calcula a área com sinal (positiva = anti-horário).

    Args:
        points (List[Point]): Vértices do polígono.

    Returns:
        float: Área com sinal.
    """
    total = 0.0
    for i, (x1, y1) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def bounds(contours: Iterable[Contour]) -> Optional[Tuple[float, float, float, float]]:
    """Calcula a caixa envolvente dos contornos.

    Args:
        contours (Iterable[Contour]): Contornos.

    Returns:
        Optional[tuple]: ``(min_x, min_y, max_x, max_y)`` ou None se vazio.
    """
    pts = [p for c in contours for p in c.points]
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def arc_points(
    cx: float,
    cy: float,
    radius: float,
    start_deg: float,
    sweep_deg: float,
    tolerance: float = FLATTEN_TOLERANCE,
) -> List[Point]:
    """Aproxima um arco por pontos, respeitando o erro máximo de corda.

    Args:
        cx (float): Centro X.
        cy (float): Centro Y.
        radius (float): Raio.
        start_deg (float): Ângulo inicial em graus.
        sweep_deg (float): Varredura em graus (positiva = anti-horário).
        tolerance (float): Erro máximo em mm.

    Returns:
        List[Point]: Pontos do arco, incluindo as duas pontas.

    Raises:
        ValueError: Se o raio não for positivo.
    """
    if radius <= 0:
        raise ValueError("O raio deve ser maior que zero")
    ratio = min(max(tolerance / radius, 1e-9), 0.1)
    max_step = 2 * math.acos(1 - ratio)
    count = max(2, int(math.ceil(abs(math.radians(sweep_deg)) / max_step)))
    start = math.radians(start_deg)
    step = math.radians(sweep_deg) / count
    return [
        (
            cx + radius * math.cos(start + i * step),
            cy + radius * math.sin(start + i * step),
        )
        for i in range(count + 1)
    ]


def ccw_sweep(start_deg: float, end_deg: float) -> float:
    """Varredura anti-horária entre dois ângulos (convenção do DXF).

    Args:
        start_deg (float): Ângulo inicial.
        end_deg (float): Ângulo final.

    Returns:
        float: Valor em ``(0, 360]``.
    """
    sweep = (end_deg - start_deg) % 360.0
    return 360.0 if sweep < 1e-9 else sweep


def clean_points(points: Iterable[Point], closed: bool) -> List[Point]:
    """Remove pontos repetidos consecutivos e valida as coordenadas.

    Args:
        points (Iterable[Point]): Pontos originais.
        closed (bool): Se o contorno é fechado.

    Returns:
        List[Point]: Pontos limpos.

    Raises:
        ValueError: Se houver coordenada infinita ou inválida.
    """
    result: List[Point] = []
    for raw in points:
        p = (float(raw[0]), float(raw[1]))
        if not (math.isfinite(p[0]) and math.isfinite(p[1])):
            raise ValueError("O desenho contém coordenadas inválidas")
        if not result or distance(result[-1], p) > 1e-6:
            result.append(p)
    while closed and len(result) > 1 and distance(result[0], result[-1]) <= 1e-6:
        result.pop()
    return result


def make_contour(
    points: Iterable[Point], closed: bool = False, layer: str = ""
) -> Optional[Contour]:
    """Cria um contorno limpo, detectando fechamento pelas pontas.

    Args:
        points (Iterable[Point]): Pontos.
        closed (bool): Se o contorno é declaradamente fechado.
        layer (str): Camada de origem.

    Returns:
        Optional[Contour]: Contorno, ou None se for degenerado.
    """
    pts = clean_points(points, False)
    if not closed and len(pts) > 3 and distance(pts[0], pts[-1]) <= JOIN_TOLERANCE:
        closed = True
        pts.pop()
    if closed:
        pts = clean_points(pts, True)
        if len(pts) < 3 or abs(signed_area(pts)) < 1e-6:
            closed = False
    if len(pts) < 2:
        return None
    return Contour(pts, closed, layer)


def join_contours(
    contours: List[Contour], tolerance: float = JOIN_TOLERANCE
) -> Tuple[List[Contour], int]:
    """Une trechos soltos pelas pontas e descarta contornos repetidos.

    Args:
        contours (List[Contour]): Contornos importados.
        tolerance (float): Distância máxima entre pontas.

    Returns:
        Tuple[List[Contour], int]: Contornos unidos e quantidade de repetidos.
    """
    unique: List[Contour] = []
    seen = set()
    for contour in contours:
        key = (
            contour.closed,
            frozenset((round(x, 2), round(y, 2)) for x, y in contour.points),
            round(_length(contour), 1),
        )
        if key not in seen:
            seen.add(key)
            unique.append(contour)
    duplicates = len(contours) - len(unique)

    result = [c for c in unique if c.closed]
    open_paths = [c for c in unique if not c.closed]
    cell = max(tolerance, 1e-6)
    grid: Dict[Tuple[int, int], List[int]] = {}

    def cell_of(p: Point) -> Tuple[int, int]:
        return int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))

    for idx, contour in enumerate(open_paths):
        for end in (contour.points[0], contour.points[-1]):
            grid.setdefault(cell_of(end), []).append(idx)
    used = [False] * len(open_paths)

    def find_next(p: Point) -> Optional[List[Point]]:
        """Retira da lista o trecho que começa mais perto de ``p``."""
        gx, gy = cell_of(p)
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for idx in grid.get((gx + dx, gy + dy), []):
                    if used[idx]:
                        continue
                    pts = open_paths[idx].points
                    for reverse in (False, True):
                        gap = distance(p, pts[-1] if reverse else pts[0])
                        if gap <= tolerance and (best is None or gap < best[0]):
                            best = (gap, idx, reverse)
        if best is None:
            return None
        used[best[1]] = True
        pts = open_paths[best[1]].points
        return list(reversed(pts)) if best[2] else list(pts)

    for idx, contour in enumerate(open_paths):
        if used[idx]:
            continue
        used[idx] = True
        chain = list(contour.points)
        for _ in range(2):  # Estende uma ponta e depois a outra.
            while len(chain) < 3 or distance(chain[0], chain[-1]) > tolerance:
                piece = find_next(chain[-1])
                if piece is None:
                    break
                chain.extend(piece[1:])
            chain.reverse()
        joined = make_contour(chain, False, contour.layer)
        if joined:
            result.append(joined)
    return result, duplicates


def _length(contour: Contour) -> float:
    """Comprimento total de um contorno.

    Args:
        contour (Contour): Contorno.

    Returns:
        float: Comprimento em mm.
    """
    pts = contour.points + ([contour.points[0]] if contour.closed else [])
    return sum(distance(a, b) for a, b in zip(pts, pts[1:]))


def point_in_polygon(p: Point, polygon: List[Point]) -> bool:
    """Testa se um ponto está dentro de um polígono.

    Args:
        p (Point): Ponto.
        polygon (List[Point]): Polígono.

    Returns:
        bool: True se estiver dentro.
    """
    x, y = p
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def offset_polygon(points: List[Point], delta: float) -> List[List[Point]]:
    """Desloca um polígono fechado para fora (delta > 0) ou para dentro.

    Args:
        points (List[Point]): Polígono.
        delta (float): Deslocamento em mm.

    Returns:
        List[List[Point]]: Polígonos resultantes; vazio se a forma desaparecer.
    """
    if abs(delta) < 1e-9:
        return [list(points)]
    scaled = [
        (int(round(x * _CLIPPER_SCALE)), int(round(y * _CLIPPER_SCALE)))
        for x, y in points
    ]
    offsetter = pyclipper.PyclipperOffset(2.0, 0.005 * _CLIPPER_SCALE)
    # Reason: SimplifyPolygon corrige contornos que se cruzam antes do offset.
    for poly in pyclipper.SimplifyPolygon(scaled, pyclipper.PFT_NONZERO):
        offsetter.AddPath(poly, pyclipper.JT_MITER, pyclipper.ET_CLOSEDPOLYGON)
    return [
        [(x / _CLIPPER_SCALE, y / _CLIPPER_SCALE) for x, y in poly]
        for poly in offsetter.Execute(delta * _CLIPPER_SCALE)
        if len(poly) >= 3 and pyclipper.Orientation(poly)
    ]
