"""Janela de perguntas com vários campos."""

import tkinter as tk
from tkinter import ttk
from typing import Dict, List, Optional, Sequence, Tuple

from . import theme


def number(text: str) -> float:
    """Lê um número com vírgula ou ponto.

    Args:
        text (str): Texto digitado.

    Returns:
        float: Valor.

    Raises:
        ValueError: Com mensagem para o usuário.
    """
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError("Número inválido: %s" % (text.strip() or "(vazio)"))
    if value != value or abs(value) > 1e7:
        raise ValueError("Número fora do limite.")
    return value


def ask_form(
    parent: tk.Misc,
    title: str,
    fields: List[Tuple[str, str, str, Optional[Sequence[str]]]],
) -> Optional[Dict[str, str]]:
    """Mostra um formulário e espera a resposta.

    Args:
        parent (tk.Misc): Janela principal.
        title (str): Título.
        fields (list): Nome, rótulo, valor inicial e opções (ou None).

    Returns:
        Optional[dict]: Textos digitados, ou None se cancelado.
    """
    window = tk.Toplevel(parent)
    window.title(title)
    window.configure(bg=theme.BG)
    window.transient(parent)
    window.resizable(False, False)
    body = ttk.Frame(window, padding=16)
    body.pack()
    variables: Dict[str, tk.StringVar] = {}
    first = None
    for row, (name, label, initial, choices) in enumerate(fields):
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=4)
        var = variables[name] = tk.StringVar(window, value=initial)
        if choices:
            widget: ttk.Widget = ttk.Combobox(
                body, textvariable=var, values=list(choices), width=26
            )
        else:
            widget = ttk.Entry(body, textvariable=var, width=28)
        widget.grid(row=row, column=1, padx=(12, 0), pady=4)
        first = first or widget
    answer: Dict[str, str] = {}

    def accept(_event=None) -> None:
        answer.update({k: v.get() for k, v in variables.items()})
        window.destroy()

    buttons = ttk.Frame(body)
    buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(12, 0))
    ttk.Button(buttons, text="Cancelar", command=window.destroy).pack(side=tk.LEFT)
    ttk.Button(buttons, text="Aplicar", command=accept, style="Primary.TButton").pack(
        side=tk.LEFT, padx=(8, 0)
    )
    window.bind("<Return>", accept)
    window.bind("<Escape>", lambda _e: window.destroy())
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_width()) // 2
    y = parent.winfo_rooty() + parent.winfo_height() // 4
    window.geometry("+%d+%d" % (x, y))
    window.grab_set()
    if first is not None:
        first.focus_set()
        first.selection_range(0, tk.END)
    window.wait_window()
    return answer or None
