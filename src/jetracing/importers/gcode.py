"""Importador de G-code: recupera os trajetos de corte."""

import math
import re
from typing import Dict, List, Optional, Set, Tuple

from ..core.geometry import Contour, Point, arc_points, make_contour
from .base import DrawingError, ImportResult

_WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_COMMENT = re.compile(r"\([^)]*\)|;.*|%.*")


def _arc(
    start: Point, end: Point, words: Dict[str, float], cw: bool, absolute: bool
) -> List[Point]:
    """Converte G2/G3 em pontos.

    Args:
        start (Point): Posição atual.
        end (Point): Destino.
        words (dict): Palavras I, J ou R já em mm.
        cw (bool): True para G2.
        absolute (bool): True se I e J são absolutos (G90.1).

    Returns:
        List[Point]: Pontos após o início.

    Raises:
        ValueError: Se o arco for inconsistente.
    """
    if "R" in words:
        r = words["R"]
        dx, dy = end[0] - start[0], end[1] - start[1]
        chord = math.hypot(dx, dy)
        if chord < 1e-9 or chord > 2 * abs(r) + 0.01:
            raise ValueError("arco com raio inválido")
        h = math.sqrt(max(0.0, r * r - chord * chord / 4))
        # Reason: R positivo é o arco menor; negativo é o maior.
        side = -1 if cw == (r > 0) else 1
        cx = (start[0] + end[0]) / 2 - side * h * dy / chord
        cy = (start[1] + end[1]) / 2 + side * h * dx / chord
    elif "I" in words or "J" in words:
        base = (0.0, 0.0) if absolute else start
        cx = words.get("I", start[0] if absolute else 0.0) + base[0]
        cy = words.get("J", start[1] if absolute else 0.0) + base[1]
    else:
        raise ValueError("arco sem centro nem raio")
    radius = math.hypot(start[0] - cx, start[1] - cy)
    if abs(math.hypot(end[0] - cx, end[1] - cy) - radius) > max(0.5, radius * 0.01):
        raise ValueError("arco com centro incompatível (confira o IJ Mode)")
    a0 = math.degrees(math.atan2(start[1] - cy, start[0] - cx))
    a1 = math.degrees(math.atan2(end[1] - cy, end[0] - cx))
    sweep = (a0 - a1) % 360.0 if cw else (a1 - a0) % 360.0
    if sweep < 1e-6 or math.hypot(end[0] - start[0], end[1] - start[1]) < 1e-6:
        sweep = 360.0
    return arc_points(cx, cy, radius, a0, -sweep if cw else sweep)[1:-1] + [end]


def parse_gcode(text: str) -> ImportResult:
    """Interpreta G0/G1/G2/G3 no plano XY.

    Args:
        text (str): Programa.

    Returns:
        ImportResult: Um contorno para cada trecho contínuo de corte.

    Raises:
        DrawingError: Se um arco não puder ser interpretado.
    """
    contours: List[Contour] = []
    ignored: Set[str] = set()
    position: Point = (0.0, 0.0)
    chain: List[Point] = []
    unit, absolute, ij_absolute = 1.0, True, False
    motion: Optional[int] = None

    def flush() -> None:
        contour = make_contour(chain) if len(chain) > 1 else None
        if contour:
            contours.append(contour)
        del chain[:]

    for number, raw in enumerate(text.splitlines(), 1):
        pairs: List[Tuple[str, float]] = [
            (k, float(v)) for k, v in _WORD.findall(_COMMENT.sub("", raw).upper())
        ]
        words: Dict[str, float] = {}
        offset_command = False
        for letter, value in pairs:
            if letter != "G":
                words[letter] = value
                continue
            if value in (0, 1, 2, 3):
                motion = int(value)
            elif value in (20, 21):
                unit = 25.4 if value == 20 else 1.0
            elif value in (90, 91):
                absolute = value == 90
            elif abs(value - 90.1) < 1e-6 or abs(value - 91.1) < 1e-6:
                ij_absolute = value < 91
            elif value in (4, 10, 28, 30, 52, 92):
                offset_command = True
                if value != 4:
                    ignored.add("G%g" % value)
            elif value in (41, 42, 18, 19) or 81 <= value <= 89:
                ignored.add("G%g" % value)
        if any(k in words for k in "ABCUVW"):
            ignored.add("eixos além de X e Y")
        if offset_command or motion is None or not ("X" in words or "Y" in words):
            if not (motion in (2, 3) and ("I" in words or "J" in words)):
                continue
        target = []
        for axis, current in zip("XY", position):
            if axis not in words:
                target.append(current)
            else:
                target.append(words[axis] * unit + (0.0 if absolute else current))
        end = (target[0], target[1])
        if motion == 0:
            flush()
        else:
            if not chain:
                chain.append(position)
            if motion == 1:
                chain.append(end)
            else:
                scaled = {k: v * unit for k, v in words.items() if k in "IJR"}
                try:
                    chain.extend(_arc(position, end, scaled, motion == 2, ij_absolute))
                except ValueError as exc:
                    raise DrawingError("G-code, linha %d: %s." % (number, exc))
        position = end
    flush()
    warnings = []
    if ignored:
        warnings.append("Comandos ignorados: %s." % ", ".join(sorted(ignored)))
    return ImportResult(contours, warnings)


def load_gcode(path: str) -> ImportResult:
    """Lê um arquivo de G-code.

    Args:
        path (str): Caminho.

    Returns:
        ImportResult: Trajetos de corte.
    """
    with open(path, encoding="latin-1") as handle:
        return parse_gcode(handle.read())
