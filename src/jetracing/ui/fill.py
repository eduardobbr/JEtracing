"""Comando que enche a placa com o que foi desenhado."""

from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from ..core.fill import MOST, Filling, fill_sheet, shape_key
from ..core.geometry import Contour, join_contours
from ..core.nesting import build_tree, walk
from . import dims
from .dialogs import ask_form, number

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

TITLE = "Preencher a placa"
_LAST: Dict[str, str] = {"space": "6", "edge": "6", "count": "", "turn": "Sim"}


def split_drawing(
    contours: List[Contour], chosen: List[int]
) -> Tuple[List[List[Contour]], List[Contour]]:
    """Separa as peças a repetir do que fica parado na placa.

    Peças iguais às escolhidas também são refeitas. Assim dá para preencher de
    novo, com outro espaço, sem apagar as cópias antes.

    Args:
        contours (List[Contour]): Desenho.
        chosen (List[int]): Seleção; vazia vale pelo desenho todo.

    Returns:
        tuple: Peças diferentes, cada uma com os seus furos, e o resto.
    """
    picked = {id(contours[i]) for i in chosen}
    # Reason: uma peça feita de linhas soltas só vira peça depois de unida.
    loose = [c for c in contours if not c.closed and (not picked or id(c) in picked)]
    joined, _ = join_contours(loose)
    picked |= {id(c) for c in joined}
    gone = {id(c) for c in loose}
    ready = [c for c in contours if id(c) not in gone] + joined
    items: Dict[tuple, List[Contour]] = {}
    rest = []
    for root in build_tree(ready):
        piece = [root.contour] + [n.contour for n in walk(root.children)]
        wanted = not chosen or any(id(c) in picked for c in piece)
        if not root.contour.closed:
            rest.append((None, piece))
            continue
        key = shape_key(piece)
        rest.append((key, piece))
        if wanted:
            items.setdefault(key, piece)
    still = [c for key, piece in rest if key not in items for c in piece]
    return list(items.values()), still


def read_form(answer: Dict[str, str], least: float) -> Tuple[float, float, int, bool]:
    """Interpreta o formulário.

    Args:
        answer (dict): Textos digitados.
        least (float): Menor espaço em que o fio passa.

    Returns:
        tuple: Espaço, margem, quantidade e se pode girar.

    Raises:
        ValueError: Com a mensagem para o usuário.
    """
    space, edge = number(answer["space"]), number(answer["edge"])
    if space < least - 1e-9:
        raise ValueError(
            "O espaço entre as peças deve ser de pelo menos %s mm, para o fio passar "
            "na ida e na volta." % dims.fmt(least)
        )
    if edge < 0:
        raise ValueError("A margem não pode ser negativa.")
    count = number(answer["count"]) if answer["count"].strip() else MOST
    if count != int(count) or count < 1:
        raise ValueError("A quantidade deve ser um número inteiro, ou ficar vazia.")
    turn = answer["turn"].strip().lower().startswith("s")
    return space, edge, min(int(count), MOST), turn


def ask_and_fill(app: "App") -> Optional[Filling]:
    """Pergunta as opções e enche a placa.

    Args:
        app (App): Janela principal.

    Returns:
        Optional[Filling]: Arrumação aplicada, ou None se nada mudou.
    """
    from . import app as window

    def refuse(text: str) -> None:
        window.messagebox.showerror(TITLE, text, parent=app.root)

    app.offer_block()
    items, still = split_drawing(app.contours, app.editor.selected())
    if not items:
        refuse(
            "Desenhe primeiro a peça que vai ser repetida. Ela precisa ser fechada: "
            "o fim da linha tem de encontrar o começo."
        )
        return None
    if not app.viewer.block:
        app.block_dialog()
    block = app.viewer.block
    if not block:
        return None
    answer = ask_form(
        app.root,
        TITLE,
        [
            ("space", "Espaço entre as peças (mm)", _LAST["space"], None),
            ("edge", "Distância até a borda da placa (mm)", _LAST["edge"], None),
            ("count", "Máximo de peças (vazio = o que couber)", _LAST["count"], None),
            ("turn", "Pode girar as peças?", _LAST["turn"], ("Sim", "Não")),
        ],
    )
    if not answer:
        return None
    try:
        settings = app.settings.read()
        least = max(1.5, 4 * settings.min_gap) + settings.kerf
        space, edge, limit, turn = read_form(answer, least)
    except ValueError as exc:
        refuse(str(exc))
        return None
    _LAST.update(answer)
    area = (block[0] + edge, block[1] + edge, block[2] - edge, block[3] - edge)
    app.editor.say("Procurando o melhor encaixe...")
    app.root.config(cursor="watch")
    app.root.update_idletasks()
    try:
        result = fill_sheet(items, area, space, still, turn, limit)
    finally:
        app.root.config(cursor="")
    if not result.pieces:
        refuse(
            "Nenhuma peça cabe no espaço livre da placa com essa margem.\n\n"
            "Diminua a margem, aumente a placa ou apague o que já está nela."
        )
        app.editor.say("Nada foi mudado.")
        return None
    apply_filling(app, result, still)
    count = len(result.pieces)
    text = "%d peça(s) na placa, %d%% do isopor aproveitado. Clique em Cortar."
    app.editor.say(text % (count, round(100 * result.used)))
    if count == MOST:
        app.notify(["O limite é de %d peças por placa." % MOST])
    return result


def apply_filling(app: "App", result: Filling, still: List[Contour]) -> None:
    """Troca o desenho pela arrumação; desfazer traz o anterior.

    Args:
        app (App): Janela principal.
        result (Filling): Arrumação.
        still (List[Contour]): O que não muda.
    """
    app.editor.remember()
    made = [c for piece in result.pieces for c in piece]
    for contour in made:
        # Reason: a entrada escolhida na peça original não serve para todas; o
        # programa escolhe a que deixa o caminho mais curto.
        contour.start_index = contour.exit_index = None
    app.contours = list(still) + made
    app.editor.choose_tool("select")
    app.editor.refresh()
    app.notify([])
    app.viewer.fit()
