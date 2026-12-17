"""Catálogo de modelos prontos para obra, separados por uso."""

from typing import Callable, Dict, List, NamedTuple, Optional, Tuple, Union

from . import elements as el
from .cove import cove_profile
from .geometry import Contour
from .moulding import parse, profile

Size = Tuple[float, float, float]
Builder = Callable[[float, float, float], Contour]


class Group(NamedTuple):
    """Uma aba do catálogo.

    Attributes:
        title (str): Nome da aba.
        view (str): O que está em volta: ``cove`` parede e teto, ``wall`` só a
            parede, ``free`` nada.
        hint (str): De que lado a peça está sendo vista.
        labels (Tuple[str, str, str]): Nomes das três medidas.
    """

    title: str
    view: str
    hint: str
    labels: Tuple[str, str, str]


class Model(NamedTuple):
    """Um modelo do catálogo.

    Attributes:
        label (str): Nome mostrado.
        group (str): Chave de ``GROUPS``.
        shape (Union[str, Builder]): Receita de perfil ou função.
        size (Size): Largura, altura e espessura sugeridas, em mm.
        mirrored (bool): A receita é metade de uma peça simétrica.
        edge (Optional[str]): Nome da terceira medida; vazio se não for usada,
            None para o nome comum da aba.
    """

    label: str
    group: str
    shape: Union[str, Builder]
    size: Size
    mirrored: bool = False
    edge: Optional[str] = None


_SIDE = "Peça vista de lado"
_FROM_WALL = ("Quanto avança da parede (mm)", "Altura (mm)", "Espessura da borda (mm)")
_FRONT = ("Largura (mm)", "Altura (mm)", "Largura da faixa (mm)")
GROUPS: Dict[str, Group] = {
    "cove": Group(
        "Sancas", "cove", _SIDE,
        ("Quanto avança no teto (mm)", "Quanto desce na parede (mm)",
         "Espessura da borda (mm)"),
    ),
    "cornice": Group("Cornijas", "wall", _SIDE, _FROM_WALL),
    "frame": Group("Janelas e portas", "wall", _SIDE, _FROM_WALL),
    "sill": Group("Peitoris", "wall", _SIDE, _FROM_WALL),
    "band": Group("Frisos e rodapés", "wall", _SIDE, _FROM_WALL),
    "column": Group(
        "Colunas", "free", "Coluna vista de cima",
        ("Largura (mm)", "Profundidade (mm)", "Espessura (mm)"),
    ),
    "front": Group("Fachada", "free", "Contorno que o fio corta", _FRONT),
}  # fmt: skip


def _cove(key: str) -> Builder:
    """Liga o catálogo aos perfis de sanca originais."""
    return lambda w, h, e: cove_profile(key, w, h, e)


_COVE, _CORNICE, _FRAME = (100, 100, 15), (120, 150, 15), (40, 120, 12)
_SILL, _BAND, _COLUMN = (150, 70, 12), (25, 100, 10), (300, 300, 40)
_HALF, _ARCH = (300, 150, 30), (600, 300, 80)
_THIN = "Espessura no ponto mais fino (mm)"
_SHAFT = "Largura da coluna (mm)"
_BASE = "L6,0 L0,2 L-1,0 L0,.4 B1,2 L0,.4 L-1,0 L0,.4 O-4,2 L0,3"
_CAPITAL = "L0,3 B1,1 L0,.5 L1,0 O4,2 L0,.4 L1,0 L0,2"
_BALUSTER = (
    "L4,0 L0,1.5 L-1.5,0 L0,.6 L-1.5,0 L0,.4 Z2,2 Z-3,6 L0,.4 B1,1 L0,.4"
    " L2.5,0 L0,.6 L1.5,0 L0,1.5"
)
_COPING = "L4,0 L0,1 L1,0 L0,-1 L1,0 L0,2 L-6,2"

