"""Importação de desenhos: ponto de entrada único para desktop e web."""

import os
from typing import Callable, Dict

from ..core.geometry import bounds, join_contours
from .base import DrawingError, ImportResult
from .dc1 import load_dc1
from .dxf import load_dxf
from .gcode import load_gcode
from .json_shapes import load_json
from .svg import load_svg

GCODE_EXTENSIONS = (".nc", ".tap", ".gcode", ".ngc", ".cnc", ".txt")
_LOADERS: Dict[str, Callable[[str], ImportResult]] = {
    ".dxf": load_dxf,
    ".svg": load_svg,
    ".dc1": load_dc1,
    ".json": load_json,
}
_LOADERS.update({ext: load_gcode for ext in GCODE_EXTENSIONS})
SUPPORTED_EXTENSIONS = tuple(_LOADERS)

_HINTS = {
    ".dwg": "Arquivos DWG não são suportados. No CAD, salve como DXF.",
    ".cdr": "Arquivos CorelDRAW não são suportados. No Corel, exporte como DXF ou SVG.",
    ".ai": "Arquivos do Illustrator não são suportados. Exporte como SVG ou DXF.",
    ".pdf": "Arquivos PDF não são suportados. Exporte o desenho como SVG ou DXF.",
}


def load_drawing(path: str) -> ImportResult:
    """Carrega um desenho em qualquer formato suportado.

    Args:
        path (str): Caminho do arquivo.

    Returns:
        ImportResult: Contornos em mm e avisos.

    Raises:
        DrawingError: Com mensagem pronta para o usuário.
    """
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path):
        raise DrawingError("Arquivo não encontrado:\n%s" % path)
    if os.path.getsize(path) == 0:
        raise DrawingError("O arquivo está vazio.")
    with open(path, "rb") as handle:
        head = handle.read(6)
    if head[:4] == b"AC10":
        raise DrawingError(_HINTS[".dwg"])
    if ext not in _LOADERS:
        raise DrawingError(
            _HINTS.get(
                ext,
                "Formato não suportado (%s). Use DXF, SVG, DC1, JSON ou G-code." % ext,
            )
        )
    result = _LOADERS[ext](path)
    if ext != ".json" and ext not in GCODE_EXTENSIONS:
        result.contours, repeated = join_contours(result.contours)
        if repeated:
            result.warnings.append("%d contorno(s) repetido(s) removido(s)." % repeated)
    if not result.contours:
        detail = "\n".join(result.warnings)
        raise DrawingError(
            "Nenhum contorno para cortar foi encontrado no arquivo.\n%s" % detail
        )
    box = bounds(result.contours)
    if box and max(box[2] - box[0], box[3] - box[1]) > 10000:
        result.warnings.append(
            "O desenho tem mais de 10 metros. Confira a unidade e a escala."
        )
    return result
