"""Painéis de configuração de corte e de máquina."""

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from ..core.settings import JobSettings

_CUT_FIELDS: List[Tuple[str, str]] = [
    ("feed_rate", "Velocidade de corte (mm/min)"),
    ("travel_feed", "Velocidade de deslocamento (mm/min)"),
    ("kerf", "Largura do corte / kerf (mm)"),
    ("lead_length", "Entrada e saída (mm)"),
    ("min_gap", "Distância mínima até onde o fio já passou (mm)"),
]
_RELEASE_FIELDS: List[Tuple[str, str]] = [
    ("overcut", "Avanço nas quinas e no fim (mm), 0 = não fazer"),
    ("overcut_pause", "Pausa depois do avanço (s)"),
    ("corner_pause", "Pausa nas quinas de dentro (s)"),
    ("lead_gap", "Distância entre a entrada e a saída (mm)"),
    ("exit_speed", "Velocidade na saída (x a de corte)"),
    ("tab_count", "Micro-pontes por peça, 0 = nenhuma"),
    ("tab_length", "Comprimento da micro-ponte (mm)"),
    ("tab_height", "Altura do salto (mm)"),
    ("tab_speed", "Velocidade no salto (x a de corte)"),
]
_MACHINE_FIELDS: List[Tuple[str, str]] = [
    ("wire_control", "Ligar o fio com M3 e desligar com M5"),
    ("wire_power", "Potência do fio (S), 0 = não enviar"),
    ("warmup_seconds", "Aquecimento antes do corte (s)"),
    ("dwell_in_ms", "Mach3 com G4 em milissegundos"),
    ("exact_stop", "Cantos exatos (G61)"),
    ("table_width", "Largura da mesa (mm), 0 = não conferir"),
    ("table_height", "Altura da mesa (mm), 0 = não conferir"),
    ("has_z", "A máquina recua o fio pelo eixo Z"),
    ("safe_z", "Z com o fio fora do material (mm)"),
    ("cut_z", "Z de corte (mm)"),
    ("plunge_feed", "Velocidade de descida do Z (mm/min)"),
]
_TABS = (
    ("Corte", _CUT_FIELDS),
    ("Soltar", _RELEASE_FIELDS),
    ("Máquina", _MACHINE_FIELDS),
)
_BLOCK = ("block_x", "block_y", "block_width", "block_height")


class SettingsPanel:
    """Liga os campos da tela a um ``JobSettings``."""

    def __init__(
        self, notebook: ttk.Notebook, settings: JobSettings, on_change: Callable
    ) -> None:
        """Cria as abas "Corte", "Soltar" e "Máquina".

        Args:
            notebook (ttk.Notebook): Onde as abas são criadas.
            settings (JobSettings): Valores iniciais.
            on_change (Callable): Chamado a cada alteração.
        """
        self._vars: Dict[str, tk.Variable] = {}
        for title, items in _TABS:
            tab = ttk.Frame(notebook, padding=10)
            tab.columnconfigure(0, weight=1)
            notebook.add(tab, text=title)
            for row, (name, label) in enumerate(items):
                self._add_field(tab, row, name, label, getattr(settings, name))
            if title == "Máquina":
                self._add_units(tab, len(items), settings.units)
        for name in _BLOCK:
            self._vars[name] = tk.StringVar(value="%.10g" % getattr(settings, name))
        for var in self._vars.values():
            var.trace_add("write", lambda *_: on_change())

    def _add_field(self, tab, row: int, name: str, label: str, value) -> None:
        """Cria uma caixa de seleção ou um campo numérico."""
        if isinstance(value, bool):
            var: tk.Variable = tk.BooleanVar(value=value)
            widget = ttk.Checkbutton(tab, text=label, variable=var)
            widget.grid(row=row, column=0, columnspan=2, sticky="w", pady=4)
        else:
            var = tk.StringVar(value=("%g" % value).replace(".", ","))
            ttk.Label(tab, text=label, wraplength=185).grid(
                row=row, column=0, sticky="w", pady=4
            )
            entry = ttk.Entry(tab, textvariable=var, width=9, justify="right")
            entry.grid(row=row, column=1, sticky="e", padx=(8, 0))
        self._vars[name] = var

    def _add_units(self, tab, row: int, value: str) -> None:
        """Cria a escolha de unidade do G-code."""
        var = tk.StringVar(value=value)
        ttk.Label(tab, text="Unidade do G-code").grid(row=row, column=0, sticky="w")
        combo = ttk.Combobox(
            tab, textvariable=var, values=("mm", "inches"), width=7, state="readonly"
        )
        combo.grid(row=row, column=1, sticky="e", pady=4)
        self._vars["units"] = var

    def table_size(self) -> Tuple[float, float]:
        """Tamanho da mesa digitado.

        Returns:
            tuple: Largura e altura; 0 quando não informado ou inválido.
        """
        sizes = []
        for name in ("table_width", "table_height"):
            try:
                value = float(self._vars[name].get().strip().replace(",", "."))
                sizes.append(value if 0 < value <= 100000 else 0.0)
            except ValueError:
                sizes.append(0.0)
        return sizes[0], sizes[1]

    def block(self) -> Optional[Tuple[float, float, float, float]]:
        """Placa de isopor.

        Returns:
            Optional[tuple]: ``(min_x, min_y, max_x, max_y)``, ou None.
        """
        x, y, w, h = (float(self._vars[name].get()) for name in _BLOCK)
        return (x, y, x + w, y + h) if w > 0 and h > 0 else None

    def set_block(self, box: Optional[Tuple[float, float, float, float]]) -> None:
        """Guarda a placa.

        Args:
            box (Optional[tuple]): Placa em mm, ou None para tirar.
        """
        x0, y0, x1, y1 = box or (0.0, 0.0, 0.0, 0.0)
        for name, value in zip(_BLOCK, (x0, y0, x1 - x0, y1 - y0)):
            self._vars[name].set("%.10g" % value)

    def set_table(self, width: str, height: str) -> None:
        """Preenche o tamanho da mesa.

        Args:
            width (str): Largura em mm.
            height (str): Altura em mm.
        """
        self._vars["table_width"].set(width)
        self._vars["table_height"].set(height)

    def read(self) -> JobSettings:
        """Lê e valida os campos.

        Returns:
            JobSettings: Configurações válidas.

        Raises:
            ValueError: Com a mensagem para o usuário.
        """
        labels = dict(_CUT_FIELDS + _RELEASE_FIELDS + _MACHINE_FIELDS)
        values = {}
        for name, var in self._vars.items():
            value = var.get()
            if name in labels and isinstance(value, str):
                try:
                    value = float(value.strip().replace(",", "."))
                except ValueError:
                    raise ValueError("Número inválido em:\n%s" % labels[name])
            values[name] = value
        # Reason: na mesa desenhada, a posição vista é a posição de corte.
        values.update(move_to_origin=False, scale=1.0)
        settings = JobSettings.from_dict(values)
        settings.validate()
        return settings
