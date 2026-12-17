"""Janela com o catálogo de modelos prontos."""

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import numpy as np

from ..core.cove import place_copies
from ..core.geometry import Contour, bounds
from ..core.models import GROUPS, MODELS, build_model, edge_label, group_models, view_of
from . import dims, theme
from .dialogs import number
from .pixels import to_pixels

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

_SIZES = ("width", "height", "edge")
_COLUMNS = 6
_CARD = 78
_PREVIEW = 230
_LAST: Dict[str, str] = {
    "model": "classic", "width": "100", "height": "100", "edge": "15", "count": "1",
}  # fmt: skip


def read_form(values: Dict[str, str]) -> Tuple[Contour, int]:
    """Interpreta o que foi digitado.

    Args:
        values (dict): Modelo e textos dos campos.

    Returns:
        tuple: Peça e quantidade.

    Raises:
        ValueError: Com a mensagem para o usuário.
    """
    model = values["model"]
    width, height, count = (number(values[k]) for k in ("width", "height", "count"))
    # Reason: o campo fica apagado quando o modelo não usa a terceira medida;
    # um texto esquecido ali não pode impedir a peça.
    edge = number(values["edge"]) if edge_label(model) else 0.0
    if count != int(count) or not 1 <= count <= 200:
        raise ValueError("A quantidade deve ser um número inteiro de 1 a 200.")
    return build_model(model, width, height, edge), int(count)


def draw_model(
    canvas: tk.Canvas, shape: Contour, view: str, size: int, margin: int
) -> None:
    """Desenha uma peça com a parede e o teto, quando houver.

    Args:
        canvas (tk.Canvas): Onde desenhar.
        shape (Contour): Peça com origem em (0, 0).
        view (str): ``cove``, ``wall`` ou ``free``; ver ``Group``.
        size (int): Lado do canvas em pixels.
        margin (int): Espaço em volta.
    """
    canvas.delete("all")
    _, _, w, h = bounds([shape]) or (0.0, 0.0, 1.0, 1.0)
    k = (size - 2 * margin) / max(w, h)
    left, bottom = (size - w * k) / 2, (size + h * k) / 2
    if view == "cove":
        left, bottom = margin, margin + h * k
        canvas.create_line(
            margin, margin, size - 4, margin, fill=theme.TAN, width=3
        )  # fmt: skip
    if view != "free":
        top = margin if view == "cove" else 4
        canvas.create_line(
            left, top, left, size - margin // 2 - 4, fill=theme.TAN, width=3
        )
    outline = np.array(shape.points + shape.points[:1], dtype=float)
    flat = to_pixels(outline, k, left, bottom)
    canvas.create_polygon(*flat, fill=theme.PART, outline="")
    canvas.create_line(*flat, fill=theme.PART_LINE, width=2)


