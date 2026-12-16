"""Logo e ícone da JEtracing na janela desktop."""

import logging
import os
import sys
import tkinter as tk
from tkinter import ttk

ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
log = logging.getLogger("jetracing")


def apply_branding(root: tk.Tk, toolbar: ttk.Frame) -> None:
    """Define o ícone da janela e coloca a logo na barra de botões.

    Falhas são apenas registradas: a falta da imagem não impede o uso.

    Args:
        root (tk.Tk): Janela principal.
        toolbar (ttk.Frame): Barra onde a logo aparece, à esquerda.
    """
    try:
        icons = [
            tk.PhotoImage(master=root, file=os.path.join(ASSETS, name))
            for name in ("icon-256.png", "icon-32.png")
        ]
        logo = tk.PhotoImage(master=root, file=os.path.join(ASSETS, "logo-48.png"))
        root.iconphoto(True, *icons)
        if sys.platform == "win32":
            root.iconbitmap(default=os.path.join(ASSETS, "icon.ico"))
    except tk.TclError:
        log.exception("Logo não carregada")
        return
    label = ttk.Label(toolbar, image=logo)
    label.image = logo  # Reason: sem referência o Tk descarta a imagem.
    label.pack(side=tk.LEFT, padx=(0, 10))
