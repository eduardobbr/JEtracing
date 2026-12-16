"""Aparência: cores, estilos e ícones."""

import os
import tkinter as tk
from tkinter import ttk

BG = "#f3efea"
PANEL = "#fbf9f6"
BORDER = "#d8cfc4"
INK = "#2f2318"
MUTED = "#7d6f61"
BRAND = "#47301c"
TAN = "#9e7c5f"
ACCENT = "#1f6fd1"
NOTICE = "#fdf0cf"

DESK = "#ddd6cd"
TABLE = "#ffffff"
FOAM = "#eaf3fa"
FOAM_LINE = "#3f7ea6"
GRID_MINOR = "#f0ece6"
GRID_MAJOR = "#dcd4ca"
PART = "#f6ead7"
PART_LINE = "#47301c"
DIMENSION = "#b4481e"
GAP = "#1d8a5a"
GUIDE = "#d63fae"
DANGER = "#d0342c"

ICONS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "icons")


def icon(root: tk.Misc, name: str) -> tk.PhotoImage:
    """Carrega um ícone, guardando-o para a janela atual.

    Args:
        root (tk.Misc): Qualquer widget da janela.
        name (str): Nome do arquivo sem extensão.

    Returns:
        tk.PhotoImage: Imagem.
    """
    top = root.winfo_toplevel()
    # Reason: a imagem pertence à janela; ficar nela evita coleta e mistura.
    store = top.__dict__.setdefault("_jetracing_icons", {})
    if name not in store:
        store[name] = tk.PhotoImage(master=top, file=os.path.join(ICONS, name + ".png"))
    return store[name]


def apply_theme(root: tk.Tk) -> None:
    """Define cores e fontes iguais em todos os sistemas.

    Args:
        root (tk.Tk): Janela principal.
    """
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=BG)
    style.configure(
        ".", background=BG, foreground=INK, bordercolor=BORDER, lightcolor=BG,
        darkcolor=BG, troughcolor="#e6dfd6", focuscolor=TAN, fieldbackground="#ffffff",
        selectbackground=ACCENT, selectforeground="#ffffff", insertcolor=INK,
    )  # fmt: skip
    style.configure("TButton", padding=(8, 4), background="#fffdfa", relief="flat")
    style.map(
        "TButton",
        background=[("disabled", BG), ("pressed", "#e3d8ca"), ("active", "#f1e8dc")],
        foreground=[("disabled", "#b3a89c")],
    )
    style.configure("Icon.TButton", padding=4, background=BG, borderwidth=0)
    style.map(
        "Icon.TButton",
        background=[("pressed", "#ddd0bf"), ("active", "#eadfd1"), ("disabled", BG)],
    )
    style.configure("Primary.TButton", background=BRAND, foreground="#ffffff")
    style.configure("Primary.TButton", padding=(14, 6), bordercolor=BRAND)
    style.map(
        "Primary.TButton",
        background=[("pressed", "#2f1f11"), ("active", "#5d4128")],
        foreground=[("disabled", "#cccccc")],
    )
    style.configure("Tool.Toolbutton", padding=(8, 5), background=BG, anchor="w")
    # Reason: em telas de 768 pontos a coluna inteira não caberia.
    style.configure("Small.Tool.Toolbutton", padding=(8, 1))
    style.map(
        "Tool.Toolbutton",
        background=[("selected", "#dcc6ac"), ("active", "#eadfd1")],
        foreground=[("selected", BRAND)],
    )
    style.configure("Bar.TFrame", background=PANEL)
    style.configure("Bar.TLabel", background=PANEL)
    style.configure("Bar.TCheckbutton", background=PANEL)
    style.map("Bar.TCheckbutton", background=[("active", PANEL)])
    style.configure("Title.TLabel", background=PANEL, foreground=BRAND)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("BarMuted.TLabel", background=PANEL, foreground=MUTED)
    style.configure("Section.TLabel", foreground=TAN)
    style.configure("Notice.TFrame", background=NOTICE)
    style.configure("Notice.TLabel", background=NOTICE, foreground="#6b4a00")
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", padding=(11, 6), background="#e6ddd2")
    style.map(
        "TNotebook.Tab",
        background=[("selected", BG)],
        foreground=[("selected", BRAND), ("!selected", MUTED)],
    )
    for field in ("TEntry", "TCombobox"):
        style.configure(field, padding=4)
        style.map(field, fieldbackground=[("disabled", BG), ("readonly", "#ffffff")])
    style.map("TCheckbutton", background=[("active", BG)])
    root.option_add("*TCombobox*Listbox.background", "#ffffff")
    root.option_add("*TCombobox*Listbox.foreground", INK)


class Tooltip:
    """Dica que aparece ao parar o mouse sobre um botão."""

    def __init__(self, widget: tk.Widget, text: str) -> None:
        """Liga a dica ao widget.

        Args:
            widget (tk.Widget): Alvo.
            text (str): Texto.
        """
        self.widget, self.text = widget, text
        self._job = None
        self._window = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event) -> None:
        """Espera um instante antes de mostrar."""
        self._hide(None)
        self._job = self.widget.after(500, self._show)

    def _show(self) -> None:
        """Mostra a dica."""
        self._job = None
        self._window = tk.Toplevel(self.widget)
        self._window.wm_overrideredirect(True)
        x = self.widget.winfo_rootx() + 8
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self._window.wm_geometry("+%d+%d" % (x, y))
        tk.Label(
            self._window, text=self.text, bg=INK, fg="#ffffff", padx=7, pady=3
        ).pack()

    def _hide(self, _event) -> None:
        """Cancela ou esconde a dica."""
        if self._job:
            self.widget.after_cancel(self._job)
            self._job = None
        if self._window:
            self._window.destroy()
            self._window = None


def icon_button(parent: tk.Misc, name: str, tip: str, command) -> ttk.Button:
    """Cria um botão só com ícone e dica.

    Args:
        parent (tk.Misc): Widget pai.
        name (str): Ícone.
        tip (str): Dica.
        command (Callable): Ação.

    Returns:
        ttk.Button: Botão ainda não posicionado.
    """
    button = ttk.Button(
        parent, image=icon(parent, name), command=command, style="Icon.TButton"
    )
    Tooltip(button, tip)
    return button
