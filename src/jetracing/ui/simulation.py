"""Simulação do corte no tempo: velocidades e pausas como na máquina."""

import bisect
import tkinter as tk
from typing import List, Sequence, Tuple

import numpy as np

from ..core.finish import durations, speed_of
from ..core.geometry import Point
from ..core.settings import JobSettings
from ..core.toolpath import Move
from . import dims, theme
from .stage import RULER, Stage

# Estilo: cor, nome completo e nome na legenda.
STYLES = {
    "cut": ("#1f5fbf", "corte", "corte"),
    "lead": ("#e67e22", "entrada/avanço", "entrada"),
    "out": ("#1e9e57", "saída rápida", "saída"),
    "tab": ("#c2339b", "micro-ponte", "ponte"),
    "travel": ("#8e9aa6", "deslocamento", "desloc."),
    "rapid": ("#b58fd0", "fio recuado", ""),
}
PAUSE_COLOR = "#c0392b"


def style_of(move: Move) -> str:
    """Estilo de um movimento na tela.

    Args:
        move (Move): Movimento.

    Returns:
        str: Chave de ``STYLES``.
    """
    return "out" if move.out and move.kind in ("lead", "travel") else move.kind


def clock(seconds: float) -> str:
    """Escreve um tempo como ``minutos:segundos``.

    Args:
        seconds (float): Segundos.

    Returns:
        str: Texto.
    """
    whole = int(seconds)
    return "%d:%02d" % (whole // 60, whole % 60)


class SimulationView(Stage):
    """Parte da área de trabalho que mostra o fio cortando."""

    moves: List[Move]
    progress: float

    def load_times(self, settings: JobSettings) -> None:
        """Calcula quando cada movimento termina.

        Args:
            settings (JobSettings): Velocidades do programa.
        """
        self._settings = settings
        self._times = [0.0] + np.cumsum(durations(self.moves, settings)).tolist()

    def set_progress(self, value: float) -> None:
        """Define a fração do tempo já passada na simulação.

        Args:
            value (float): Entre 0 e 1.
        """
        self.progress = min(max(value, 0.0), 1.0)
        self.delete("moves")
        self._draw_moves()
        self.tag_raise("ruler")

    def _draw_moves(self) -> None:
        """Desenha o trajeto até o instante atual da simulação."""
        if not self.moves:
            return
        target = self._times[-1] * self.progress
        # Reason: o instante exato costuma cair no meio de um movimento.
        count = min(max(bisect.bisect_left(self._times, target), 1), len(self.moves))
        pos: Point = (0.0, 0.0)
        run, style = [pos], ""
        pauses: List[Point] = []
        waiting = False
        for i, move in enumerate(self.moves[:count]):
            end = (move.x, move.y)
            if i == count - 1:
                moving = self._times[i + 1] - self._times[i] - move.pause
                gone = target - self._times[i]
                waiting = move.pause > 0 and gone > moving and self.progress < 1
                t = min(gone / moving, 1.0) if moving > 0 else 1.0
                end = (pos[0] + (end[0] - pos[0]) * t, pos[1] + (end[1] - pos[1]) * t)
            if move.pause > 0 and end == (move.x, move.y):
                pauses.append(end)
            if style_of(move) != style:
                self._draw_run(run, style)
                run, style = [pos], style_of(move)
            run.append(end)
            pos = end
        self._draw_run(run, style)
        for p in pauses:
            self._dot(p, 2.5, PAUSE_COLOR, "")
        self._dot(pos, 6, theme.DANGER, "white")
        if self.progress < 1:
            self._readout(self.moves[count - 1], target, waiting)

    def _dot(self, p: Point, size: float, fill: str, outline: str) -> None:
        """Desenha um ponto do trajeto."""
        x, y = self.to_screen(p)
        self.create_oval(
            x - size, y - size, x + size, y + size, fill=fill, outline=outline,
            tags="moves",
        )  # fmt: skip

    def _readout(self, move: Move, now: float, waiting: bool) -> None:
        """Mostra tempo, velocidade e o que o fio está fazendo."""
        speed = self._settings.travel_feed
        if move.kind != "rapid":
            speed = speed_of(move, self._settings)
        state = "pausa de %s s" % dims.fmt(move.pause) if waiting else (
            "%s a %s mm/min" % (STYLES[style_of(move)][1], dims.fmt(speed, 0))
        )  # fmt: skip
        text = "%s de %s   %s" % (clock(now), clock(self._times[-1]), state)
        item = self.create_text(
            RULER + 16, self.winfo_height() - 18, text=text, anchor=tk.W,
            fill=PAUSE_COLOR if waiting else theme.INK, font=dims.FONT, tags="moves",
        )  # fmt: skip
        x0, y0, x1, y1 = self.bbox(item)
        back = self.create_rectangle(
            x0 - 6, y0 - 4, x1 + 6, y1 + 4, fill="white", outline=theme.BORDER,
            tags="moves",
        )  # fmt: skip
        self.tag_lower(back, item)

    def _draw_run(self, run: Sequence[Point], style: str) -> None:
        """Desenha movimentos seguidos do mesmo tipo, com seta de sentido."""
        if not style or len(run) < 2:
            return
        path = np.diff(np.asarray(run), axis=0) * self._scale
        # Reason: nas quinas a seta seria maior que o próprio trecho.
        arrow = tk.LAST if np.hypot(*path.T).sum() > 25 else tk.NONE
        dash: Tuple[int, ...] = (5, 4) if style in ("travel", "rapid") else ()
        self.create_line(
            *self.flat(list(run), False), fill=STYLES[style][0], width=2,
            arrow=arrow, dash=dash, tags="moves",
        )  # fmt: skip
