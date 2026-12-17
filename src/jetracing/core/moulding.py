"""Perfis de moldura escritos como uma receita curta, de baixo para cima."""

import math
import re
from typing import List, Tuple

from .geometry import Contour, Point, make_contour

TOLERANCE = 0.02  # Afastamento máximo entre a curva e os trechos retos, em mm.
_TOKEN = re.compile(r"([LCOSZB])(-?[\d.]+),(-?[\d.]+)$")
Step = Tuple[str, float, float]


def quarter(a: Point, b: Point, upright: bool) -> List[Point]:
    """Quarto de elipse entre dois pontos.

    Args:
        a (Point): Início.
        b (Point): Fim.
        upright (bool): Sai na vertical e chega na horizontal; senão, o contrário.

    Returns:
        List[Point]: Pontos, com as duas pontas.
    """
    w, h = b[0] - a[0], b[1] - a[1]
    count = _pieces(max(abs(w), abs(h)))
    turns = [math.pi / 2 * i / count for i in range(count + 1)]
    if upright:
        return [(b[0] - w * math.cos(t), a[1] + h * math.sin(t)) for t in turns]
    return [(a[0] + w * math.sin(t), b[1] - h * math.cos(t)) for t in turns]


def arc(center: Point, rx: float, ry: float, start: float, sweep: float) -> List[Point]:
    """Trecho de elipse.

    Args:
        center (Point): Centro.
        rx (float): Raio na horizontal.
        ry (float): Raio na vertical.
        start (float): Ângulo inicial, em graus.
        sweep (float): Giro, em graus; positivo é anti-horário.

    Returns:
        List[Point]: Pontos, com as duas pontas.
    """
    # Reason: cada quarto tem um número inteiro de trechos; assim a curva passa
    # pelos extremos e a peça fica com a medida exata.
    count = _pieces(max(rx, ry)) * math.ceil(abs(sweep) / 90)
    turns = [math.radians(start + sweep * i / count) for i in range(count + 1)]
    return [(center[0] + rx * math.cos(t), center[1] + ry * math.sin(t)) for t in turns]


def _pieces(radius: float) -> int:
    """Quantos trechos retos deixam um quarto de volta liso."""
    if radius <= TOLERANCE:
        return 1
    return max(6, math.ceil(math.pi / 4 / math.acos(1 - TOLERANCE / radius)))


def parse(recipe: str) -> List[Step]:
    """Lê uma receita de perfil.

    Cada passo é uma letra com o avanço e a subida, em partes proporcionais:
    ``L`` reta; ``C`` quarto que sai na vertical (côncavo ao avançar); ``O``
    quarto que sai na horizontal (convexo ao avançar); ``S`` é ``O`` e ``C``;
    ``Z`` é ``C`` e ``O``; ``B`` meia-volta que avança e retorna (negativa é um
    canal). ``e`` sobe a espessura da borda.

    Args:
        recipe (str): Passos separados por espaço.

    Returns:
        List[Step]: Passos.

    Raises:
        ValueError: Se algum passo não existir.
    """
    steps: List[Step] = []
    for token in recipe.split():
        match = _TOKEN.match(token)
        if token == "e":
            steps.append(("e", 0.0, 1.0))
        elif match:
            kind, dx, dy = match.group(1), float(match.group(2)), float(match.group(3))
            if kind in "SZ":
                pair = "OC" if kind == "S" else "CO"
                steps += [(k, dx / 2, dy / 2) for k in pair]
            else:
                steps.append((kind, dx, dy))
        else:
            raise ValueError("Passo de perfil desconhecido: %s" % token)
    return steps


def profile(
    recipe: str, width: float, height: float, edge: float, mirrored: bool = False
) -> Contour:
    """Transforma uma receita em perfil fechado, com o canto em (0, 0).

    Args:
        recipe (str): Receita, ver ``parse``.
        width (float): Largura total, em mm.
        height (float): Altura total, em mm.
        edge (float): Espessura no ponto mais fino e das bordas, em mm.
        mirrored (bool): Repete o perfil do outro lado, em vez de costas retas.

    Returns:
        Contour: Perfil fechado.

    Raises:
        ValueError: Se as medidas não formarem um perfil.
    """
    steps = parse(recipe)
    thin, wide = (edge / 2, width / 2) if mirrored else (edge, width)
    x = reach = 0.0
    for kind, dx, _ in steps:
        reach = max(reach, x + dx)
        x += 0.0 if kind == "B" else dx
    rise = sum(dy for kind, _, dy in steps if kind != "e")
    free = height - edge * sum(kind == "e" for kind, _, _ in steps)
    if free <= 0 or wide <= thin:
        raise ValueError("As medidas não formam uma peça.")
    kx, ky = (wide - thin) / reach, free / rise
    here = (thin, 0.0)
    front: List[Point] = [here]
    for kind, dx, dy in steps:
        dx, dy = dx * kx, edge if kind == "e" else dy * ky
        if kind == "B":
            bulge = arc((here[0], here[1] + dy / 2), abs(dx), dy / 2, -90, 180)
            side = 1 if dx > 0 else -1
            front += [(here[0] + side * (px - here[0]), py) for px, py in bulge]
            here = (here[0], here[1] + dy)
            continue
        goal = (here[0] + dx, here[1] + dy)
        front += quarter(here, goal, kind == "C") if kind in "CO" else [goal]
        here = goal
    if mirrored:
        points = [(wide + px, py) for px, py in front]
        points += [(wide - px, py) for px, py in reversed(front)]
    else:
        points = [(0.0, 0.0)] + front + [(0.0, height)]
    return closed_shape(points)


def closed_shape(points: List[Point]) -> Contour:
    """Fecha um contorno, recusando os que não têm área.

    Args:
        points (List[Point]): Pontos.

    Returns:
        Contour: Contorno fechado.

    Raises:
        ValueError: Se não houver área.
    """
    contour = make_contour(points, True)
    if contour is None or not contour.closed:
        raise ValueError("As medidas não formam uma peça.")
    return contour
