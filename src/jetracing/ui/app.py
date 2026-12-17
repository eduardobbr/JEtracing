"""Janela principal do JEtracing."""

import logging
import os
import tkinter as tk
from tkinter import messagebox, ttk
from typing import List, Optional

from .. import __version__
from ..core.block import outside
from ..core.errors import HomeBlocked, TooClose
from ..core.geometry import Contour, bounds
from ..core.postprocessor import generate_gcode
from ..core.settings import data_dir, load_settings, save_settings
from ..core.text_export import font_families
from ..core.toolpath import Plan, plan_job
from . import dims, theme
from .block import BlockCommands
from .branding import apply_branding
from .models import ModelsDialog
from .dialogs import ask_form
from .editor import Editor
from .fill import ask_and_fill
from .files import FileCommands
from .menus import bind_keys, build_menu, popup
from .panels import DrawBar, PathPanel, build_toolbox
from .settings_panel import SettingsPanel
from .simulation import PAUSE_COLOR, STYLES
from .viewer import Viewer

log = logging.getLogger("jetracing")


class App(FileCommands, BlockCommands):
    """Aplicativo desktop."""

    def __init__(self, root: tk.Tk) -> None:
        """Monta a janela.

        Args:
            root (tk.Tk): Janela raiz.
        """
        self.root = root
        self.contours: List[Contour] = []
        self.filename = ""
        self.plan: Optional[Plan] = None
        self.gcode = ""
        self._playing = False
        self._fonts: List[str] = []
        self._not_block = set()
        self._settings_path = os.path.join(data_dir(), "settings.json")
        self.editor = Editor(self)
        root.title("JEtracing %s - JE Molduras" % __version__)
        width = min(1440, root.winfo_screenwidth() - 40)
        height = min(900, root.winfo_screenheight() - 90)
        root.geometry("%dx%d+20+30" % (width, height))
        root.minsize(1020, 680)
        root.report_callback_exception = self._on_unexpected_error
        theme.apply_theme(root)
        build_menu(self)
        self._build_toolbar()
        self._build_status()
        side = ttk.Frame(root, width=330)
        side.pack(side=tk.RIGHT, fill=tk.Y)
        side.pack_propagate(False)
        main = ttk.Frame(root)
        main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._build_simulation(main)
        self.draw_bar = DrawBar(self, main)
        build_toolbox(self, main)
        center = ttk.Frame(main)
        center.pack(fill=tk.BOTH, expand=True)
        self._build_notice(center)
        self.viewer = Viewer(center)
        self.viewer.pack(side=tk.BOTTOM, fill=tk.BOTH, expand=True)
        self.viewer.on_cursor = self._show_cursor
        self.viewer.on_menu = lambda event: popup(self, event)
        self.notebook = ttk.Notebook(side)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=(6, 8), pady=(4, 6))
        self.path_panel = PathPanel(self, self.notebook)
        self.settings = SettingsPanel(
            self.notebook, load_settings(self._settings_path), self._settings_changed
        )
        self._build_preview()
        self.editor.attach()
        self.editor.options_changed()
        # Reason: a placa é de cada trabalho; a do anterior não deve reaparecer.
        self.settings.set_block(None)
        self._settings_changed()
        self.path_panel.show()
        bind_keys(self)
        root.protocol("WM_DELETE_WINDOW", self.quit)

    # Montagem da tela -----------------------------------------------------

    def _build_toolbar(self) -> None:
        """Cria os botões principais."""
        bar = ttk.Frame(self.root, padding=(10, 6))
        bar.pack(side=tk.TOP, fill=tk.X)
        apply_branding(self.root, bar)
        for item in (
            ("new", "Novo desenho", self.new_drawing),
            ("open", "Abrir desenho (DXF, SVG, G-code)", self.open_dialog),
            ("save", "Salvar desenho", self.save_json),
            None,
            ("undo", "Desfazer", self.editor.undo),
            ("redo", "Refazer", self.editor.redo),
            None,
            ("zoomin", "Aproximar (roda do mouse)", lambda: self.viewer.zoom(True)),
            ("zoomout", "Afastar (roda do mouse)", lambda: self.viewer.zoom(False)),
            ("fit", "Enquadrar o desenho", lambda: self.viewer.fit()),
            ("table", "Ver a mesa inteira", lambda: self.viewer.fit_table()),
        ):
            if item is None:
                ttk.Separator(bar, orient=tk.VERTICAL).pack(
                    side=tk.LEFT, fill=tk.Y, padx=8, pady=6
                )
            else:
                theme.icon_button(bar, *item).pack(side=tk.LEFT, padx=1)
        # Reason: em janela estreita, o Tk corta o que foi posicionado por último.
        ttk.Button(bar, text="Salvar G-code", command=self.save_dialog).pack(
            side=tk.RIGHT, ipady=2
        )
        ttk.Button(
            bar, text="Cortar (gerar G-code)", command=self.cut, style="Primary.TButton"
        ).pack(side=tk.RIGHT, padx=8)
        for text, command in (
            ("Importar...", self.open_dialog),
            ("Placa de isopor...", self.block_dialog),
            ("Modelos...", self.models_dialog),
            ("Preencher placa...", self.fill_dialog),
            ("Mesa...", self.table_dialog),
        ):
            ttk.Button(bar, text=text, command=command).pack(side=tk.LEFT, padx=(8, 0))

    def _build_status(self) -> None:
        """Cria a barra inferior com mensagens e coordenadas."""
        bar = ttk.Frame(self.root, style="Bar.TFrame", padding=(10, 4))
        bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.status = tk.StringVar(self.root, value="Pronto")
        self.position = ttk.Label(bar, style="Bar.TLabel", width=34, anchor="e")
        self.position.pack(side=tk.RIGHT)
        self.file_label = ttk.Label(bar, text="Desenho novo", style="Bar.TLabel")
        self.file_label.pack(side=tk.RIGHT, padx=8)
        ttk.Label(bar, textvariable=self.status, style="Bar.TLabel").pack(side=tk.LEFT)

    def _build_notice(self, parent: ttk.Frame) -> None:
        """Cria a faixa de avisos, visível só quando há algum."""
        self._notice = ttk.Frame(parent, style="Notice.TFrame", padding=(10, 6))
        self._notice_text = ttk.Label(
            self._notice, style="Notice.TLabel", wraplength=700, justify=tk.LEFT
        )
        ttk.Button(self._notice, text="Entendi", command=lambda: self.notify([])).pack(
            side=tk.RIGHT
        )
        self._notice_text.pack(side=tk.LEFT, fill=tk.X)

    def _build_simulation(self, parent: ttk.Frame) -> None:
        """Cria os controles da simulação.

        Args:
            parent (ttk.Frame): Painel do desenho.
        """
        bar = ttk.Frame(parent, padding=(8, 2, 8, 6))
        bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.play_button = ttk.Button(
            bar, text="Simular corte", image=theme.icon(bar, "play"),
            compound=tk.LEFT, command=self._toggle_play,
        )  # fmt: skip
        self.play_button.pack(side=tk.LEFT)
        self.slider = ttk.Scale(bar, from_=0, to=1, value=1, command=self._on_slide)
        self.slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10)
        shown = [STYLES[k] for k in ("cut", "lead", "out", "tab", "travel")]
        for color, _, text in shown + [(PAUSE_COLOR, "", "pausa")]:
            ttk.Label(bar, text="■", foreground=color).pack(side=tk.LEFT)
            ttk.Label(bar, text=text, style="Muted.TLabel").pack(
                side=tk.LEFT, padx=(2, 8)
            )

    def _build_preview(self) -> None:
        """Cria a aba com o texto do G-code."""
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="G-code")
        self.preview = tk.Text(
            tab, wrap=tk.NONE, width=20, font=("Courier", 11), state=tk.DISABLED,
            bg="#ffffff", fg=theme.INK, relief=tk.FLAT, padx=8, pady=6,
            highlightthickness=1, highlightbackground=theme.BORDER,
        )  # fmt: skip
        scroll = ttk.Scrollbar(tab, command=self.preview.yview)
        self.preview.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.preview.pack(fill=tk.BOTH, expand=True)
        self._preview_tab = tab

    # Informações --------------------------------------------------------------

    def notify(self, notes: List[str]) -> None:
        """Mostra avisos numa faixa acima do desenho.

        Args:
            notes (List[str]): Avisos; vazio esconde a faixa.
        """
        if notes:
            self._notice_text.config(text="\n".join("⚠ " + n for n in notes))
            self._notice.pack(side=tk.TOP, fill=tk.X, before=self.viewer)
        else:
            self._notice.pack_forget()

    def _show_cursor(self) -> None:
        """Mostra a posição do mouse (já com o imã) e o zoom."""
        view = self.viewer
        p = view.snap.point if view.snap else view.cursor
        # Reason: 96 pontos por polegada é o tamanho real na maioria das telas.
        zoom = view.scale_px * 25.4 / 96 * 100
        self.position.config(
            text="X %s   Y %s mm   |   %d%%"
            % (dims.fmt(p[0]), dims.fmt(p[1]), round(zoom))
        )

    def font_names(self) -> List[str]:
        """Fontes que podem virar contorno de corte.

        Returns:
            List[str]: Nomes em ordem alfabética.
        """
        if not self._fonts:
            self.status.set("Procurando fontes instaladas...")
            self.root.update_idletasks()
            self._fonts = font_families()
        return self._fonts

    # Mesa -------------------------------------------------------------------

    def _settings_changed(self) -> None:
        """Aplica o tamanho da mesa e descarta o G-code antigo."""
        width, height = self.settings.table_size()
        self.viewer.table_note = (
            "" if width and height else " (provisória: informe a sua)"
        )
        self.viewer.block = self.settings.block()
        self.viewer.set_table(width or 1000.0, height or 1000.0)
        self._invalidate()

    def table_dialog(self) -> None:
        """Pergunta o tamanho da mesa."""
        table = self.viewer.table
        answer = ask_form(
            self.root,
            "Tamanho da mesa",
            [
                ("w", "Largura, eixo X (mm)", dims.fmt(table[2]), None),
                ("h", "Altura, eixo Y (mm)", dims.fmt(table[3]), None),
            ],
        )
        if answer:
            self.settings.set_table(answer["w"], answer["h"])
            if not all(self.settings.table_size()):
                messagebox.showerror(
                    "Tamanho da mesa", "Digite medidas maiores que zero.",
                    parent=self.root,
                )  # fmt: skip
                return
            self._save_settings()
            self.viewer.fit_table()

    def fill_dialog(self) -> None:
        """Enche a placa com cópias do que foi desenhado."""
        ask_and_fill(self)

    def models_dialog(self) -> None:
        """Abre o catálogo de modelos prontos."""
        ModelsDialog(self)

    def _save_settings(self) -> None:
        """Guarda as configurações para a próxima vez."""
        try:
            save_settings(self.settings.read(), self._settings_path)
        except (OSError, ValueError):
            log.exception("Configurações não foram salvas")

    # Trajeto ----------------------------------------------------------------

    def _invalidate(self, fit: bool = False) -> None:
        """Descarta o G-code gerado, pois algo mudou.

        Args:
            fit (bool): Se deve enquadrar o desenho.
        """
        self._stop()
        had_plan, self.plan, self.gcode = bool(self.plan), None, ""
        self._show_gcode()
        self.viewer.show(self.contours, [], fit)
        if had_plan:
            self.notify([])
            self.status.set("O desenho mudou. Clique em Cortar de novo.")

    def generate(self) -> bool:
        """Planeja o trajeto e gera o G-code.

        Returns:
            bool: True se o G-code foi gerado.
        """
        if not self.contours:
            messagebox.showinfo(
                "JEtracing", "Desenhe ou abra uma peça primeiro.", parent=self.root
            )
            return False
        self.offer_block()
        try:
            settings = self.settings.read()
            self.status.set("Calculando o trajeto...")
            self.root.update_idletasks()
            plan = plan_job(self.contours, settings)
            gcode = generate_gcode(plan, settings, os.path.basename(self.filename))
        except HomeBlocked as exc:
            self.status.set("G-code não gerado")
            question = "%s\n\nMover o desenho todo agora?" % exc
            if not messagebox.askyesno("Peça no X0 Y0", question, parent=self.root):
                return False
            box, block = bounds(self.contours), self.viewer.block
            if block:
                box = tuple(map(min, box[:2], block[:2]))
            self.editor.select_all()
            # Reason: afasta nos dois eixos; o fio precisa contornar a peça.
            dx, dy = max(0.0, 10 - box[0]), max(0.0, 10 - box[1])
            self.editor.move(dx, dy)
            if block:
                self.set_block(
                    (block[0] + dx, block[1] + dy, block[2] + dx, block[3] + dy)
                )
            return self.generate()
        except TooClose as exc:
            self._select_parts(exc.parts, settings.kerf)
            self.status.set("G-code não gerado: confira as peças selecionadas")
            text = "%s\n\nO que precisa de ajuste ficou selecionado no desenho." % exc
            messagebox.showerror(exc.title, text, parent=self.root)
            return False
        except ValueError as exc:
            self.status.set("G-code não gerado")
            messagebox.showerror("Confira os dados", str(exc), parent=self.root)
            return False
        self._save_settings()
        self.editor.choose_tool("select")
        self.editor.select(())
        self.plan, self.gcode = plan, gcode
        self.viewer.show(self.contours, plan.moves, True, settings)
        self.slider.set(1)
        self._show_gcode()
        self.notebook.select(self._preview_tab)
        s = plan.stats
        self.status.set(
            "G-code pronto: peça %s x %s mm | corte %s m | tempo estimado "
            "%d min %02d s"
            % (
                dims.fmt(s["width"], 1), dims.fmt(s["height"], 1), dims.fmt(s["cut_length"] / 1000),
                s["seconds"] // 60, s["seconds"] % 60,
            )
        )  # fmt: skip
        notes = list(plan.warnings)
        block = self.viewer.block
        extra = outside(self.contours, block) if block else 0
        if extra:
            notes.insert(0, "%d peça(s) passam da placa de isopor." % extra)
        self.notify(notes)
        return True

    def _select_parts(self, parts: List[Contour], kerf: float) -> None:
        """Seleciona no desenho os contornos que deram problema.

        Args:
            parts (List[Contour]): Contornos já compensados e unidos.
            kerf (float): Compensação aplicada a eles.
        """
        found = set()
        # Reason: o planejamento usa cópias; a caixa de cada uma identifica o
        # original. Linhas soltas são unidas antes, então basta estarem dentro.
        slack = kerf + 0.01
        for box, opened in [(bounds([p]), not p.closed) for p in parts]:
            for i, contour in enumerate(self.contours):
                mine = bounds([contour])
                gaps = [mine[k] - box[k] for k in range(4)]
                same = max(abs(g) for g in gaps) <= slack
                inside = min(gaps[0], gaps[1], -gaps[2], -gaps[3]) >= -slack
                if same or (opened and inside and not contour.closed):
                    found.add(i)
        self.editor.choose_tool("select")
        self.editor.select(found)

    def _show_gcode(self) -> None:
        """Atualiza o texto do G-code."""
        self.preview.config(state=tk.NORMAL)
        self.preview.delete("1.0", tk.END)
        self.preview.insert(
            "1.0", self.gcode or "Clique em Cortar para ver o programa."
        )
        self.preview.config(state=tk.DISABLED)

    # Simulação ----------------------------------------------------------------

    def _on_slide(self, value: str) -> None:
        """Move a simulação para a posição do controle."""
        if self.plan:
            self.viewer.set_progress(float(value))

    def cut(self) -> None:
        """Calcula o corte e já mostra o fio cortando."""
        if self.generate():
            ready = self.status.get()
            self.slider.set(0)
            self._toggle_play()
            self.status.set(ready + " | Clique em Salvar G-code para levar ao Mach3")

    def _toggle_play(self) -> None:
        """Inicia ou pausa a simulação."""
        if self._playing:
            self._stop()
            return
        if not self.plan and not self.generate():
            return
        if self.viewer.progress >= 1:
            self.slider.set(0)
        self._playing = True
        self.play_button.config(
            text="Pausar", image=theme.icon(self.play_button, "pause")
        )
        self._tick()

    def _stop(self) -> None:
        """Para a simulação."""
        self._playing = False
        self.play_button.config(
            text="Simular corte", image=theme.icon(self.play_button, "play")
        )

    def _tick(self) -> None:
        """Avança a simulação; o trajeto inteiro leva cerca de 20 s."""
        if not self._playing:
            return
        value = min(self.viewer.progress + 0.0025, 1.0)
        self.slider.set(value)
        if value >= 1:
            self._stop()
        else:
            self.root.after(50, self._tick)

    def _on_unexpected_error(self, kind, value, trace) -> None:
        """Registra e mostra erros não previstos, em vez de ocultá-los."""
        log.error("Erro inesperado", exc_info=(kind, value, trace))
        messagebox.showerror(
            "Erro inesperado",
            "%s\n\nOs detalhes foram gravados em:\n%s" % (value, data_dir()),
            parent=self.root,
        )
