"""Área de trabalho: mesa, grade, réguas, peças e simulação."""

import bisect
import tkinter as tk
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from ..core.geometry import Contour, Point, bounds, distance
from ..core.nesting import build_tree, walk
from ..core.snap import SNAP_PX, Box, Snap, SnapIndex
from ..core.toolpath import Move
from . import dims, theme
from .stage import RULER, Stage

MOVE_COLORS = {
    "cut": "#1f5fbf",
    "lead": "#e67e22",
    "travel": "#8e9aa6",
    "rapid": "#b58fd0",
}
PICK_PX = 8


@dataclass
class MouseEvent:
    """Evento do mouse em pixels e em mm."""

    x: float
    y: float
    p: Point
    shift: bool


class Viewer(Stage):
    """Canvas com a mesa em escala e as ferramentas de desenho."""

    def __init__(self, parent: tk.Misc) -> None:
        """Cria a área de trabalho.

        Args:
            parent (tk.Misc): Widget pai.
        """
        super().__init__(parent, bg=theme.DESK, highlightthickness=0)
        self.contours: List[Contour] = []
        self.moves: List[Move] = []
        self.progress = 1.0
        self.selection: Set[int] = set()
        self.selected_point: Optional[int] = None
        self.table = (0.0, 0.0, 1000.0, 1000.0)
        self.block: Optional[Box] = None
        self.tool = None
        self.snap_on, self.grid, self.show_all = True, 1.0, False
        self.snap: Optional[Snap] = None
        self.cursor: Point = (0.0, 0.0)
        self.on_cursor: Callable[[], None] = lambda: None
        self.on_menu: Callable[[tk.Event], None] = lambda _e: None
        self.index = SnapIndex([], self.table)
        self.contents: Dict[int, Set[int]] = {}
        self.table_note = ""
        self._depths: List[Tuple[int, int]] = []
        self._lengths: List[float] = [0.0]
        self._scale, self._ox, self._oy = 1.0, 0.0, 0.0
        self._fit: Optional[str] = "table"
        self._down: Optional[MouseEvent] = None
        self._moved = False
        self._pan: Optional[Tuple[int, int]] = None
        self.bind("<Configure>", self._on_resize)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<Motion>", self._on_motion)
        for button in (2, 3):
            self.bind("<ButtonPress-%d>" % button, self._pan_start)
            self.bind("<B%d-Motion>" % button, self._pan_move)
            self.bind("<ButtonRelease-%d>" % button, self._pan_end)
        self.bind("<Control-Button-1>", lambda e: self._menu(e))
        self.bind("<MouseWheel>", lambda e: self._zoom_at(e.x, e.y, e.delta > 0))
        self.bind("<Button-4>", lambda e: self._zoom_at(e.x, e.y, True))
        self.bind("<Button-5>", lambda e: self._zoom_at(e.x, e.y, False))

    # Coordenadas -----------------------------------------------------------

    @property
    def scale_px(self) -> float:
        """Pixels por milímetro.

        Returns:
            float: Escala.
        """
        return self._scale

    @property
    def area(self) -> Box:
        """Onde as peças devem ficar: a placa ou, sem ela, a mesa.

        Returns:
            Box: Área em mm.
        """
        return self.block or self.table

    @property
    def selected(self) -> Optional[int]:
        """Primeira peça selecionada.

        Returns:
            Optional[int]: Índice.
        """
        return min(self.selection) if self.selection else None

    def flat(self, points: List[Point], closed: bool) -> List[float]:
        """Lista de pixels para o Tk.

        Args:
            points (List[Point]): Pontos em mm.
            closed (bool): Se repete o primeiro ponto no fim.

        Returns:
            List[float]: ``x1, y1, x2, y2...``.
        """
        arr = np.asarray(points, dtype=float)
        if closed:
            arr = np.vstack([arr, arr[:1]])
        arr = arr * (self._scale, -self._scale) + (self._ox, self._oy)
        return arr.ravel().tolist()

    # Conteúdo ----------------------------------------------------------------

    def show(self, contours: List[Contour], moves: List[Move], fit: bool) -> None:
        """Troca o conteúdo exibido.

        Args:
            contours (List[Contour]): Desenho.
            moves (List[Move]): Trajeto, vazio se ainda não foi gerado.
            fit (bool): Se deve enquadrar.
        """
        self.contours, self.moves, self.progress = contours, moves, 1.0
        self.index = SnapIndex(contours, self.area)
        order = {id(c): i for i, c in enumerate(contours)}
        nodes = walk(build_tree(contours)) if len(contours) <= 800 else []
        self._depths = sorted(
            (n.depth, order[id(n.contour)]) for n in nodes if n.contour.closed
        )
        self.contents = {
            order[id(n.contour)]: {order[id(k.contour)] for k in walk(n.children)}
            for n in nodes
            if n.children
        }
        self._lengths = [0.0]
        pos: Point = (0.0, 0.0)
        for move in moves:
            self._lengths.append(self._lengths[-1] + distance(pos, (move.x, move.y)))
            pos = (move.x, move.y)
        if fit:
            self.fit()
        else:
            self.redraw()

    def set_table(self, width: float, height: float) -> None:
        """Define o tamanho da mesa.

        Args:
            width (float): Largura em mm.
            height (float): Altura em mm.
        """
        table = (0.0, 0.0, width, height)
        if table != self.table:
            self.table = table
            self.index = SnapIndex(self.contours, self.area)
            if self._fit == "table":
                self.fit_table()

    def fit(self) -> None:
        """Enquadra o desenho, ou a mesa se estiver vazia."""
        box = bounds(self.contours) or self.block
        if not box:
            self.fit_table()
            return
        self._fit = "drawing"
        if self.block:
            low, high = zip(box[:2], self.block[:2]), zip(box[2:], self.block[2:])
            box = tuple(map(min, low)) + tuple(map(max, high))
        xs = [m.x for m in self.moves] + [box[0], box[2]]
        ys = [m.y for m in self.moves] + [box[1], box[3]]
        self._frame((min(xs), min(ys), max(xs), max(ys)), 80)

    def fit_table(self) -> None:
        """Enquadra a mesa inteira."""
        self._fit = "table"
        self._frame(self.table, 34)

    def _frame(self, box, margin: float) -> None:
        """Ajusta a escala para caber a caixa."""
        width = max(self.winfo_width() - RULER, 100)
        height = max(self.winfo_height() - RULER, 100)
        w, h = max(box[2] - box[0], 1.0), max(box[3] - box[1], 1.0)
        self._scale = max(
            min((width - 2 * margin) / w, (height - 2 * margin) / h), 1e-3
        )
        self._ox = RULER + width / 2 - (box[0] + box[2]) / 2 * self._scale
        self._oy = RULER + height / 2 + (box[1] + box[3]) / 2 * self._scale
        self.redraw()

    def zoom(self, closer: bool) -> None:
        """Aplica zoom no centro da janela.

        Args:
            closer (bool): True para aproximar.
        """
        self._zoom_at(self.winfo_width() / 2, self.winfo_height() / 2, closer)

    def set_progress(self, value: float) -> None:
        """Define a fração do trajeto já percorrida na simulação.

        Args:
            value (float): Entre 0 e 1.
        """
        self.progress = min(max(value, 0.0), 1.0)
        self.delete("moves")
        self._draw_moves()
        self.tag_raise("ruler")

    def _zoom_at(self, x: float, y: float, closer: bool) -> None:
        """Aplica zoom mantendo fixo o ponto sob o cursor."""
        factor = 1.2 if closer else 1 / 1.2
        if not 0.005 < self._scale * factor < 500:
            return
        self._fit = None
        self._ox = x - (x - self._ox) * factor
        self._oy = y - (y - self._oy) * factor
        self._scale *= factor
        self.redraw()
        self.on_cursor()

    # Mouse -------------------------------------------------------------------

    def _event(self, event: tk.Event) -> MouseEvent:
        """Converte um evento do Tk."""
        self.cursor = self.to_world(event.x, event.y)
        return MouseEvent(event.x, event.y, self.cursor, bool(event.state & 0x0001))

    def _on_resize(self, _event: tk.Event) -> None:
        """Reenquadra enquanto o usuário não mexeu na visualização."""
        if self._fit == "table":
            self.fit_table()
        elif self._fit:
            self.fit()
        else:
            self.redraw()

    def _on_press(self, event: tk.Event) -> None:
        """Repassa o clique à ferramenta."""
        self.focus_set()
        self._down, self._moved = self._event(event), False
        if self.tool:
            self.tool.press(self._down)
            self.overlay()

    def _on_drag(self, event: tk.Event) -> None:
        """Repassa o arraste, ignorando tremores do mouse."""
        if not self._down or not self.tool:
            return
        far = abs(event.x - self._down.x) + abs(event.y - self._down.y) > 4
        self._moved = self._moved or far
        if self._moved:
            self.tool.drag(self._event(event))
            self.overlay()
            self.on_cursor()

    def _on_release(self, event: tk.Event) -> None:
        """Repassa o fim do clique ou do arraste."""
        if self._down and self.tool:
            self._down = None
            self.tool.release(self._event(event), self._moved)
            self.overlay()

    def _on_double(self, event: tk.Event) -> None:
        """Repassa o duplo clique."""
        self._down = None
        # Reason: clicar e logo arrastar no mesmo lugar também chega aqui.
        if self.tool and not self.tool.double(self._event(event)):
            self._on_press(event)
        self.overlay()

    def _on_motion(self, event: tk.Event) -> None:
        """Atualiza imã, pré-visualização e coordenadas."""
        ev = self._event(event)
        if self.tool:
            self.tool.hover(ev)
            self.overlay()
        self.on_cursor()

    def _pan_start(self, event: tk.Event) -> None:
        """Começa a mover a vista com o botão direito ou do meio."""
        self._pan, self._moved = (event.x, event.y), False

    def _pan_move(self, event: tk.Event) -> None:
        """Move a vista."""
        if self._pan:
            dx, dy = event.x - self._pan[0], event.y - self._pan[1]
            if self._moved or abs(dx) + abs(dy) > 4:
                self._moved = True
                self.shift_view(dx, dy)
                self._pan = (event.x, event.y)

    def _pan_end(self, event: tk.Event) -> None:
        """Sem arraste, o botão direito abre o menu."""
        self._pan = None
        if not self._moved:
            self._menu(event)

    def _menu(self, event: tk.Event) -> None:
        """Abre o menu da peça sob o cursor."""
        self._event(event)
        self.on_menu(event)

    def shift_view(self, dx: float, dy: float) -> None:
        """Desloca a vista.

        Args:
            dx (float): Pixels em X.
            dy (float): Pixels em Y.
        """
        self._fit = None
        self._ox += dx
        self._oy += dy
        self.redraw()

    def find_snap(self, ev: MouseEvent, extra=(), exclude=None) -> Point:
        """Aplica o imã e guarda o resultado para ser desenhado.

        Args:
            ev (MouseEvent): Posição do mouse.
            extra (Iterable[Point]): Pontos da figura em andamento.
            exclude (Optional[Set[int]]): Contornos a ignorar.

        Returns:
            Point: Ponto final em mm.
        """
        if self.snap_on:
            self.snap = self.index.find(
                ev.p, SNAP_PX / self._scale, self.snap_grid(), extra, exclude
            )
        else:
            self.snap = Snap(ev.p)
        return self.snap.point

    def pick(self, x: float, y: float) -> Tuple[Optional[int], Optional[int]]:
        """Encontra a peça clicada (pela linha ou por dentro) e seu vértice.

        Args:
            x (float): Pixel X.
            y (float): Pixel Y.

        Returns:
            tuple: Índice da peça e do vértice, ou ``(None, None)``.
        """
        p = self.to_world(x, y)
        found = self.index.nearest_contour(p, PICK_PX / self._scale)
        if found is None:
            found = self.index.containing(p)
        if found is None:
            return None, None
        pts = self.contours[found].points
        return found, min(range(len(pts)), key=lambda i: distance(p, pts[i]))

    # Desenho -------------------------------------------------------------------

    def redraw(self) -> None:
        """Redesenha tudo."""
        self.delete("all")
        self._draw_table()
        self._draw_block()
        if not self.contours:
            self._draw_intro()
        self._draw_parts()
        self._draw_moves()
        self._draw_marks()
        self._draw_rulers()
        self.overlay()

    def overlay(self) -> None:
        """Redesenha só o que muda com o mouse: cotas, alças e imã."""
        self.delete(dims.TAG)
        if self.show_all and not self.moves:
            for i, box in enumerate(self.index.boxes[:60]):
                if box and i not in self.selection:
                    dims.box_dimensions(self, box)
        if self.tool:
            self.tool.overlay()
            if self.tool.points:
                self.delete("intro")
        if self.snap and self.snap.kind not in ("", "grade"):
            self._draw_snap(self.snap)
        self.tag_raise("ruler")
        x, y = self.to_screen(self.cursor)
        self.create_line(x, 0, x, RULER, fill=theme.DANGER, tags=dims.TAG)
        self.create_line(0, y, RULER, y, fill=theme.DANGER, tags=dims.TAG)

    def _draw_snap(self, snap: Snap) -> None:
        """Marca o ponto atraído e as guias."""
        for a, b in snap.guides:
            self.create_line(
                *self.to_screen(a), *self.to_screen(b),
                fill=theme.GUIDE, dash=(3, 3), tags=dims.TAG,
            )  # fmt: skip
        x, y = self.to_screen(snap.point)
        self.create_rectangle(
            x - 5, y - 5, x + 5, y + 5, outline=theme.GUIDE, width=2, tags=dims.TAG
        )
        if snap.kind != "alinhado":
            self.create_text(
                x + 10, y + 13, text=snap.kind, fill=theme.GUIDE, anchor=tk.W,
                font=dims.FONT, tags=dims.TAG,
            )  # fmt: skip

    def _draw_parts(self) -> None:
        """Desenha as peças, com furos vazados."""
        busy = bool(self.moves)
        hole = theme.FOAM if self.block else theme.TABLE
        for depth, i in self._depths:
            self.create_polygon(
                *self.flat(self.contours[i].points, False),
                fill=theme.PART if depth % 2 == 0 else hole, width=0,
            )  # fmt: skip
        for i, contour in enumerate(self.contours):
            chosen = i in self.selection and not busy
            color = theme.ACCENT if chosen else theme.PART_LINE
            self.create_line(
                *self.flat(contour.points, contour.closed),
                fill="#c9bfb3" if busy else color, width=2,
            )  # fmt: skip

    def _draw_moves(self) -> None:
        """Desenha o trajeto até o ponto atual da simulação."""
        if not self.moves:
            return
        target = self._lengths[-1] * self.progress
        # Reason: a posição exata costuma cair no meio de um movimento.
        count = min(bisect.bisect_left(self._lengths, target), len(self.moves))
        pos: Point = (0.0, 0.0)
        run, kind = [pos], ""
        for i, move in enumerate(self.moves[:count]):
            end = (move.x, move.y)
            if i == count - 1:
                size = self._lengths[i + 1] - self._lengths[i]
                t = (target - self._lengths[i]) / size if size else 1.0
                end = (pos[0] + (end[0] - pos[0]) * t, pos[1] + (end[1] - pos[1]) * t)
            if move.kind != kind:
                self._draw_run(run, kind)
                run, kind = [pos], move.kind
            run.append(end)
            pos = end
        self._draw_run(run, kind)
        x, y = self.to_screen(pos)
        self.create_oval(
            x - 6, y - 6, x + 6, y + 6, fill=theme.DANGER, outline="white", tags="moves"
        )

    def _draw_run(self, run: List[Point], kind: str) -> None:
        """Desenha movimentos seguidos do mesmo tipo, com seta de sentido."""
        if kind and len(run) > 1:
            dash = (5, 4) if kind in ("travel", "rapid") else ()
            self.create_line(
                *self.flat(run, False), fill=MOVE_COLORS[kind], width=2,
                arrow=tk.LAST, dash=dash, tags="moves",
            )  # fmt: skip

    def _draw_marks(self) -> None:
        """Desenha o zero da máquina e os pontos de entrada."""
        x, y = self.to_screen((0.0, 0.0))
        self.create_line(x, y, x + 34, y, fill="#c0392b", width=3, arrow=tk.LAST)
        self.create_line(x, y, x, y - 34, fill="#1e8449", width=3, arrow=tk.LAST)
        self.create_text(
            x + 2, y + 12, text="X0 Y0", anchor=tk.W, fill=theme.MUTED, font=dims.FONT
        )
        for contour in self.contours:
            idx, color = contour.start_index, "#1e8449"
            if idx is not None and idx < len(contour.points):
                x, y = self.to_screen(contour.points[idx])
                self.create_oval(
                    x - 5, y - 5, x + 5, y + 5, fill=color, outline="white"
                )
                self.create_text(
                    x, y - 13, text="ENTRADA", fill=color, font=("Helvetica", 9, "bold")
                )
