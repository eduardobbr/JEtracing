"""Janela que cria sancas a partir de modelos prontos."""

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from ..core.cove import MODELS, cove_profile, place_copies
from ..core.geometry import Contour
from . import dims, theme
from .dialogs import number

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

_FIELDS = (
    ("width", "Quanto avança no teto (mm)"),
    ("height", "Quanto desce na parede (mm)"),
    ("edge", "Espessura da borda (mm)"),
    ("count", "Quantas peças"),
)
_LAST: Dict[str, str] = {
    "model": "classic", "width": "100", "height": "100", "edge": "15", "count": "1",
}  # fmt: skip


def read_form(values: Dict[str, str]) -> Tuple[Contour, int]:
    """Interpreta o que foi digitado.

    Args:
        values (dict): Modelo e textos dos campos.

    Returns:
        tuple: Perfil e quantidade.

    Raises:
        ValueError: Com a mensagem para o usuário.
    """
    width, height, edge, count = (number(values[name]) for name, _ in _FIELDS)
    if count != int(count) or not 1 <= count <= 200:
        raise ValueError("A quantidade deve ser um número inteiro de 1 a 200.")
    return cove_profile(values["model"], width, height, edge), int(count)


def draw_profile(canvas: tk.Canvas, shape: Contour, size: int, margin: int) -> None:
    """Desenha um perfil com a parede e o teto.

    Args:
        canvas (tk.Canvas): Onde desenhar.
        shape (Contour): Perfil com origem em (0, 0).
        size (int): Lado do canvas em pixels.
        margin (int): Espaço em volta.
    """
    canvas.delete("all")
    w = max(p[0] for p in shape.points)
    h = max(p[1] for p in shape.points)
    k = (size - 2 * margin) / max(w, h)
    top = margin
    canvas.create_line(margin, top, size - 4, top, fill=theme.TAN, width=3)
    canvas.create_line(margin, top, margin, size - 4, fill=theme.TAN, width=3)
    flat = [v for x, y in shape.points for v in (margin + x * k, top + (h - y) * k)]
    canvas.create_polygon(*flat, fill=theme.PART, outline=theme.PART_LINE, width=2)


class CoveDialog:
    """Escolha do modelo e das medidas."""

    def __init__(self, app: "App") -> None:
        """Monta a janela.

        Args:
            app (App): Janela principal.
        """
        self.app = app
        window = self.window = tk.Toplevel(app.root)
        window.title("Sanca")
        window.configure(bg=theme.BG)
        window.transient(app.root)
        window.resizable(False, False)
        body = ttk.Frame(window, padding=16)
        body.pack()
        ttk.Label(body, text="1. Escolha o modelo", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        grid = ttk.Frame(body)
        grid.grid(row=1, column=0, columnspan=2, pady=(6, 14))
        self.model = tk.StringVar(window, value=_LAST["model"])
        self.cards: Dict[str, tk.Canvas] = {}
        for i, (key, label) in enumerate(MODELS.items()):
            card = tk.Canvas(grid, width=92, height=92, bg="white", cursor="hand2")
            card.grid(row=0, column=i, padx=4)
            draw_profile(card, cove_profile(key, 100, 100, 16), 92, 12)
            card.bind("<Button-1>", lambda _e, k=key: self.model.set(k))
            ttk.Label(grid, text=label).grid(row=1, column=i, pady=(4, 0))
            self.cards[key] = card
        ttk.Label(body, text="2. Digite as medidas", style="Section.TLabel").grid(
            row=2, column=0, sticky="w"
        )
        form = ttk.Frame(body)
        form.grid(row=3, column=0, sticky="nw", pady=6)
        self.fields: Dict[str, tk.StringVar] = {}
        for row, (name, label) in enumerate(_FIELDS):
            var = self.fields[name] = tk.StringVar(window, value=_LAST[name])
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(form, textvariable=var, width=9, justify="right").grid(
                row=row, column=1, padx=(12, 0)
            )
            var.trace_add("write", lambda *_: self.refresh())
        self.model.trace_add("write", lambda *_: self.refresh())
        self.preview = tk.Canvas(body, width=230, height=230, bg="white")
        self.preview.grid(row=2, column=1, rowspan=3, padx=(20, 0))
        self.message = ttk.Label(
            body, foreground=theme.DANGER, wraplength=300, justify=tk.LEFT
        )
        self.message.grid(row=4, column=0, sticky="nw")
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text="Cancelar", command=window.destroy).pack(side=tk.LEFT)
        ttk.Button(
            buttons, text="Colocar na placa", command=self.accept,
            style="Primary.TButton",
        ).pack(side=tk.LEFT, padx=(8, 0))  # fmt: skip
        window.bind("<Return>", lambda _e: self.accept())
        window.bind("<Escape>", lambda _e: window.destroy())
        self.refresh()
        window.update_idletasks()
        x = (
            app.root.winfo_rootx()
            + (app.root.winfo_width() - window.winfo_reqwidth()) // 2
        )
        window.geometry("+%d+%d" % (max(x, 0), app.root.winfo_rooty() + 80))

    def values(self) -> Dict[str, str]:
        """Textos atuais.

        Returns:
            dict: Modelo e campos.
        """
        result = {name: var.get() for name, var in self.fields.items()}
        result["model"] = self.model.get()
        return result

    def refresh(self) -> Optional[Tuple[Contour, int]]:
        """Atualiza o desenho e a mensagem de erro.

        Returns:
            Optional[tuple]: Perfil e quantidade, ou None se houver erro.
        """
        for key, card in self.cards.items():
            chosen = key == self.model.get()
            card.config(
                highlightthickness=3,
                highlightbackground=theme.ACCENT if chosen else theme.BORDER,
            )
        try:
            shape, count = read_form(self.values())
        except ValueError as exc:
            self.message.config(text=str(exc))
            self.preview.delete("all")
            return None
        self.message.config(text="")
        draw_profile(self.preview, shape, 230, 28)
        self.preview.create_text(130, 14, text="teto", fill=theme.MUTED)
        self.preview.create_text(14, 130, text="parede", fill=theme.MUTED, angle=90)
        return shape, count

    def accept(self) -> None:
        """Coloca as sancas no desenho."""
        if self.refresh():
            values = self.values()
            _LAST.update(values)
            self.window.destroy()
            insert_coves(self.app, values)


def insert_coves(app: "App", values: Dict[str, str]) -> List[Contour]:
    """Insere as sancas na placa e informa quantas couberam.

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
        app.notify(["A sanca não cabe no espaço livre da %s." % place])
        return []
    app.editor.add(made)
    app.editor.choose_tool("select")
    app.tool_var.set("select")
    view.fit()
    if len(made) < count:
        app.notify(["Só couberam %d de %d sancas na %s." % (len(made), count, place)])
    app.editor.say(
        "%d sanca(s) de %s x %s mm. Agora clique em Cortar."
        % (
            len(made),
            dims.fmt(number(values["width"])),
            dims.fmt(number(values["height"])),
        )
    )
    return made
