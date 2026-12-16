"""Comandos da placa de isopor."""

import tkinter as tk
from tkinter import messagebox
from typing import TYPE_CHECKING, List, Optional, Set

from ..core.block import Box, find_block, rectangle_box
from ..core.geometry import Contour
from . import dims
from .dialogs import ask_form, number

if TYPE_CHECKING:  # pragma: no cover
    from .editor import Editor
    from .settings_panel import SettingsPanel
    from .viewer import Viewer


class BlockCommands:
    """Parte da janela principal que cuida da placa."""

    root: tk.Tk
    contours: List[Contour]
    editor: "Editor"
    settings: "SettingsPanel"
    viewer: "Viewer"
    _not_block: Set[Box]

    def block_dialog(self) -> None:
        """Pergunta o tamanho e a posição da placa."""
        box, table = self.viewer.block, self.viewer.table
        if not box:
            box = (10.0, 10.0, min(510.0, table[2]), min(310.0, table[3]))
        answer = ask_form(
            self.root,
            "Placa de isopor",
            [
                ("w", "Largura da placa (mm)", dims.fmt(box[2] - box[0]), None),
                ("h", "Altura da placa (mm)", dims.fmt(box[3] - box[1]), None),
                ("x", "Distância do X0 até a placa (mm)", dims.fmt(box[0]), None),
                ("y", "Distância do Y0 até a placa (mm)", dims.fmt(box[1]), None),
            ],
        )
        if not answer:
            return
        try:
            x, y, w, h = (number(answer[k]) for k in "xywh")
            if min(w, h) <= 0 or min(x, y) < 0:
                raise ValueError(
                    "A largura e a altura devem ser maiores que zero, e as distâncias "
                    "não podem ser negativas."
                )
            if all(self.settings.table_size()) and (
                x + w > table[2] + 0.01 or y + h > table[3] + 0.01
            ):
                raise ValueError(
                    "A placa não cabe na mesa de %s x %s mm nessa posição."
                    % (dims.fmt(table[2]), dims.fmt(table[3]))
                )
        except ValueError as exc:
            messagebox.showerror("Placa de isopor", str(exc), parent=self.root)
            return
        self.set_block((x, y, x + w, y + h))
        self.viewer.fit()
        self.editor.say("Placa colocada. Desenhe as peças dentro dela.")

    def set_block(self, box: Optional[Box]) -> None:
        """Coloca ou tira a placa e guarda para a próxima vez.

        Args:
            box (Optional[Box]): Placa em mm, ou None para tirar.
        """
        self.settings.set_block(box)
        self._save_settings()

    def use_as_block(self, index: int) -> None:
        """Transforma um retângulo desenhado em placa.

        Args:
            index (int): Contorno.
        """
        box = rectangle_box(self.contours[index])
        if not box:
            self.editor.say("A placa precisa ser um retângulo sem giro.")
            return
        self.editor.remember()
        del self.contours[index]
        self.editor.refresh()
        self.set_block(box)
        self.editor.say("O retângulo virou a placa e não será cortado.")

    def offer_block(self) -> None:
        """Pergunta se o retângulo em volta de tudo é a placa."""
        index = find_block(self.contours)
        box = rectangle_box(self.contours[index]) if index is not None else None
        if index is None or not box or box in self._not_block:
            return
        lines = any(not c.closed for c in self.contours)
        if messagebox.askyesno(
            "Isto é a placa de isopor?",
            "O desenho está dentro de um retângulo de %s x %s mm.\n\n"
            "Ele é a placa de isopor?\n\n"
            "Sim: o contorno da placa não é cortado, só %s.\n"
            "Não: o retângulo é uma peça e os desenhos de dentro são furos dela."
            % (
                dims.fmt(box[2] - box[0]),
                dims.fmt(box[3] - box[1]),
                "as linhas" if lines else "as peças de dentro",
            ),
            parent=self.root,
        ):
            self.use_as_block(index)
        else:
            self._not_block.add(box)
