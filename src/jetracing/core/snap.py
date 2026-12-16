"""Imã, seleção por proximidade, guias de alinhamento e folgas entre peças."""

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Set, Tuple

import numpy as np

from .geometry import Contour, Point, bounds, distance, point_in_polygon

Box = Tuple[float, float, float, float]
Guide = Tuple[Point, Point]
SNAP_PX = 10  # Alcance do imã na tela.


@dataclass
class Snap:
    """Ponto encontrado pelo imã."""

    point: Point
    kind: str = ""
    guides: List[Guide] = field(default_factory=list)


@dataclass
class Gap:
    """Folga entre a seleção e a peça vizinha (ou a borda da mesa)."""

    a: Point
    b: Point
    to_table: bool

    @property
    def size(self) -> float:
        """Tamanho da folga.

        Returns:
            float: Milímetros.
        """
        return distance(self.a, self.b)


def as_circle(contour: Contour) -> Optional[Tuple[Point, float]]:
    """Reconhece um contorno que é um círculo.

    Args:
        contour (Contour): Contorno.

    Returns:
        Optional[tuple]: Centro e raio, ou None.
    """
    count = len(contour.points)
    if not contour.closed or count < 12:
        return None
    pts = np.asarray(contour.points)
    center = pts.mean(axis=0)
    radii = np.hypot(pts[:, 0] - center[0], pts[:, 1] - center[1])
    radius = float(radii.mean())
    if np.abs(radii - radius).max() > max(1e-4, radius * 1e-3):
        return None
    # Reason: um polígono regular de poucos lados também tem raio constante.
    if radius * (1 - np.cos(np.pi / count)) > 0.1:
        return None
    return (float(center[0]), float(center[1])), radius


def corner_indices(contour: Contour, angle: float = 12.0) -> List[int]:
    """Vértices que são cantos, e não pontos de uma curva suave.

    Args:
        contour (Contour): Contorno.
        angle (float): Desvio mínimo em graus.

    Returns:
        List[int]: Índices.
    """
    pts = np.asarray(contour.points)
    count = len(pts)
    if count < 3:
        return list(range(count))
    before = pts - np.roll(pts, 1, axis=0)
    after = np.roll(pts, -1, axis=0) - pts
    turn = np.abs(
        np.arctan2(
            before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0],
            (before * after).sum(axis=1),
        )
    )
    mask = turn > np.radians(angle)
    if not contour.closed:
        mask[0] = mask[-1] = True
    return [int(i) for i in np.nonzero(mask)[0]]


