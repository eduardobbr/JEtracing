"""Operações de desenho e edição sobre contornos (sem interface)."""

import math
from dataclasses import replace
from typing import Callable, List, Optional

from .geometry import Contour, Point, arc_points, bounds, distance, make_contour


def _copies(contours: List[Contour]) -> List[Contour]:
    """Copia o desenho; os pontos são tuplas e não precisam de cópia."""
    return [replace(c, points=list(c.points), extra=dict(c.extra)) for c in contours]


class History:
    """Desfazer e refazer por cópias do desenho."""

    def __init__(self, limit: int = 100) -> None:
        """Inicializa as pilhas.

        Args:
            limit (int): Quantidade máxima de passos guardados.
        """
        self._undo: List[List[Contour]] = []
        self._redo: List[List[Contour]] = []
        self._limit = limit

    def clear(self) -> None:
        """Apaga o histórico."""
        del self._undo[:], self._redo[:]

    def push(self, contours: List[Contour]) -> None:
        """Guarda o estado anterior a uma alteração.

        Args:
            contours (List[Contour]): Desenho atual.
        """
        self._undo.append(_copies(contours))
        del self._undo[: -self._limit]
        del self._redo[:]

    def undo(self, current: List[Contour]) -> Optional[List[Contour]]:
        """Volta um passo.

        Args:
            current (List[Contour]): Desenho atual.

        Returns:
            Optional[List[Contour]]: Desenho anterior, ou None se não houver.
        """
        if not self._undo:
            return None
        self._redo.append(_copies(current))
        return self._undo.pop()

    def redo(self, current: List[Contour]) -> Optional[List[Contour]]:
        """Refaz um passo.

        Args:
            current (List[Contour]): Desenho atual.

        Returns:
            Optional[List[Contour]]: Desenho refeito, ou None se não houver.
        """
        if not self._redo:
            return None
        self._undo.append(_copies(current))
        return self._redo.pop()


def rectangle(a: Point, b: Point) -> Optional[Contour]:
    """Retângulo por dois cantos opostos.

    Args:
        a (Point): Primeiro canto.
        b (Point): Canto oposto.

    Returns:
        Optional[Contour]: Contorno, ou None se não tiver área.
    """
    if abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6:
        return None
    return make_contour([a, (b[0], a[1]), b, (a[0], b[1])], True)


def circle(center: Point, radius: float) -> Optional[Contour]:
    """Círculo por centro e raio.

    Args:
        center (Point): Centro.
        radius (float): Raio em mm.

    Returns:
        Optional[Contour]: Contorno, ou None se o raio não for positivo.
    """
    if radius <= 1e-6:
        return None
    return make_contour(arc_points(center[0], center[1], radius, 0, 360), True)


def polygon(center: Point, vertex: Point, sides: int) -> Optional[Contour]:
    """Polígono regular.

    Args:
        center (Point): Centro.
        vertex (Point): Um dos vértices.
        sides (int): Número de lados (3 a 200).

    Returns:
        Optional[Contour]: Contorno, ou None se for degenerado.

    Raises:
        ValueError: Se o número de lados for inválido.
    """
    if not 3 <= sides <= 200:
        raise ValueError("O polígono deve ter de 3 a 200 lados.")
    radius = distance(center, vertex)
    if radius <= 1e-6:
        return None
    start = math.atan2(vertex[1] - center[1], vertex[0] - center[0])
    step = 2 * math.pi / sides
    return make_contour(
        [
            (
                center[0] + radius * math.cos(start + i * step),
                center[1] + radius * math.sin(start + i * step),
            )
            for i in range(sides)
        ],
        True,
    )


def arc_through(a: Point, b: Point, c: Point) -> Optional[Contour]:
    """Arco que começa em ``a``, passa por ``b`` e termina em ``c``.

    Args:
        a (Point): Início.
        b (Point): Ponto intermediário.
        c (Point): Fim.

    Returns:
        Optional[Contour]: Caminho aberto; None se os pontos forem alinhados.
    """
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-9:
        return None
    sq = [p[0] ** 2 + p[1] ** 2 for p in (a, b, c)]
    ux = (sq[0] * (b[1] - c[1]) + sq[1] * (c[1] - a[1]) + sq[2] * (a[1] - b[1])) / d
    uy = (sq[0] * (c[0] - b[0]) + sq[1] * (a[0] - c[0]) + sq[2] * (b[0] - a[0])) / d
    angles = [math.degrees(math.atan2(p[1] - uy, p[0] - ux)) for p in (a, b, c)]
    to_mid = (angles[1] - angles[0]) % 360
    to_end = (angles[2] - angles[0]) % 360
    sweep = to_end if to_mid < to_end else to_end - 360
    return make_contour(
        arc_points(ux, uy, distance(a, (ux, uy)), angles[0], sweep), False
    )


