"""Mesa, grade e réguas em milímetros."""

import tkinter as tk
from typing import Optional, Tuple

import numpy as np

from ..core.geometry import Point
from . import dims, theme

RULER = 24
_STEPS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000)


class Stage(tk.Canvas):
    """Canvas que sabe desenhar a mesa em escala."""

    table: Tuple[float, float, float, float]
    table_note: str
    block: Optional[Tuple[float, float, float, float]]
    grid: float
    _scale: float
    _ox: float
    _oy: float

    def to_screen(self, p: Point) -> Point:
        """Converte mm para pixels.

        Args:
            p (Point): Ponto do desenho.

        Returns:
            Point: Posição na tela.
        """
        return p[0] * self._scale + self._ox, self._oy - p[1] * self._scale

    def to_world(self, x: float, y: float) -> Point:
        """Converte pixels para mm.

        Args:
            x (float): Pixel X.
            y (float): Pixel Y.

        Returns:
            Point: Ponto do desenho.
        """
        return (x - self._ox) / self._scale, (self._oy - y) / self._scale

    def snap_grid(self) -> float:
        """Passo da grade que o mouse consegue acertar no zoom atual.

        Returns:
            float: Passo em mm; 0 se a grade estiver desligada.
        """
        # Reason: com a mesa toda na tela, 1 pixel vale mais que 1 mm e a
        # grade fina daria medidas quebradas como 99 em vez de 100.
        steps = (self.grid * k for k in _STEPS)
        return next((s for s in steps if s * self._scale >= 4), self.grid)

    def _grid_step(self, pixels: float) -> int:
        """Menor passo redondo com pelo menos ``pixels`` na tela."""
        return next((s for s in _STEPS if s * self._scale >= pixels), _STEPS[-1])

    def _draw_table(self) -> None:
        """Desenha a mesa com a grade em escala."""
        x0, y0 = self.to_screen((self.table[0], self.table[3]))
        x1, y1 = self.to_screen((self.table[2], self.table[1]))
        self.create_rectangle(x0 + 4, y0 + 4, x1 + 4, y1 + 4, fill="#c6bdb1", width=0)
        self.create_rectangle(x0, y0, x1, y1, fill=theme.TABLE, width=0)
        if self.block:
            self.create_rectangle(
                *self.to_screen(self.block[:2]), *self.to_screen(self.block[2:]),
                fill=theme.FOAM, width=0,
            )  # fmt: skip
        left, top = max(x0, 0), max(y0, 0)
        right, bottom = min(x1, self.winfo_width()), min(y1, self.winfo_height())
        if right > left and bottom > top:
            minor, major = self._grid_step(9), self._grid_step(60)
            for step, color in ((minor, theme.GRID_MINOR), (major, theme.GRID_MAJOR)):
                a, b = self.to_world(left, bottom), self.to_world(right, top)
                for k in range(int(a[0] // step) + 1, int(b[0] // step) + 1):
                    x = k * step * self._scale + self._ox
                    self.create_line(x, top, x, bottom, fill=color)
                for k in range(int(a[1] // step) + 1, int(b[1] // step) + 1):
                    y = self._oy - k * step * self._scale
                    self.create_line(left, y, right, y, fill=color)
        self.create_rectangle(x0, y0, x1, y1, outline=theme.TAN, width=2)
        self.create_text(
            x1 - 6, y0 - 11, anchor=tk.E, fill=theme.MUTED, font=dims.FONT,
            text="Mesa %s x %s mm%s"
            % (dims.fmt(self.table[2]), dims.fmt(self.table[3]), self.table_note),
        )  # fmt: skip

    def _draw_block(self) -> None:
        """Contorna a placa e escreve o tamanho dela."""
        if not self.block:
            return
        x0, y0, x1, y1 = self.block
        left, top = self.to_screen((x0, y1))
        right, bottom = self.to_screen((x1, y0))
        self.create_rectangle(
            left, top, right, bottom, outline=theme.FOAM_LINE, width=2, dash=(7, 4)
        )
        self.create_text(
            left + 2, top - 11, anchor=tk.W, fill=theme.FOAM_LINE, font=dims.FONT,
            text="Placa de isopor %s x %s mm (não é cortada)"
            % (dims.fmt(x1 - x0), dims.fmt(y1 - y0)),
        )  # fmt: skip

    def _draw_intro(self) -> None:
        """Explica os primeiros passos na mesa vazia."""
        steps = ["1. Desenhe o que quiser, clique em Sanca... ou abra um arquivo",
                 "2. Clique em Cortar, confira e salve o G-code"]  # fmt: skip
        if not self.block:
            steps.insert(0, "1. Informe a Placa de isopor: o tamanho e onde ela está")
            steps[1], steps[2] = "2" + steps[1][1:], "3" + steps[2][1:]
        self.create_text(
            (self.winfo_width() + RULER) / 2, (self.winfo_height() + RULER) / 2,
            text="\n\n".join(steps), fill=theme.MUTED, font=("Helvetica", 14),
            tags="intro",
        )  # fmt: skip

    def _draw_rulers(self) -> None:
        """Desenha as réguas em mm no topo e à esquerda."""
        width, height = self.winfo_width(), self.winfo_height()
        kw = {"fill": theme.PANEL, "outline": theme.BORDER, "tags": "ruler"}
        self.create_rectangle(0, 0, width, RULER, **kw)
        self.create_rectangle(0, 0, RULER, height, **kw)
        major = self._grid_step(60)
        minor = next(
            (s for s in _STEPS if s * self._scale >= 6 and major % s == 0), major
        )
        a, b = self.to_world(RULER, height), self.to_world(width, RULER)
        text = {"fill": theme.MUTED, "font": ("Helvetica", 9), "tags": "ruler"}
        line = {"fill": theme.TAN, "tags": "ruler"}
        for k in range(int(np.ceil(a[0] / minor)), int(b[0] // minor) + 1):
            x = k * minor * self._scale + self._ox
            big = k * minor % major == 0
            self.create_line(x, RULER - (11 if big else 5), x, RULER, **line)
            if big:
                self.create_text(x + 3, 7, text=k * minor, anchor=tk.W, **text)
        for k in range(int(np.ceil(a[1] / minor)), int(b[1] // minor) + 1):
            y = self._oy - k * minor * self._scale
            big = k * minor % major == 0
            self.create_line(RULER - (11 if big else 5), y, RULER, y, **line)
            if big:
                self.create_text(
                    7, y - 3, text=k * minor, anchor=tk.W, angle=90, **text
                )
        self.create_rectangle(0, 0, RULER, RULER, **kw)
        self.create_text(RULER / 2, RULER / 2, text="mm", **text)