# fmt: off
MODELS: Dict[str, Model] = {
    # Sancas
    "cove": Model("Cavada", "cove", _cove("cove"), _COVE),
    "round": Model("Arredondada", "cove", _cove("round"), _COVE),
    "ogee": Model("Ondulada", "cove", _cove("ogee"), _COVE),
    "classic": Model("Clássica", "cove", _cove("classic"), _COVE),
    "straight": Model("Reta", "cove", _cove("straight"), _COVE),
    "led": Model("Com aba para LED", "cove", _cove("led"), _COVE),
    "cove_steps": Model("Em degraus", "cove", "L0,1 L1,0 L0,1 L1,0 L0,1 L1,0 e", _COVE),
    "cove_double": Model("Cavada dupla", "cove", "C4,4 L1,0 L0,1 C4,4 e", _COVE),
    "cove_bead": Model(
        "Com friso redondo", "cove", "C6,5 L1,0 B1.5,2 L0,.5 L2,0 e", _COVE),
    "cove_wave": Model("Ondulada invertida", "cove", "Z8,8 e", _COVE),
    "cove_round_step": Model(
        "Arredondada com degraus", "cove", "L0,1 L1,0 O7,7 L1,0 e", _COVE),
    "cove_led_round": Model(
        "Curva para LED", "cove",
        lambda w, h, e: el.closed_shape(
            el.arc((0, h), w, h, -90, 90) + el.arc((0, h), w - e, h - e, 0, -90)),
        _COVE),
    # Cornijas
    "cornice_classic": Model(
        "Clássica", "cornice", "L0,1 L1,0 O3,3 L1,0 L0,2 S4,4 e", _CORNICE),
    "cornice_neo": Model(
        "Neoclássica", "cornice",
        "L0,1 L1,0 L0,1 L1,0 C3,3 L1,0 L0,3 L1,0 S3,3 e", _CORNICE),
    "cornice_colonial": Model(
        "Colonial", "cornice",
        "L0,1 L1,0 B1,2 L0,.5 L1.5,0 C4,4 L1,0 L0,1 O2,2 e", _CORNICE),
    "cornice_drip": Model(
        "Com pingadeira", "cornice",
        "L0,4 L6,0 L0,1 L1,0 L0,-1 L1,0 L0,4 L1,0 e", _CORNICE),
    "cornice_steps": Model(
        "Em degraus", "cornice", "L0,3 L2,0 L0,2 L2,0 L0,1.5 L2,0 e", _CORNICE),
    "cornice_modern": Model("Moderna reta", "cornice", "L0,4 L6,0 e", (120, 150, 40)),
    "cornice_bevel": Model("Chanfrada", "cornice", "L0,1 L6,5 e", _CORNICE),
    "cornice_cove": Model(
        "Cavada", "cornice", "L0,1 L1,0 C6,6 L1,0 e", _CORNICE),
    "cornice_round": Model(
        "Com nariz redondo", "cornice", "L0,1 C4,4 L1,0 B2,4", _CORNICE),
    "cornice_slope": Model(
        "Com topo inclinado", "cornice",
        "L0,2 L1,0 C4,4 L1,0 L0,2 L-6,1.5", _CORNICE),
    "bracket": Model(
        "Mão-francesa", "cornice", "O3,2.5 L0,1 C5,5 L1,0 e", (180, 220, 30)),
    # Janelas e portas
    "frame_bevel": Model("Chanfrada", "frame", "L1,1 L0,6 L-1,1", _FRAME),
    "frame_round": Model("Meia-cana", "frame", "B1,1", _FRAME),
    "frame_steps": Model(
        "Com degraus", "frame",
        "L0,1 L1,0 L0,1 L1,0 L0,3 L-1,0 L0,1 L-1,0 L0,1", _FRAME),
    "frame_classic": Model(
        "Clássica", "frame", "L0,1 L1,0 S3,4 L1,0 L0,3", _FRAME),
    "frame_groove": Model("Com canal", "frame", "L2,0 L0,3 B-1.5,3 L0,3", _FRAME),
    "frame_grooves": Model(
        "Três canaletas", "frame",
        "L2,0 L0,1.5 B-1,2 L0,1 B-1,2 L0,1 B-1,2 L0,1.5", _FRAME),
    "frame_double": Model("Meia-cana dupla", "frame", "B2,3 L0,.6 B2,3", _FRAME),
    "frame_rustic": Model(
        "Provençal", "frame", "O2,2 L0,1 L-1,0 L0,2 L1,0 L0,1 C-2,2", _FRAME),
    "frame_cove": Model(
        "Bordas cavadas", "frame", "L0,1 C2,2 L0,3 O-2,2 L0,1", _FRAME),
    "frame_bead": Model("Com friso central", "frame", "L1,0 L0,3 B1,2 L0,3", _FRAME),
    # Peitoris
    "sill_drip": Model(
        "Com pingadeira", "sill",
        "L0,1 L6,0 L0,1 L1,0 L0,-1 L1,0 L0,3 L-8,1", _SILL),
    "sill_nose": Model("Nariz redondo", "sill", "L0,1 L5,0 B1.5,3 L-5,1", _SILL),
    "sill_cove": Model(
        "Cavado embaixo", "sill", "L0,1 L1,0 C4,3 L1,0 L0,2 L-6,1", _SILL),
    "sill_round": Model(
        "Boleado embaixo", "sill", "L0,1 L1,0 O5,4 L0,1 L-6,1", _SILL),
    "sill_classic": Model(
        "Clássico", "sill", "L0,1 L1,0 S4,4 L1,0 L0,2 L-6,1", _SILL),
    "sill_steps": Model(
        "Em degraus", "sill", "L0,2 L2,0 L0,2 L2,0 L0,2 L-4,1", _SILL),
    "coping": Model(
        "Chapim de muro", "sill", _COPING, (250, 70, 30), True, "Largura do topo (mm)"),
    # Frisos e rodapés
    "skirt_bevel": Model("Rodapé chanfrado", "band", "L1,0 L0,8 L-1,1", _BAND),
    "skirt_round": Model("Rodapé boleado", "band", "L1,0 L0,7 C-1,1.5", _BAND),
    "skirt_classic": Model("Rodapé clássico", "band", "L3,0 L0,6 S-3,3", _BAND),
    "skirt_grooves": Model(
        "Rodapé com frisos", "band",
        "L3,0 L0,4 L-1,0 L0,.5 L1,0 L0,1.5 L-1,0 L0,.5 L1,0 L0,1 C-2,2", _BAND),
    "skirt_step": Model("Rodapé com degrau", "band", "L3,0 L0,6 L-1.5,0 L0,3", _BAND),
    "band_triangle": Model("Friso triangular", "band", "L2,1 L-2,1", _BAND),
    "band_cord": Model("Friso cordão", "band", "L0,1 B2,3 L0,1", _BAND),
    "band_double": Model(
        "Friso duplo", "band", "L1,0 L0,1 B1,2 L0,1 B1,2 L0,1", _BAND),
    "band_panel": Model(
        "Moldura de parede", "band",
        "L0,1 L1,0 C1,1 L0,1 B1,2 L0,1 O-1,1 L-1,0 L0,1", (30, 80, 8)),
    "band_rail": Model(
        "Roda-meio", "band",
        "L0,1 L1,0 O2,2 L0,.5 B1,2 L0,.5 C-2,2 L-1,0 L0,1", (35, 100, 10)),
    # Colunas
    "column": Model("Redonda", "column", el.column, _COLUMN, edge=""),
    "column_fluted": Model(
        "Redonda canelada", "column", el.fluted_column, _COLUMN, edge=""),
    "column_square": Model(
        "Quadrada chanfrada", "column", el.square_column, _COLUMN,
        edge="Tamanho do chanfro (mm)"),
    "column_half": Model("Meia coluna", "column", el.half_column, _HALF, edge=""),
    "column_half_fluted": Model(
        "Meia coluna canelada", "column", el.fluted_half, _HALF, edge=""),
    "column_quarter": Model(
        "Quarto de coluna", "column", el.quarter_column, (150, 150, 30), edge=""),
    "column_sleeve": Model("Capa redonda (metade)", "column", el.sleeve, _HALF),
    "column_sleeve_fluted": Model(
        "Capa canelada (metade)", "column", el.fluted_sleeve, _HALF),
    "column_channel": Model(
        "Capa em U para pilar", "column", el.channel, (300, 200, 30)),
    "pilaster": Model(
        "Pilastra canelada", "column", el.pilaster, (250, 50, 20),
        edge="Espessura das costas (mm)"),
    # Fachada
    "arch": Model("Arco redondo", "front", el.sleeve, _ARCH),
    "arch_legs": Model(
        "Arco com laterais", "front", el.arch_with_legs, (600, 600, 80)),
    "arch_gothic": Model("Arco gótico", "front", el.gothic_arch, (500, 450, 70)),
    "gable": Model(
        "Frontão triangular", "front", el.gable, (600, 200, 30),
        edge="Altura nas pontas (mm)"),
    "gable_round": Model(
        "Frontão curvo", "front", el.round_gable, (600, 200, 30),
        edge="Altura nas pontas (mm)"),
    "keystone": Model("Pedra-chave", "front", el.keystone, (150, 200, 30), edge=""),
    "baluster": Model(
        "Balaústre", "front", _BALUSTER, (120, 500, 40), True, _THIN),
    "base": Model("Base de coluna", "front", _BASE, (300, 200, 180), True, _SHAFT),
    "capital": Model("Capitel", "front", _CAPITAL, (300, 200, 180), True, _SHAFT),
    "dentils": Model(
        "Dentículos", "front", el.dentils, (400, 60, 20),
        edge="Altura da faixa (mm)"),
    "waves": Model("Painel ondulado", "front", el.waves, (400, 50, 20), edge=_THIN),
    "slats": Model("Painel ripado", "front", el.slats, (400, 40, 15), edge=_THIN),
}
# fmt: on