class ModelsDialog:
    """Escolha do modelo e das medidas."""

    def __init__(self, app: "App") -> None:
        """Monta a janela.

        Args:
            app (App): Janela principal.
        """
        self.app = app
        window = self.window = tk.Toplevel(app.root)
        window.title("Modelos")
        window.configure(bg=theme.BG)
        window.transient(app.root)
        window.resizable(False, False)
        self.model = tk.StringVar(window, value=_LAST["model"])
        self.cards: Dict[str, tk.Canvas] = {}
        body = ttk.Frame(window, padding=12)
        body.pack()
        ttk.Label(body, text="1. Escolha o modelo", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        self.tabs = ttk.Notebook(body)
        self.tabs.grid(row=1, column=0, columnspan=2, pady=(6, 10), sticky="ew")
        for group in GROUPS:
            self._build_group(group)
        self.tabs.select(list(GROUPS).index(MODELS[_LAST["model"]].group))
        self.tabs.enable_traversal()
        ttk.Label(body, text="2. Digite as medidas", style="Section.TLabel").grid(
            row=2, column=0, sticky="w"
        )
        self._build_form(body)
        self.preview = tk.Canvas(body, width=_PREVIEW, height=_PREVIEW, bg="white")
        self.preview.grid(row=2, column=1, rowspan=3, padx=(20, 0), sticky="e")
        self.message = ttk.Label(
            body, foreground=theme.DANGER, wraplength=360, justify=tk.LEFT
        )
        self.message.grid(row=4, column=0, sticky="nw")
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancelar", command=window.destroy).pack(side=tk.LEFT)
        ttk.Button(
            buttons, text="Colocar na placa", command=self.accept,
            style="Primary.TButton",
        ).pack(side=tk.LEFT, padx=(8, 0))  # fmt: skip
        window.bind("<Return>", lambda _e: self.accept())
        window.bind("<Escape>", lambda _e: window.destroy())
        self.refresh()
        self._place()

    def _build_group(self, group: str) -> None:
        """Monta uma aba com os desenhos dos modelos."""
        page = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(page, text=GROUPS[group].title)
        for i, key in enumerate(group_models(group)):
            cell = ttk.Frame(page)
            cell.grid(row=i // _COLUMNS, column=i % _COLUMNS, padx=3, sticky="n")
            card = tk.Canvas(cell, width=_CARD, height=_CARD, bg="white")
            card.config(cursor="hand2")
            card.pack()
            shape = build_model(key, *MODELS[key].size)
            draw_model(card, shape, view_of(key), _CARD + 6, 14)
            # Reason: no Mac, os textos de ttk.Label em abas abertas depois às
            # vezes não são pintados; o texto num Canvas sempre aparece.
            label = tk.Canvas(cell, width=114, height=28, bg=theme.BG)
            label.config(highlightthickness=0)
            label.create_text(
                57, 0, anchor=tk.N, width=112, justify=tk.CENTER,
                text=MODELS[key].label, font=dims.FONT, fill=theme.INK,
            )  # fmt: skip
            label.pack(pady=(3, 2))
            for widget in (card, label):
                widget.bind("<Button-1>", lambda _e, k=key: self.choose(k))
                widget.bind("<Double-Button-1>", lambda _e: self.accept())
            self.cards[key] = card
        for column in range(_COLUMNS):
            page.columnconfigure(column, weight=1, minsize=118)

    def _build_form(self, body: ttk.Frame) -> None:
        """Monta os campos de medida."""
        form = ttk.Frame(body)
        form.grid(row=3, column=0, sticky="nw", pady=6)
        form.columnconfigure(0, minsize=260)
        self.fields: Dict[str, tk.StringVar] = {}
        self.labels: Dict[str, ttk.Label] = {}
        self.entries: Dict[str, ttk.Entry] = {}
        for row, name in enumerate(_SIZES + ("count",)):
            var = self.fields[name] = tk.StringVar(self.window, value=_LAST[name])
            label = self.labels[name] = ttk.Label(form, text="Quantas peças")
            label.grid(row=row, column=0, sticky="w", pady=3)
            entry = ttk.Entry(form, textvariable=var, width=9, justify="right")
            entry.grid(row=row, column=1, padx=(12, 0))
            self.entries[name] = entry
            var.trace_add("write", lambda *_: self.refresh())

    def _place(self) -> None:
        """Centraliza a janela sem deixar os botões fora da tela."""
        window, root = self.window, self.app.root
        window.update_idletasks()
        wide, tall = window.winfo_reqwidth(), window.winfo_reqheight()
        x = root.winfo_rootx() + (root.winfo_width() - wide) // 2
        lowest = window.winfo_screenheight() - tall - 80
        y = min(root.winfo_rooty() + 40, lowest)
        window.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def choose(self, key: str) -> None:
        """Troca o modelo e sugere medidas para ele.

        Args:
            key (str): Chave de ``MODELS``.
        """
        before, after = MODELS[self.model.get()], MODELS[key]
        typed = [self.fields[name].get() for name in _SIZES]
        # Reason: na mesma aba, as medidas que a pessoa digitou continuam
        # valendo; em outra aba elas não fariam sentido (sanca e arco).
        kept = typed != [dims.fmt(v) for v in before.size]
        self.model.set(key)
        if before.group != after.group or not kept:
            for name, value in zip(_SIZES, after.size):
                self.fields[name].set(dims.fmt(value))
        self.refresh()

    def values(self) -> Dict[str, str]:
        """Textos atuais.

        Returns:
            dict: Modelo e campos.
        """
        result = {name: var.get() for name, var in self.fields.items()}
        result["model"] = self.model.get()
        return result

    def refresh(self) -> Optional[Tuple[Contour, int]]:
        """Atualiza o desenho, os nomes das medidas e a mensagem de erro.

        Returns:
            Optional[tuple]: Peça e quantidade, ou None se houver erro.
        """
        chosen = self.model.get()
        group, third = GROUPS[MODELS[chosen].group], edge_label(chosen)
        for key, card in self.cards.items():
            card.config(
                highlightthickness=3,
                highlightbackground=theme.ACCENT if key == chosen else theme.BORDER,
            )
        for name, text in zip(_SIZES, group.labels[:2] + (third or group.labels[2],)):
            self.labels[name].config(text=text)
        state = "normal" if third else "disabled"
        self.labels["edge"].config(state=state)
        self.entries["edge"].config(state=state)
        try:
            shape, count = read_form(self.values())
        except ValueError as exc:
            self.message.config(text=str(exc))
            self.preview.delete("all")
            return None
        self.message.config(text="")
        draw_model(self.preview, shape, view_of(chosen), _PREVIEW, 30)
        middle = _PREVIEW // 2
        if group.view == "cove":
            self.preview.create_text(middle, 15, text="teto", fill=theme.MUTED)
            self.preview.create_text(
                15, middle, text="parede", fill=theme.MUTED, angle=90
            )
        self.preview.create_text(
            middle, _PREVIEW - 10, text=group.hint, fill=theme.MUTED, font=dims.FONT
        )
        return shape, count

    def accept(self) -> None:
        """Coloca as peças no desenho."""
        if self.refresh():
            values = self.values()
            _LAST.update(values)
            self.window.destroy()
            insert_models(self.app, values)


def insert_models(app: "App", values: Dict[str, str]) -> List[Contour]:
    """Insere as peças na placa e informa quantas couberam.

    Args:
        app (App): Janela principal.
        values (dict): Modelo e textos dos campos.

    Returns:
        List[Contour]: Peças inseridas.
    """
    shape, count = read_form(values)
    view = app.viewer
    place = "placa" if view.block else "mesa"
    made = place_copies(shape, count, view.area, app.contours)
    if not made:
        app.notify(["A peça não cabe no espaço livre da %s." % place])
        return []
    app.editor.add(made)
    app.editor.choose_tool("select")
    app.tool_var.set("select")
    view.fit()
    if len(made) < count:
        app.notify(["Só couberam %d de %d peças na %s." % (len(made), count, place)])
    app.editor.say(
        "%s: %d peça(s) de %s x %s mm. Agora clique em Cortar."
        % (
            MODELS[values["model"]].label,
            len(made),
            dims.fmt(number(values["width"])),
            dims.fmt(number(values["height"])),
        )
    )
    return made
