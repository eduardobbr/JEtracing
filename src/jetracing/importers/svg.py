"""Importador SVG."""

import math
import re
import xml.etree.ElementTree as ElementTree
from collections import Counter
from typing import Dict, List, Optional, Tuple

from svg.path import Close, Line, Move, parse_path

from ..core.geometry import FLATTEN_TOLERANCE, Contour, Point, make_contour
from .base import DrawingError, ImportResult

# Matriz afim (a, b, c, d, e, f), na ordem usada pelo SVG.
Matrix = Tuple[float, float, float, float, float, float]
_IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_PX = 25.4 / 96.0
_UNITS = {"": _PX, "px": _PX, "mm": 1.0, "cm": 10.0, "in": 25.4}
_UNITS.update({"pt": 25.4 / 72.0, "pc": 25.4 / 6.0, "q": 0.25})
_LENGTH = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)\s*([a-z%]*)", re.I)
_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?", re.I)
_TRANSFORM = re.compile(r"(\w+)\s*\(([^)]*)\)")
_CONTAINERS = {"svg", "g", "a", "switch"}
_SILENT = {"defs", "title", "desc", "metadata", "style", "namedview", "symbol"}
_SILENT |= {"clipPath", "mask", "marker", "pattern", "linearGradient", "script"}
_SILENT |= {"radialGradient", "filter"}


def _multiply(m: Matrix, n: Matrix) -> Matrix:
    """Compõe duas matrizes: aplica ``n`` e depois ``m``.

    Args:
        m (Matrix): Transformação externa.
        n (Matrix): Transformação interna.

    Returns:
        Matrix: Produto.
    """
    return (
        m[0] * n[0] + m[2] * n[1],
        m[1] * n[0] + m[3] * n[1],
        m[0] * n[2] + m[2] * n[3],
        m[1] * n[2] + m[3] * n[3],
        m[0] * n[4] + m[2] * n[5] + m[4],
        m[1] * n[4] + m[3] * n[5] + m[5],
    )


def _parse_transform(text: str) -> Matrix:
    """Interpreta o atributo ``transform``.

    Args:
        text (str): Valor do atributo.

    Returns:
        Matrix: Transformação composta.
    """
    result = _IDENTITY
    for name, args in _TRANSFORM.findall(text or ""):
        v = [float(x) for x in _NUMBER.findall(args)]
        if name == "matrix" and len(v) == 6:
            step: Matrix = (v[0], v[1], v[2], v[3], v[4], v[5])
        elif name == "translate" and v:
            step = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and v:
            step = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            x, y = (v[1], v[2]) if len(v) > 2 else (0.0, 0.0)
            step = (c, s, -s, c, x - c * x + s * y, y - s * x - c * y)
        elif name == "skewX" and v:
            step = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY" and v:
            step = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            raise DrawingError("Transformação SVG não reconhecida: %s" % name)
        result = _multiply(result, step)
    return result


def _length(text: Optional[str]) -> Optional[float]:
    """Converte um comprimento absoluto em mm.

    Args:
        text (Optional[str]): Valor, como ``100mm``.

    Returns:
        Optional[float]: Milímetros; None para porcentagem ou ausência.
    """
    match = _LENGTH.match(text or "")
    if not match or match.group(2).lower() not in _UNITS:
        return None
    return float(match.group(1)) * _UNITS[match.group(2).lower()]


def _flatten(segment, tolerance: float) -> List[complex]:
    """Aproxima um segmento curvo por pontos, sem o ponto inicial.

    Args:
        segment: Segmento do svg.path.
        tolerance (float): Erro máximo em unidades do desenho.

    Returns:
        List[complex]: Pontos.
    """
    if isinstance(segment, (Line, Close)):
        return [segment.end]
    # Reason: oito trechos iniciais evitam que uma curva em S simétrica
    # pareça reta quando só o ponto médio é testado.
    points: List[complex] = []
    grid = [(i / 8.0, segment.point(i / 8.0)) for i in range(9)]
    for (t0, p0), (t1, p1) in zip(grid, grid[1:]):
        stack = [(t0, p0, t1, p1, 0)]
        while stack:
            a, pa, b, pb, depth = stack.pop()
            mid = (a + b) / 2
            pm = segment.point(mid)
            if depth < 12 and abs(pm - (pa + pb) / 2) > tolerance:
                stack.append((mid, pm, b, pb, depth + 1))
                stack.append((a, pa, mid, pm, depth + 1))
            else:
                points.append(pb)
    return points