def edge_label(key: str) -> str:
    """Nome da terceira medida de um modelo.

    Args:
        key (str): Chave de ``MODELS``.

    Returns:
        str: Nome, ou vazio se o modelo não usar essa medida.
    """
    model = MODELS[key]
    return GROUPS[model.group].labels[2] if model.edge is None else model.edge


def view_of(key: str) -> str:
    """O que desenhar em volta de um modelo.

    Args:
        key (str): Chave de ``MODELS``.

    Returns:
        str: ``cove``, ``wall`` ou ``free``; ver ``Group``.
    """
    model = MODELS[key]
    # Reason: uma peça simétrica, como o chapim, não encosta na parede.
    return "free" if model.mirrored else GROUPS[model.group].view


def group_models(group: str) -> List[str]:
    """Modelos de uma aba, na ordem do catálogo.

    Args:
        group (str): Chave de ``GROUPS``.

    Returns:
        List[str]: Chaves de ``MODELS``.
    """
    return [key for key, model in MODELS.items() if model.group == group]


def edge_limit(key: str, width: float, height: float) -> float:
    """Maior espessura que ainda deixa espaço para o desenho da peça.

    Args:
        key (str): Chave de ``MODELS``.
        width (float): Largura, em mm.
        height (float): Altura, em mm.

    Returns:
        float: Limite em mm.
    """
    model = MODELS[key]
    if not isinstance(model.shape, str):
        return min(width, height) * 0.45
    edges = sum(step[0] == "e" for step in parse(model.shape))
    limit = width * (0.8 if model.mirrored else 0.7)
    return min(limit, height * 0.5 / edges) if edges else limit


def build_model(key: str, width: float, height: float, edge: float) -> Contour:
    """Cria a peça de um modelo, com o canto inferior esquerdo em (0, 0).

    Args:
        key (str): Chave de ``MODELS``.
        width (float): Largura, em mm.
        height (float): Altura, em mm.
        edge (float): Terceira medida, em mm; ignorada se o modelo não usar.

    Returns:
        Contour: Contorno fechado.

    Raises:
        ValueError: Com a mensagem para o usuário.
    """
    if key not in MODELS:
        raise ValueError("Modelo desconhecido.")
    model, label = MODELS[key], edge_label(key)
    if min(width, height) <= 0 or (label and edge <= 0):
        raise ValueError("As medidas devem ser maiores que zero.")
    limit = edge_limit(key, width, height)
    if label and edge > limit:
        name = label.replace(" (mm)", "")
        most = ("%.1f" % (int(limit * 10) / 10)).replace(".", ",")
        raise ValueError("%s: use no máximo %s mm nesse tamanho." % (name, most))
    if isinstance(model.shape, str):
        return profile(model.shape, width, height, edge, model.mirrored)
    return model.shape(width, height, edge)
