"""Importador DXF."""

from collections import Counter
from typing import Iterable, List, Tuple

import ezdxf
from ezdxf import path as ezpath
from ezdxf import recover
from ezdxf.disassemble import recursive_decompose

from ..core.geometry import FLATTEN_TOLERANCE, Contour, bounds, make_contour
from .base import DrawingError, ImportResult

_CURVES = {
    "LINE",
    "ARC",
    "CIRCLE",
    "ELLIPSE",
    "SPLINE",
    "HELIX",
    "LWPOLYLINE",
    "POLYLINE",
}
_TEXTS = {"TEXT", "ATTRIB"}
# Acima disto (mm) a unidade declarada no arquivo é considerada errada.
MAX_PART_SIZE = 10000.0
# $INSUNITS -> mm. Reason: tabela própria porque a do ezdxf varia por versão.
_UNITS = {
    1: ("polegadas", 25.4),
    2: ("pés", 304.8),
    4: ("milímetros", 1.0),
    5: ("centímetros", 10.0),
    6: ("metros", 1000.0),
    8: ("micropolegadas", 2.54e-5),
    9: ("mils", 0.0254),
    10: ("jardas", 914.4),
    13: ("mícrons", 0.001),
    14: ("decímetros", 100.0),
}


def _read(path: str):
    """Abre o DXF, recorrendo ao modo de recuperação se necessário.

    Args:
        path (str): Caminho.

    Returns:
        Drawing: Documento ezdxf.

    Raises:
        DrawingError: Se o arquivo não puder ser lido.
    """
    try:
        return ezdxf.readfile(path)
    except Exception:  # noqa: BLE001 - qualquer falha leva à recuperação.
        try:
            doc, _ = recover.readfile(path)
            return doc
        except Exception as exc:  # noqa: BLE001
            raise DrawingError(
                "Não foi possível ler o DXF. Salve-o novamente no CAD como "
                "DXF R2000 ou R2010.\nDetalhe: %s" % exc
            )


def _text_paths(entity) -> Iterable:
    """Converte um texto em contornos.

    Args:
        entity (DXFEntity): TEXT ou ATTRIB.

    Returns:
        Iterable: Caminhos ezdxf.
    """
    # Reason: carregado sob demanda; procurar fontes do sistema é demorado.
    from ezdxf.addons import text2path

    return text2path.make_paths_from_entity(entity)


def load_dxf(path: str) -> ImportResult:
    """Lê um DXF e converte tudo em contornos em mm.

    Args:
        path (str): Caminho.

    Returns:
        ImportResult: Contornos e avisos do que foi ignorado.
    """
    doc = _read(path)
    warnings: List[str] = []
    code = int(doc.header.get("$INSUNITS", 0) or 0)
    name, factor = _UNITS.get(code, ("", 1.0))
    contours, notes = _extract(doc, factor)
    box = bounds(contours)
    size = max(box[2] - box[0], box[3] - box[1]) if box else 0.0
    if factor > 1.0 and size > MAX_PART_SIZE:
        # Reason: muitos programas gravam "metros" em desenhos feitos em mm.
        contours, notes = _extract(doc, 1.0)
        warnings.append(
            "O DXF informa %s, mas a peça teria %.0f m. Foi considerado "
            "milímetros: confira as dimensões." % (name, size / 1000)
        )
    elif not name:
        warnings.append("O DXF não informa a unidade; foi considerado milímetros.")
    elif factor != 1.0:
        warnings.append("Desenho em %s, convertido para milímetros." % name)
    return ImportResult(contours, warnings + notes)


def _extract(doc, factor: float) -> Tuple[List[Contour], List[str]]:
    """Converte as entidades do modelspace em contornos.

    Args:
        doc (Drawing): Documento ezdxf.
        factor (float): Fator de conversão para mm.

    Returns:
        Tuple[List[Contour], List[str]]: Contornos e avisos.
    """
    warnings: List[str] = []
    hidden = {
        layer.dxf.name.lower()
        for layer in doc.layers
        if layer.is_off() or layer.is_frozen()
    }
    ignored: Counter = Counter()
    contours: List[Contour] = []
    skipped_hidden = texts = 0
    for entity in recursive_decompose(doc.modelspace()):
        kind = entity.dxftype()
        layer = entity.dxf.get("layer", "0")
        if layer.lower() in hidden or entity.dxf.get("invisible", 0):
            skipped_hidden += 1
            continue
        try:
            if kind in _CURVES:
                paths = [ezpath.make_path(entity)]
            elif kind in _TEXTS:
                paths = list(_text_paths(entity))
                texts += bool(paths)
            else:
                ignored[kind] += 1
                continue
            for item in paths:
                for sub in item.sub_paths() if item.has_sub_paths else [item]:
                    if len(sub) == 0:
                        continue
                    pts = [
                        (v.x * factor, v.y * factor)
                        for v in sub.flattening(FLATTEN_TOLERANCE / factor, segments=4)
                    ]
                    contour = make_contour(pts, False, layer)
                    if contour:
                        contours.append(contour)
        except Exception:  # noqa: BLE001 - uma entidade ruim não impede as demais.
            ignored[kind] += 1
    if texts:
        warnings.append(
            "%d texto(s) convertido(s) em contornos; a fonte pode ser diferente."
            % texts
        )
    if skipped_hidden:
        warnings.append("%d objeto(s) em camadas ocultas ignorado(s)." % skipped_hidden)
    if ignored:
        listing = ", ".join("%s (%d)" % item for item in sorted(ignored.items()))
        warnings.append("Objetos não suportados e ignorados: %s." % listing)
    return contours, warnings
