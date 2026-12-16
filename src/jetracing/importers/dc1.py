"""Importador dos desenhos ``.dc1``.

O formato não tem documentação; a estrutura abaixo foi obtida analisando um
arquivo da versão 1.06. Cada objeto tem um cabeçalho de 21 bytes: número
(uint32), tipo (uint16), camada (uint16), cor, espessura (float32 na posição
16) e um byte final. Depois vêm os dados, conforme o tipo:

* 1, linha: quatro float64 (x1, y1, x2, y2).
* 4, polilinha: primeiro ponto, quantidade (uint32), pontos (x, y, bulge) e a
  caixa envolvente (quatro float64).
"""

import math
import re
import struct
from typing import List, Optional, Tuple

from ..core.geometry import Contour, Point, arc_points, make_contour
from .base import DrawingError, ImportResult

_HEADER = 21
_LINE, _POLYLINE = 1, 4
_LIMIT = 1e7
_UNITS = {"millimeter": 1.0, "centimeter": 10.0, "meter": 1000.0, "inch": 25.4}
_START = re.compile(rb"v1\.00\x00{4}(.{4})\x01\x00\x00\x00\x1c\x00", re.DOTALL)


def _valid(values) -> bool:
    """Confere se são coordenadas possíveis."""
    # Reason: números minúsculos, como 1e-250, denunciam bytes de outra coisa.
    return all(v == 0 or 1e-30 < abs(v) < _LIMIT for v in values)


def _segment(a: Tuple[float, float, float], b: Point) -> List[Point]:
    """Pontos de um trecho, sem o primeiro; o bulge define o arco."""
    x0, y0, bulge = a
    chord = math.hypot(b[0] - x0, b[1] - y0)
    if abs(bulge) < 1e-6 or not math.isfinite(bulge) or chord < 1e-9:
        return [b]
    half = 2 * math.atan(bulge)  # Metade do ângulo do arco, com sinal.
    reach = chord / 2 / math.tan(half)
    cx = (x0 + b[0]) / 2 - (b[1] - y0) / chord * reach
    cy = (y0 + b[1]) / 2 + (b[0] - x0) / chord * reach
    radius = math.hypot(x0 - cx, y0 - cy)
    start = math.degrees(math.atan2(y0 - cy, x0 - cx))
    return arc_points(cx, cy, radius, start, math.degrees(2 * half))[1:-1] + [b]


def _read_object(data: bytes, pos: int) -> Optional[Tuple[int, List[Point]]]:
    """Lê um objeto conhecido.

    Args:
        data (bytes): Arquivo inteiro.
        pos (int): Início do cabeçalho.

    Returns:
        Optional[tuple]: Posição seguinte e pontos; None se não reconhecido.
    """
    body = pos + _HEADER
    try:
        kind = struct.unpack_from("<H", data, pos + 4)[0]
        width = struct.unpack_from("<f", data, pos + 16)[0]
        if not 0.001 <= width <= 1000 or data[pos + 20] > 1:
            return None
        if kind == _LINE:
            x1, y1, x2, y2 = struct.unpack_from("<4d", data, body)
            if _valid((x1, y1, x2, y2)):
                return body + 32, [(x1, y1), (x2, y2)]
        elif kind == _POLYLINE:
            x, y, count = struct.unpack_from("<ddI", data, body)
            end = body + 20 + 24 * count
            if count < 1 or end + 32 > len(data):
                return None
            raw = [struct.unpack_from("<3d", data, body + 20 + 24 * k)
                   for k in range(count)]  # fmt: skip
            if raw[0][:2] != (x, y) or not all(_valid(p[:2]) for p in raw):
                return None
            points: List[Point] = [(x, y)]
            # Reason: o bulge do último ponto não é usado e pode conter lixo.
            for a, b in zip(raw, raw[1:]):
                points += _segment(a, (b[0], b[1]))
            return end + 32, points
    except struct.error:
        pass
    return None


def _unit_factor(data: bytes) -> Tuple[float, List[str]]:
    """Lê a unidade do desenho.

    Args:
        data (bytes): Arquivo inteiro.

    Returns:
        tuple: Fator para milímetros e avisos.
    """
    at = data.find(b"dkV")
    if at >= 0 and len(data) > at + 20:
        size = struct.unpack_from("<I", data, at + 16)[0]
        name = data[at + 20 : at + 20 + min(size, 40)].decode("latin-1").lower()
        if name in _UNITS:
            return _UNITS[name], []
    return 1.0, ["Unidade não reconhecida; as medidas foram lidas como mm."]


def load_dc1(path: str) -> ImportResult:
    """Lê um desenho ``.dc1``.

    Args:
        path (str): Caminho.

    Returns:
        ImportResult: Linhas e polilinhas em mm.

    Raises:
        DrawingError: Se o arquivo não for reconhecido.
    """
    with open(path, "rb") as handle:
        data = handle.read()
    if not data.startswith(b"dc1V"):
        raise DrawingError("O arquivo não é um desenho .dc1 válido.")
    start = _START.search(data)
    if not start:
        raise DrawingError(
            "Esta versão de arquivo .dc1 não foi reconhecida.\n"
            "No programa de origem, exporte o desenho como DXF."
        )
    # O primeiro objeto é a folha de impressão, que não é cortada.
    expected = struct.unpack("<I", start.group(1))[0] - 1
    factor, warnings = _unit_factor(data)
    contours: List[Contour] = []
    found, last, pos = 0, 1, start.end()
    while found < expected and pos + _HEADER < len(data):
        number = struct.unpack_from("<I", data, pos)[0]
        item = _read_object(data, pos) if last < number < last + 5000 else None
        if item is None:
            pos += 1  # Objeto desconhecido: procura o próximo cabeçalho.
            continue
        pos, points = item
        found, last = found + 1, number
        scaled = [(x * factor, y * factor) for x, y in points]
        contour = make_contour(scaled, False)
        if contour:
            contours.append(contour)
    if found < expected:
        warnings.append(
            "%d objeto(s) do arquivo não foram reconhecidos (por exemplo, textos ou "
            "círculos). Confira o desenho; se faltar algo, exporte como DXF."
            % (expected - found)
        )
    return ImportResult(contours, warnings)
