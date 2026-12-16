"""Texto em contornos e exportação para DXF."""

from typing import List

import ezdxf
from ezdxf import path as ezpath

from .geometry import FLATTEN_TOLERANCE, Contour, Point, make_contour


def font_file(name: str, bold: bool = False) -> str:
    """Encontra o arquivo de uma fonte instalada.

    Args:
        name (str): Família (``Arial``) ou arquivo (``arial.ttf``).
        bold (bool): Se procura o negrito.

    Returns:
        str: Nome do arquivo.

    Raises:
        ValueError: Se a fonte não servir para corte.
    """
    from ezdxf.fonts import fonts

    stem = name.strip()
    if stem.lower().endswith((".ttf", ".otf", ".ttc")):
        if not bold:
            return stem
        stem = stem[:-4]
    endings = (" Bold", "bd", "-Bold", "b") if bold else ("", "-Regular", " Regular")
    for ending in endings:
        for base in (stem, stem.replace(" ", "")):
            for suffix in (".ttf", ".otf"):
                if fonts.font_manager.has_font(base + ending + suffix):
                    return base + ending + suffix
    style, weight = ("Bold", 700) if bold else ("Regular", 400)
    face = fonts.font_manager.find_best_match(stem, style, weight)
    # Reason: a busca do ezdxf aceita parecidos, como "Arial Black" por "Arial".
    if face and face.family.lower() == stem.lower():
        return face.filename
    if stem.lower() == "arial":
        return "arial.ttf"  # O ezdxf substitui por uma fonte parecida.
    raise ValueError(
        'A fonte "%s"%s não pode ser usada para corte. Escolha outra.'
        % (name, " em negrito" if bold else "")
    )


def font_families() -> List[str]:
    """Lista as fontes instaladas que podem virar contorno.

    Returns:
        List[str]: Famílias em ordem; ao menos ``Arial``.
    """
    from ezdxf.fonts import fonts

    # Reason: o ezdxf não tem uma lista pública; se mudar, resta a Arial.
    cache = getattr(getattr(fonts.font_manager, "_font_cache", None), "_cache", {})
    names = {
        getattr(getattr(e, "font_face", None), "family", "") for e in cache.values()
    }
    return sorted((n for n in names if n and n[0] not in ".@"), key=str.lower) or [
        "Arial"
    ]


def text_contours(
    text: str,
    height: float,
    position: Point,
    font: str = "arial.ttf",
    bold: bool = False,
) -> List[Contour]:
    """Converte um texto em contornos de corte.

    Args:
        text (str): Texto de uma linha.
        height (float): Altura das letras maiúsculas em mm.
        position (Point): Início da linha de base.
        font (str): Nome da fonte instalada (``Arial``) ou seu arquivo.
        bold (bool): Se usa o negrito da fonte.

    Returns:
        List[Contour]: Contornos das letras.

    Raises:
        ValueError: Se o texto ou a altura forem inválidos, ou sem fonte.
    """
    if not text.strip():
        raise ValueError("Digite o texto.")
    if not height > 0:
        raise ValueError("A altura do texto deve ser maior que zero.")
    # Reason: carregado sob demanda; procurar fontes do sistema é demorado.
    from ezdxf.addons import text2path

    doc = ezdxf.new("R2010")
    doc.styles.add("CORTE", font=font_file(font, bold))
    entity = doc.modelspace().add_text(
        text, dxfattribs={"style": "CORTE", "height": height, "insert": position}
    )
    result: List[Contour] = []
    try:
        for item in text2path.make_paths_from_entity(entity):
            for sub in item.sub_paths() if item.has_sub_paths else [item]:
                if len(sub) == 0:
                    continue
                points = [
                    (v.x, v.y) for v in sub.flattening(FLATTEN_TOLERANCE, segments=4)
                ]
                contour = make_contour(points, True)
                if contour:
                    result.append(contour)
    except Exception as exc:  # noqa: BLE001 - fonte ausente ou corrompida.
        raise ValueError("Não foi possível usar a fonte %s: %s" % (font, exc))
    if not result:
        raise ValueError("A fonte %s não gerou nenhum contorno." % font)
    return result


def export_dxf(contours: List[Contour], path: str) -> None:
    """Grava o desenho como DXF em milímetros.

    Args:
        contours (List[Contour]): Desenho.
        path (str): Destino.
    """
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    space = doc.modelspace()
    for contour in contours:
        attributes = {"layer": contour.layer} if contour.layer.isalnum() else {}
        space.add_lwpolyline(
            contour.points, close=contour.closed, dxfattribs=attributes
        )
    doc.saveas(path)