def transform(contour: Contour, move: Callable[[Point], Point]) -> Contour:
    """Cria uma cópia com os pontos transformados.

    Args:
        contour (Contour): Original.
        move (Callable): Função aplicada a cada ponto.

    Returns:
        Contour: Cópia independente.
    """
    return replace(contour, points=[move(p) for p in contour.points], extra={})


def translated(contour: Contour, dx: float, dy: float) -> Contour:
    """Desloca um contorno.

    Args:
        contour (Contour): Original.
        dx (float): Deslocamento X.
        dy (float): Deslocamento Y.

    Returns:
        Contour: Cópia deslocada.
    """
    return transform(contour, lambda p: (p[0] + dx, p[1] + dy))


def center_of(contours: List[Contour]) -> Point:
    """Centro da caixa envolvente.

    Args:
        contours (List[Contour]): Contornos.

    Returns:
        Point: Centro; origem se a lista estiver vazia.
    """
    box = bounds(contours)
    if box is None:
        return 0.0, 0.0
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def rotated(contour: Contour, angle: float, about: Point) -> Contour:
    """Gira um contorno (graus, anti-horário).

    Args:
        contour (Contour): Original.
        angle (float): Ângulo em graus.
        about (Point): Centro da rotação.

    Returns:
        Contour: Cópia girada.
    """
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    x0, y0 = about
    return transform(
        contour,
        lambda p: (
            x0 + (p[0] - x0) * c - (p[1] - y0) * s,
            y0 + (p[0] - x0) * s + (p[1] - y0) * c,
        ),
    )


def scaled(contour: Contour, factor: float, about: Point) -> Contour:
    """Aumenta ou reduz um contorno.

    Args:
        contour (Contour): Original.
        factor (float): Fator maior que zero.
        about (Point): Ponto fixo.

    Returns:
        Contour: Cópia redimensionada.

    Raises:
        ValueError: Se o fator não for positivo.
    """
    if not factor > 0 or not math.isfinite(factor):
        raise ValueError("A escala deve ser maior que zero.")
    x0, y0 = about
    return transform(
        contour,
        lambda p: (x0 + (p[0] - x0) * factor, y0 + (p[1] - y0) * factor),
    )


def mirrored(contour: Contour, horizontal: bool, about: Point) -> Contour:
    """Espelha um contorno.

    Args:
        contour (Contour): Original.
        horizontal (bool): True inverte esquerda e direita.
        about (Point): Ponto por onde passa o eixo.

    Returns:
        Contour: Cópia espelhada.
    """
    x0, y0 = about
    if horizontal:
        return transform(contour, lambda p: (2 * x0 - p[0], p[1]))
    return transform(contour, lambda p: (p[0], 2 * y0 - p[1]))


def parse_point(text: str, last: Optional[Point], toward: Point) -> Point:
    """Interpreta um ponto digitado.

    Formatos: ``x;y``, ``@dx;dy`` (a partir do último ponto) ou um só número,
    que é a distância do último ponto na direção do mouse. Vírgula é decimal.

    Args:
        text (str): Texto digitado.
        last (Optional[Point]): Último ponto clicado.
        toward (Point): Posição atual do mouse.

    Returns:
        Point: Ponto em mm.

    Raises:
        ValueError: Se o texto for inválido.
    """
    raw = text.strip()
    relative = raw.startswith("@")
    try:
        values = [float(v.replace(",", ".")) for v in raw.lstrip("@").split(";")]
    except ValueError:
        raise ValueError("Use x;y, @dx;dy ou um comprimento.")
    if not all(math.isfinite(v) for v in values) or len(values) not in (1, 2):
        raise ValueError("Use x;y, @dx;dy ou um comprimento.")
    if len(values) == 1:
        if last is None:
            raise ValueError("Informe x;y para o primeiro ponto.")
        size = distance(last, toward)
        ux, uy = (
            ((toward[0] - last[0]) / size, (toward[1] - last[1]) / size)
            if size > 1e-9
            else (1.0, 0.0)
        )
        return last[0] + ux * values[0], last[1] + uy * values[0]
    if relative:
        base = last or (0.0, 0.0)
        return base[0] + values[0], base[1] + values[1]
    return values[0], values[1]