def _shape_path(tag: str, node: Dict[str, str]) -> str:
    """Converte formas básicas em dados de ``path``.

    Args:
        tag (str): Nome do elemento.
        node (dict): Atributos.

    Returns:
        str: Comandos SVG; vazio se a forma não tiver tamanho.
    """

    def get(name: str, default: float = 0.0) -> float:
        match = _LENGTH.match(node.get(name, ""))
        if not match:
            return default
        unit = match.group(2).lower()
        # Reason: dentro do desenho, 1 unidade equivale a 1 px.
        return float(match.group(1)) * (_UNITS.get(unit, _PX) / _PX)

    if tag == "path":
        return node.get("d", "")
    if tag == "line":
        return "M%r,%r L%r,%r" % (get("x1"), get("y1"), get("x2"), get("y2"))
    if tag in ("polyline", "polygon"):
        v = [float(x) for x in _NUMBER.findall(node.get("points", ""))]
        pairs = ["%r,%r" % p for p in zip(v[::2], v[1::2])]
        if len(pairs) < 2:
            return ""
        return "M" + " L".join(pairs) + (" Z" if tag == "polygon" else "")
    if tag in ("circle", "ellipse"):
        rx = get("r") if tag == "circle" else get("rx")
        ry = get("r") if tag == "circle" else get("ry")
        cx, cy = get("cx"), get("cy")
        if rx <= 0 or ry <= 0:
            return ""
        arc = "A%r,%r 0 0 1 " % (rx, ry)
        return "M%r,%r %s%r,%r %s%r,%r Z" % (
            (cx + rx, cy, arc, cx - rx, cy, arc, cx + rx, cy)
        )
    x, y, w, h = get("x"), get("y"), get("width"), get("height")
    if w <= 0 or h <= 0:
        return ""
    rx, ry = get("rx", -1), get("ry", -1)
    rx, ry = (ry if rx < 0 else rx), (rx if ry < 0 else ry)
    rx, ry = min(max(rx, 0), w / 2), min(max(ry, 0), h / 2)
    if rx == 0 or ry == 0:
        return "M%r,%r h%r v%r h%r Z" % (x, y, w, h, -w)
    arc = "a%r,%r 0 0 1 " % (rx, ry)
    return "M%r,%r h%r %s%r,%r v%r %s%r,%r h%r %s%r,%r v%r %s%r,%r Z" % (
        (x + rx, y, w - 2 * rx, arc, rx, ry, h - 2 * ry, arc, -rx, ry)
        + (2 * rx - w, arc, -rx, -ry, 2 * ry - h, arc, rx, -ry)
    )


