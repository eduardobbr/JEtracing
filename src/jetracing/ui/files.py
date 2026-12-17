"""Abrir, salvar e exportar."""

import json
import logging
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, List

from ..core.edit import translated
from ..core.geometry import Contour, bounds
from ..core.postprocessor import save_gcode
from ..core.settings import data_dir
from ..core.text_export import export_dxf
from ..importers import load_drawing
from ..importers.base import DrawingError

if TYPE_CHECKING:  # pragma: no cover
    from .editor import Editor
    from .viewer import Viewer

log = logging.getLogger("jetracing")
_OPEN_TYPES = [
    (
        "Desenhos e G-code",
        "*.dxf *.svg *.dc1 *.json *.nc *.tap *.gcode *.ngc *.cnc *.txt",
    ),
    ("DXF", "*.dxf"),
    ("DC1", "*.dc1"),
    ("SVG", "*.svg"),
    ("JSON JEtracing", "*.json"),
    ("G-code", "*.nc *.tap *.gcode *.ngc *.cnc *.txt"),
    ("Todos os arquivos", "*.*"),
]
_SAVE_TYPES = [("Mach3", "*.tap"), ("G-code", "*.nc"), ("Texto", "*.txt")]


class FileCommands:
    """Parte da janela principal que lida com arquivos."""

    root: tk.Tk
    status: tk.StringVar
    file_label: ttk.Label
    contours: List[Contour]
    filename: str
    gcode: str
    editor: "Editor"
    viewer: "Viewer"

    def open_dialog(self) -> None:
        """Pergunta qual desenho abrir."""
        path = filedialog.askopenfilename(
            parent=self.root, title="Abrir desenho", filetypes=_OPEN_TYPES
        )
        if path:
            self.open_file(path)

    def open_file(self, path: str) -> bool:
        """Abre um desenho e informa avisos ou erros.

        Args:
            path (str): Caminho.

        Returns:
            bool: True se o desenho foi aberto.
        """
        self.status.set("Abrindo %s..." % os.path.basename(path))
        self.root.update_idletasks()
        try:
            result = load_drawing(path)
        except Exception as exc:  # noqa: BLE001 - o usuário precisa da causa.
            log.exception("Falha ao abrir %s", path)
            known = isinstance(exc, (DrawingError, OSError))
            self.status.set("Não foi possível abrir o arquivo")
            messagebox.showerror(
                "Não foi possível abrir",
                "%s\n\n%s%s"
                % (path, exc, "" if known else "\n\nDetalhes em %s" % data_dir()),
                parent=self.root,
            )
            return False
        if not self._confirm_discard():
            return False
        notes = list(result.warnings)
        self.contours = self._place(result.contours, notes)
        self.editor.history.clear()
        self.editor.dirty = False
        self.editor.choose_tool("select")
        self.filename = path
        self.file_label.config(text=os.path.basename(path))
        self.editor.select(())
        self._invalidate(fit=True)
        for warning in notes:
            log.warning("%s: %s", path, warning)
        self.notify(notes)
        return True

    def _place(self, contours: List[Contour], notes: List[str]) -> List[Contour]:
        """Traz para a placa ou a mesa um desenho que veio fora dela.

        Args:
            contours (List[Contour]): Desenho importado.
            notes (List[str]): Recebe o aviso do que foi feito.

        Returns:
            List[Contour]: Desenho posicionado.
        """
        box, area = bounds(contours), self.viewer.area
        place = "placa" if self.viewer.block else "mesa"
        if not box:
            return contours
        low = min(box[0] - area[0], box[1] - area[1])
        if low < 0 or box[2] > area[2] or box[3] > area[3]:
            x, y = area[0] + 10, area[1] + 10
            notes.append(
                "O desenho estava fora da %s e foi levado para X%g Y%g." % (place, x, y)
            )
            dx, dy = x - box[0], y - box[1]
            contours = [translated(c, dx, dy) for c in contours]
            if box[2] + dx > area[2] or box[3] + dy > area[3]:
                notes.append(
                    "O desenho tem %.0f x %.0f mm e é maior que a %s. Selecione "
                    "as peças e use o botão direito > Cortar só a seleção."
                    % (box[2] - box[0], box[3] - box[1], place)
                )
        return contours

    def _confirm_discard(self) -> bool:
        """Pergunta antes de perder um desenho não salvo.

        Returns:
            bool: True se pode continuar.
        """
        if not self.editor.dirty or not self.contours:
            return True
        return messagebox.askyesno(
            "Desenho não salvo",
            "As alterações no desenho serão perdidas. Continuar?",
            parent=self.root,
        )

    def new_drawing(self) -> None:
        """Começa um desenho vazio."""
        if not self._confirm_discard():
            return
        self.contours, self.filename = [], ""
        self.set_block(None)
        self.editor.history.clear()
        self.editor.dirty = False
        self.file_label.config(text="Desenho novo")
        self.editor.select(())
        self._invalidate()
        self.notify([])
        self.viewer.fit_table()

    def quit(self) -> None:
        """Fecha a janela, confirmando se houver trabalho não salvo."""
        if self._confirm_discard():
            self.root.destroy()

    def save_dxf(self) -> None:
        """Exporta o desenho como DXF."""
        if not self.contours:
            messagebox.showinfo("JEtracing", "Não há desenho.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar DXF",
            defaultextension=".dxf",
            initialfile=os.path.splitext(os.path.basename(self.filename))[0]
            or "desenho",
            filetypes=[("DXF", "*.dxf")],
        )
        if path and self._write(lambda: export_dxf(self.contours, path), path):
            self.editor.dirty = False

    def save_dialog(self) -> None:
        """Gera o G-code, se necessário, e pergunta onde salvar."""
        if not self.gcode and not self.generate():
            return
        base = os.path.splitext(os.path.basename(self.filename))[0] or "corte"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Salvar G-code",
            defaultextension=".tap",
            initialfile=base + ".tap",
            filetypes=_SAVE_TYPES,
        )
        if path:
            self._write(lambda: save_gcode(self.gcode, path), path)

    def save_json(self) -> None:
        """Salva os contornos com as escolhas de entrada e sentido."""
        if not self.contours:
            messagebox.showinfo("JEtracing", "Não há desenho.", parent=self.root)
            return
        base = os.path.splitext(os.path.basename(self.filename))[0] or "desenho"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Salvar desenho",
            defaultextension=".json",
            initialfile=base + ".json",
            filetypes=[("JSON JEtracing", "*.json")],
        )
        if path:

            def write() -> None:
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump({"shapes": [c.to_dict() for c in self.contours]}, handle)

            if self._write(write, path):
                self.editor.dirty = False

    def _write(self, action, path: str) -> bool:
        """Executa uma gravação e informa o resultado.

        Args:
            action (Callable): Função que grava.
            path (str): Destino, usado nas mensagens.
        """
        try:
            action()
            self.status.set("Salvo em %s" % path)
            return True
        except OSError as exc:
            log.exception("Falha ao salvar %s", path)
            messagebox.showerror(
                "Não foi possível salvar", "%s\n\n%s" % (path, exc), parent=self.root
            )
            return False