def _project(p: Point, segs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Ponto mais próximo em cada segmento e a distância até ele."""
    a, d = segs[:, :2], segs[:, 2:] - segs[:, :2]
    size = np.maximum((d**2).sum(axis=1), 1e-18)
    t = np.clip(((np.asarray(p) - a) * d).sum(axis=1) / size, 0.0, 1.0)
    near = a + t[:, None] * d
    return near, np.hypot(near[:, 0] - p[0], near[:, 1] - p[1])


def segment_intersection(s: np.ndarray, t: np.ndarray) -> Optional[Point]:
    """Cruzamento de dois segmentos.

    Args:
        s (np.ndarray): ``(x1, y1, x2, y2)``.
        t (np.ndarray): ``(x1, y1, x2, y2)``.

    Returns:
        Optional[Point]: Ponto, ou None se não se cruzam.
    """
    rx, ry, qx, qy = s[2] - s[0], s[3] - s[1], t[2] - t[0], t[3] - t[1]
    den = rx * qy - ry * qx
    if abs(den) < 1e-12:
        return None
    u = ((t[0] - s[0]) * qy - (t[1] - s[1]) * qx) / den
    v = ((t[0] - s[0]) * ry - (t[1] - s[1]) * rx) / den
    if -1e-9 <= u <= 1 + 1e-9 and -1e-9 <= v <= 1 + 1e-9:
        return float(s[0] + u * rx), float(s[1] + u * ry)
    return None


class SnapIndex:
    """Pontos notáveis do desenho, organizados para busca rápida."""

    def __init__(self, contours: List[Contour], table: Box) -> None:
        """Indexa o desenho.

        Args:
            contours (List[Contour]): Contornos.
            table (Box): Área da mesa.
        """
        self.contours = contours
        self.table = table
        self.boxes = [bounds([c]) for c in contours]
        points: List[Tuple[float, float]] = []
        owners: List[int] = []
        kinds: List[str] = []

        def add(p, owner: int, kind: str) -> None:
            points.append((float(p[0]), float(p[1])))
            owners.append(owner)
            kinds.append(kind)

        segs, seg_owner = [np.zeros((0, 4))], [np.zeros(0, dtype=int)]
        for i, contour in enumerate(contours):
            pts = np.asarray(contour.points, dtype=float)
            ends = np.roll(pts, -1, axis=0) if contour.closed else pts[1:]
            starts = pts if contour.closed else pts[:-1]
            segs.append(np.hstack([starts, ends]))
            seg_owner.append(np.full(len(starts), i))
            circle = as_circle(contour)
            if circle:
                (cx, cy), r = circle
                add((cx, cy), i, "centro")
                for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r)):
                    add((cx + dx, cy + dy), i, "quadrante")
                continue
            corners = set(corner_indices(contour))
            for k in corners:
                add(pts[k], i, "ponta")
                nxt = (k + 1) % len(pts)
                if nxt in corners and (contour.closed or nxt > k):
                    add((pts[k] + pts[nxt]) / 2, i, "meio")
            box = self.boxes[i]
            if contour.closed and box:
                add(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), i, "centro")
        x0, y0, x1, y1 = table
        for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            add(p, -1, "mesa")
        add(((x0 + x1) / 2, (y0 + y1) / 2), -1, "centro da mesa")
        self._points = np.asarray(points)
        self._owners = np.asarray(owners)
        self._kinds = kinds
        self._segs, self._seg_owner = np.vstack(segs), np.concatenate(seg_owner)

    def nearest_contour(self, p: Point, tolerance: float) -> Optional[int]:
        """Contorno cuja linha passa mais perto do ponto.

        Args:
            p (Point): Ponto em mm.
            tolerance (float): Distância máxima.

        Returns:
            Optional[int]: Índice.
        """
        if not len(self._segs):
            return None
        _, gaps = _project(p, self._segs)
        best = int(np.argmin(gaps))
        return int(self._seg_owner[best]) if gaps[best] <= tolerance else None

    def containing(self, p: Point) -> Optional[int]:
        """Menor contorno fechado que contém o ponto.

        Args:
            p (Point): Ponto em mm.

        Returns:
            Optional[int]: Índice.
        """
        best, chosen = float("inf"), None
        for i, box in enumerate(self.boxes):
            if not box or not self.contours[i].closed:
                continue
            if not (box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]):
                continue
            area = (box[2] - box[0]) * (box[3] - box[1])
            if area < best and point_in_polygon(p, self.contours[i].points):
                best, chosen = area, i
        return chosen

    def find(
        self,
        p: Point,
        tolerance: float,
        grid: float,
        extra: Iterable[Point] = (),
        exclude: Optional[Set[int]] = None,
    ) -> Snap:
        """Atrai o ponto para o lugar notável mais próximo.

        Ordem: pontas e centros, cruzamentos, sobre a linha, alinhamento com
        outros pontos e, por fim, a grade.

        Args:
            p (Point): Posição do mouse em mm.
            tolerance (float): Alcance do imã em mm.
            grid (float): Passo da grade; 0 desliga.
            extra (Iterable[Point]): Pontos da figura em andamento; só servem
                para alinhar.
            exclude (Optional[Set[int]]): Contornos a ignorar.

        Returns:
            Snap: Ponto final e o tipo encontrado.
        """
        hidden = np.asarray(sorted(exclude or ()), dtype=int)
        usable = ~np.isin(self._owners, hidden)
        points, kinds = self._points, self._kinds
        own = list(extra)
        gaps = np.hypot(points[:, 0] - p[0], points[:, 1] - p[1])
        for q in own:
            # Reason: atrair para o ponto recém-clicado impediria figuras
            # pequenas quando a mesa inteira está na tela.
            usable &= np.hypot(points[:, 0] - q[0], points[:, 1] - q[1]) > 1e-6
        gaps = np.where(usable, gaps, np.inf)
        best = int(np.argmin(gaps))
        if gaps[best] <= tolerance:
            return Snap((float(points[best, 0]), float(points[best, 1])), kinds[best])
        on_line = self._on_line(p, tolerance, hidden)
        if on_line:
            return on_line
        aligned = np.vstack([points[usable]] + ([np.asarray(own)] if own else []))
        x, y, guides = p[0], p[1], []
        reach = tolerance * 0.6
        for axis in (0, 1):
            delta = np.abs(aligned[:, axis] - p[axis])
            close = np.nonzero(delta <= reach)[0]
            if len(close):
                k = close[np.argmin(delta[close])]
                source = (float(aligned[k, 0]), float(aligned[k, 1]))
                if axis == 0:
                    x = source[0]
                else:
                    y = source[1]
                guides.append(source)
            elif grid > 0:
                value = round(p[axis] / grid) * grid
                x, y = (value, y) if axis == 0 else (x, value)
        if guides:
            return Snap((x, y), "alinhado", [(g, (x, y)) for g in guides])
        return Snap((x, y), "grade" if grid > 0 else "")

    def _on_line(self, p: Point, tolerance: float, hidden) -> Optional[Snap]:
        """Cruzamento ou ponto sobre uma linha próxima."""
        if not len(self._segs):
            return None
        near, gaps = _project(p, self._segs)
        gaps = np.where(np.isin(self._seg_owner, hidden), np.inf, gaps)
        close = np.nonzero(gaps <= tolerance)[0]
        if not len(close):
            return None
        close = close[np.argsort(gaps[close])][:12]
        for n, i in enumerate(close):
            for j in close[n + 1 :]:
                if self._seg_owner[i] == self._seg_owner[j] and abs(i - j) <= 1:
                    continue
                q = segment_intersection(self._segs[i], self._segs[j])
                if q and distance(p, q) <= tolerance:
                    return Snap(q, "cruzamento")
        q = near[close[0]]
        return Snap((float(q[0]), float(q[1])), "sobre a linha")

    def align_box(
        self, box: Box, tolerance: float, exclude: Set[int]
    ) -> Tuple[float, float, List[Guide]]:
        """Alinha bordas e centro de uma caixa com as outras peças e a mesa.

        Args:
            box (Box): Caixa na posição desejada.
            tolerance (float): Alcance do imã em mm.
            exclude (Set[int]): Peças sendo movidas.

        Returns:
            tuple: Correção em X, correção em Y e guias a desenhar.
        """
        others = [b for i, b in enumerate(self.boxes) if b and i not in exclude]
        others.append(self.table)
        moves = [0.0, 0.0]
        hits: List[Optional[Tuple[float, Box]]] = [None, None]
        for axis in (0, 1):
            mine = (box[axis], (box[axis] + box[axis + 2]) / 2, box[axis + 2])
            best = tolerance
            for other in others:
                theirs = (
                    other[axis],
                    (other[axis] + other[axis + 2]) / 2,
                    other[axis + 2],
                )
                for m in mine:
                    for t in theirs:
                        if abs(t - m) < best:
                            best, moves[axis] = abs(t - m), t - m
                            hits[axis] = (t, other)
        dx, dy = moves
        guides: List[Guide] = []
        if hits[0]:
            x, o = hits[0]
            guides.append(((x, min(box[1] + dy, o[1])), (x, max(box[3] + dy, o[3]))))
        if hits[1]:
            y, o = hits[1]
            guides.append(((min(box[0] + dx, o[0]), y), (max(box[2] + dx, o[2]), y)))
        return dx, dy, guides

    def gaps(self, box: Box, exclude: Set[int]) -> List[Gap]:
        """Folgas da caixa até o vizinho mais próximo em cada direção.

        Args:
            box (Box): Caixa da seleção.
            exclude (Set[int]): Peças da própria seleção.

        Returns:
            List[Gap]: Até quatro folgas (esquerda, direita, baixo, cima).
        """
        others = [b for i, b in enumerate(self.boxes) if b and i not in exclude]
        result: List[Gap] = []
        for axis in (0, 1):
            cross = 1 - axis
            for side in (-1, 1):
                edge = box[axis] if side < 0 else box[axis + 2]
                limit = self.table[axis] if side < 0 else self.table[axis + 2]
                target, to_table = limit, True
                # Reason: fora do centro, para não cobrir a cota da própria peça.
                lane = box[cross] * 0.75 + box[cross + 2] * 0.25
                for other in others:
                    low = max(box[cross], other[cross])
                    high = min(box[cross + 2], other[cross + 2])
                    if high <= low:
                        continue  # Não fica de frente para a seleção.
                    for value in (other[axis], other[axis + 2]):
                        ahead = (value - edge) * side
                        if ahead > 1e-6 and (
                            to_table
                            and (target - edge) * side < 0
                            or ahead < (target - edge) * side
                        ):
                            target, to_table = value, False
                            lane = low * 0.75 + high * 0.25
                if (target - edge) * side <= 0.01:
                    continue
                a = (edge, lane) if axis == 0 else (lane, edge)
                b = (target, lane) if axis == 0 else (lane, target)
                result.append(Gap(a, b, to_table))
        return result