class _Reader:
    """Percorre a árvore do SVG acumulando contornos."""

    def __init__(self, root: ElementTree.Element) -> None:
        """Indexa os elementos para resolver ``<use>``.

        Args:
            root (Element): Elemento raiz.
        """
        self.ids = {e.get("id"): e for e in root.iter() if e.get("id")}
        self.contours: List[Contour] = []
        self.ignored: Counter = Counter()

    def visit(self, node: ElementTree.Element, matrix: Matrix, depth: int = 0) -> None:
        """Processa um elemento e seus filhos.

        Args:
            node (Element): Elemento.
            matrix (Matrix): Transformação acumulada.
            depth (int): Profundidade, para barrar referências circulares.
        """
        if not isinstance(node.tag, str) or depth > 60:
            return
        tag = node.tag.split("}")[-1]
        style = node.get("style", "").replace(" ", "")
        if tag in _SILENT and not (tag == "symbol" and depth):
            return
        if node.get("display") == "none" or "display:none" in style:
            return
        if depth:
            matrix = _multiply(matrix, _parse_transform(node.get("transform", "")))
        if tag in _CONTAINERS or tag == "symbol":
            for child in node:
                if child.tag != node.tag or tag != "symbol":
                    self.visit(child, matrix, depth + 1)
        elif tag == "use":
            ref = node.get("href") or node.get("{http://www.w3.org/1999/xlink}href", "")
            target = self.ids.get(ref.lstrip("#"))
            if target is None:
                self.ignored["use"] += 1
                return
            x, y = (float(node.get(k, "0") or 0) for k in "xy")
            self.visit(target, _multiply(matrix, (1, 0, 0, 1, x, y)), depth + 1)
        elif tag in (
            "path", "line", "polyline", "polygon", "circle", "ellipse", "rect",
        ):  # fmt: skip
            self._add(_shape_path(tag, dict(node.attrib)), matrix, node.get("id", ""))
        else:
            self.ignored[tag] += 1

    def _add(self, data: str, matrix: Matrix, name: str) -> None:
        """Acrescenta um ``path`` já transformado.

        Args:
            data (str): Comandos do caminho.
            matrix (Matrix): Transformação até mm.
            name (str): Identificador.
        """
        a, b, c, d, e, f = matrix
        size = max(math.hypot(a, b), math.hypot(c, d), 1e-9)
        current: List[Point] = []

        def flush(closed: bool) -> None:
            contour = make_contour(current, closed, name) if current else None
            if contour:
                self.contours.append(contour)
            del current[:]

        def convert(p: complex) -> Point:
            return a * p.real + c * p.imag + e, b * p.real + d * p.imag + f

        for segment in parse_path(data) if data.strip() else []:
            if isinstance(segment, Move):
                flush(False)
                current.append(convert(segment.end))
                continue
            if not current:
                current.append(convert(segment.start))
            current.extend(
                convert(p) for p in _flatten(segment, FLATTEN_TOLERANCE / size)
            )
            if isinstance(segment, Close):
                flush(True)
        flush(False)


def load_svg(path: str) -> ImportResult:
    """Lê um SVG, convertendo para mm e invertendo o eixo Y.

    Args:
        path (str): Caminho.

    Returns:
        ImportResult: Contornos e avisos.

    Raises:
        DrawingError: Se o arquivo não for um SVG legível.
    """
    try:
        root = ElementTree.parse(path).getroot()
    except (ElementTree.ParseError, ValueError, LookupError) as exc:
        raise DrawingError("SVG inválido: %s" % exc)
    if root.tag.split("}")[-1] != "svg":
        raise DrawingError("O arquivo não é um SVG.")
    warnings: List[str] = []
    width, height = _length(root.get("width")), _length(root.get("height"))
    box = [float(x) for x in _NUMBER.findall(root.get("viewBox", ""))]
    x0 = y0 = 0.0
    sx = sy = _PX
    if len(box) == 4 and box[2] > 0 and box[3] > 0:
        x0, y0 = box[0], box[1]
        scales = [s / v for s, v in ((width, box[2]), (height, box[3])) if s]
        if scales:
            # Reason: o SVG preserva a proporção por padrão.
            sx = sy = min(scales)
    if not width and not height:
        warnings.append(
            "O SVG não informa o tamanho real; foi usado 96 pontos/polegada."
        )
    reader = _Reader(root)
    try:
        reader.visit(root, (sx, 0.0, 0.0, -sy, -x0 * sx, y0 * sy))
    except DrawingError:
        raise
    except Exception as exc:  # noqa: BLE001 - caminho malformado.
        raise DrawingError("O SVG contém um desenho que não pôde ser lido: %s" % exc)
    if reader.ignored:
        listing = ", ".join("%s (%d)" % i for i in sorted(reader.ignored.items()))
        warnings.append("Elementos não suportados e ignorados: %s." % listing)
        if "text" in reader.ignored:
            warnings.append("Converta os textos em curvas antes de exportar o SVG.")
    return ImportResult(reader.contours, warnings)
