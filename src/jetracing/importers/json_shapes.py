"""Importador do formato JSON do JEtracing."""

import json
from typing import Any, Dict, List, Optional

from ..core.geometry import Contour, arc_points, ccw_sweep, clean_points, make_contour
from .base import DrawingError, ImportResult

_PLURALS = {
    "lines": "line",
    "circles": "circle",
    "rectangles": "rectangle",
    "arcs": "arc",
    "polylines": "polyline",
}


def _shape_list(data: Any) -> List[Dict[str, Any]]:
    """Aceita lista, ``{"shapes": [...]}`` e o formato antigo da web.

    Args:
        data (Any): Conteúdo do JSON.

    Returns:
        List[dict]: Lista de formas.

    Raises:
        ValueError: Se a estrutura não for reconhecida.
    """
    if isinstance(data, dict) and "shapes" in data:
        data = data["shapes"]
    if isinstance(data, dict) and any(k in data for k in _PLURALS):
        data = [
            dict(item, type=kind)
            for key, kind in _PLURALS.items()
            for item in data.get(key) or []
        ]
    if not isinstance(data, list):
        raise ValueError("estrutura não reconhecida")
    return data


def _index(shape: Dict[str, Any], name: str, count: int) -> Optional[int]:
    """Lê um índice de vértice válido.

    Args:
        shape (dict): Forma.
        name (str): Nome do campo.
        count (int): Quantidade de vértices.

    Returns:
        Optional[int]: Índice ou None.
    """
    value = shape.get(name)
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < count:
        return value
    return None


def shape_to_contour(shape: Dict[str, Any]) -> Optional[Contour]:
    """Converte uma forma do JSON em contorno.

    Args:
        shape (dict): Forma com o campo ``type``.

    Returns:
        Optional[Contour]: Contorno, ou None se for degenerado.

    Raises:
        ValueError: Se o tipo for desconhecido ou faltar dado.
    """
    kind = shape.get("type")
    layer = str(shape.get("layer") or "")
    try:
        if kind == "line":
            pts = [(shape["x1"], shape["y1"]), (shape["x2"], shape["y2"])]
            return make_contour(pts, False, layer)
        if kind == "rectangle":
            x1, y1, x2, y2 = (float(shape[k]) for k in ("x1", "y1", "x2", "y2"))
            return make_contour([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], True, layer)
        if kind in ("circle", "arc"):
            start, sweep = 0.0, 360.0
            if kind == "arc":
                start = float(shape.get("start_angle", 0))
                sweep = ccw_sweep(start, float(shape.get("end_angle", 180)))
            pts = arc_points(
                float(shape["cx"]),
                float(shape["cy"]),
                float(shape["radius"]),
                start,
                sweep,
            )
            return make_contour(pts, sweep >= 360.0, layer)
        if kind == "polyline":
            raw = [
                (p["x"], p["y"]) if isinstance(p, dict) else (p[0], p[1])
                for p in shape["points"]
            ]
            closed = bool(shape.get("closed", True))
            contour = make_contour(raw, closed, layer)
            if contour and len(contour.points) == len(clean_points(raw, False)) == len(
                raw
            ):
                # Reason: índices só valem se nenhum ponto foi removido.
                count = len(contour.points)
                start = _index(shape, "entry_index", count)
                if start is None:
                    start = _index(shape, "start_index", count)
                contour.start_index = start
                contour.exit_index = _index(shape, "exit_index", count)
            if contour and isinstance(shape.get("clockwise"), bool):
                contour.clockwise = shape["clockwise"]
            return contour
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("forma '%s' incompleta (%s)" % (kind, exc))
    raise ValueError("tipo de forma desconhecido: %r" % (kind,))


def shapes_to_contours(data: Any) -> List[Contour]:
    """Converte o conteúdo de um JSON em contornos.

    Args:
        data (Any): Conteúdo já decodificado.

    Returns:
        List[Contour]: Contornos válidos.

    Raises:
        ValueError: Se alguma forma for inválida.
    """
    result = []
    for number, shape in enumerate(_shape_list(data), 1):
        if not isinstance(shape, dict):
            raise ValueError("forma %d inválida" % number)
        contour = shape_to_contour(shape)
        if contour:
            result.append(contour)
    return result


def load_json(path: str) -> ImportResult:
    """Lê um arquivo JSON.

    Args:
        path (str): Caminho.

    Returns:
        ImportResult: Contornos.

    Raises:
        DrawingError: Se o conteúdo for inválido.
    """
    try:
        # Reason: utf-8-sig aceita arquivos salvos pelo Bloco de Notas.
        with open(path, encoding="utf-8-sig") as handle:
            return ImportResult(shapes_to_contours(json.load(handle)))
    except (ValueError, RecursionError) as exc:
        raise DrawingError("JSON inválido: %s" % exc)
