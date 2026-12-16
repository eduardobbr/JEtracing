"""Ferramenta de seleção: mover, redimensionar e girar com cotas ao vivo."""

import math
from typing import TYPE_CHECKING, List, Optional, Tuple

from ..core import edit, modify
from ..core.geometry import Contour, Point, bounds, distance
from ..core.snap import Box, as_circle
from . import dims, theme
from .tools import Tool

if TYPE_CHECKING:  # pragma: no cover
    from .viewer import MouseEvent

HANDLE_PX = 8
ROTATE_PX = 22
_HANDLES = ((0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (1, 2), (0, 2), (0, 1))


class SelectTool(Tool):
    """Seleciona, move, redimensiona e gira com cotas ao vivo."""

    name, label, icon, shortcut = "select", "Selecionar", "select", "V"
    hint = (
        "Clique numa peça; arraste para mover. Alças: tamanho (Shift livre) e giro "
        "(Shift 15°). Setas: ajuste fino."
    )
    pointer = "arrow"

    def __init__(self, editor) -> None:
        """Inicializa em repouso.

        Args:
            editor (Editor): Editor do desenho.
        """
        super().__init__(editor)
        self._mode = ""
        self._start: Optional["MouseEvent"] = None
        self._handle: Tuple[int, int] = (0, 0)
        self._was_selected = False
        self._ghost: List[Contour] = []
        self._box: Optional[Box] = None
        self._guides: list = []
        self._value: object = None

    def _bounds(self) -> Optional[Box]:
        """Caixa da seleção."""
        return bounds([self.view.contours[i] for i in self.ed.selected()])

    def _handles(self, box: Box) -> List[Tuple[Tuple[int, int], Point]]:
        """Posição na tela das alças de tamanho."""
        xs = (box[0], (box[0] + box[2]) / 2, box[2])
        ys = (box[1], (box[1] + box[3]) / 2, box[3])
        wide, tall = box[2] - box[0] > 1e-6, box[3] - box[1] > 1e-6
        # Reason: em peças pequenas na tela as alças do meio cobririam tudo.
        small_w = wide and (box[2] - box[0]) * self.view.scale_px < 36
        small_h = tall and (box[3] - box[1]) * self.view.scale_px < 36
        return [
            (h, self.view.to_screen((xs[h[0]], ys[h[1]])))
            for h in _HANDLES
            if (wide or h[0] == 1)
            and (tall or h[1] == 1)
            and not (small_w and h[0] == 1)
            and not (small_h and h[1] == 1)
        ]

    def _knob(self, box: Box) -> Point:
        """Posição na tela da alça de giro."""
        x, y = self.view.to_screen((box[2], box[3]))
        return x + ROTATE_PX, y - ROTATE_PX

    def _hit(self, ev: "MouseEvent") -> Tuple[str, Tuple[int, int]]:
        """Descobre se o mouse está sobre uma alça."""
        box = self._bounds()
        if box:
            if distance(self._knob(box), (ev.x, ev.y)) <= HANDLE_PX + 2:
                return "rotate", (0, 0)
            for handle, p in self._handles(box):
                if distance(p, (ev.x, ev.y)) <= HANDLE_PX:
                    return "resize", handle
        return "", (0, 0)

    def hover(self, ev: "MouseEvent") -> None:
        """Muda o cursor conforme o que está embaixo."""
        mode, handle = self._hit(ev)
        pointer = "arrow"
        if mode == "rotate":
            pointer = "exchange"
        elif mode:
            pointer = (
                "sb_h_double_arrow" if handle[1] == 1
                else "sb_v_double_arrow" if handle[0] == 1 else "sizing"
            )  # fmt: skip
        elif self.view.pick(ev.x, ev.y)[0] is not None:
            pointer = "fleur"
        if str(self.view["cursor"]) != pointer:
            self.view.config(cursor=pointer)

    def press(self, ev: "MouseEvent") -> None:
        """Decide entre alça, peça ou caixa de seleção."""
        self._reset()
        self._start = ev
        self._mode, self._handle = self._hit(ev)
        if self._mode:
            return
        index, point = self.view.pick(ev.x, ev.y)
        chosen = set(self.ed.selected())
        if index is None:
            self._mode = "box"
            if not ev.shift:
                self.ed.select(())
            return
        self._mode = "move"
        self._was_selected = index in chosen and len(chosen) > 1
        if ev.shift:
            self.ed.select(chosen ^ {index}, point)
        elif index not in chosen:
            self.ed.select({index}, point)
        else:
            self.ed.select(chosen, point)

    def drag(self, ev: "MouseEvent") -> None:
        """Calcula o resultado provisório da ação."""
        if not self._start or not self._mode or self._mode == "box":
            self._value = ev
            return
        box = self._bounds()
        if box:
            getattr(self, "_drag_" + self._mode)(ev, box)

    def _drag_move(self, ev: "MouseEvent", box: Box) -> None:
        """Move com alinhamento às outras peças e à grade."""
        dx, dy = ev.p[0] - self._start.p[0], ev.p[1] - self._start.p[1]
        if ev.shift:
            dx, dy = (dx, 0.0) if abs(dx) > abs(dy) else (0.0, dy)
        group = self.ed.with_contents()
        self._guides = []
        if self.view.snap_on:
            spot = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
            fx, fy, guides = self.view.index.align_box(
                spot, 7 / self.view.scale_px, set(group)
            )
            grid = self.view.snap_grid()
            hit_x = any(a[0] == b[0] for a, b in guides)
            hit_y = any(a[1] == b[1] for a, b in guides)
            if not hit_x and grid > 0 and not (ev.shift and dx == 0):
                fx = round(spot[0] / grid) * grid - spot[0]
            if not hit_y and grid > 0 and not (ev.shift and dy == 0):
                fy = round(spot[1] / grid) * grid - spot[1]
            dx, dy, self._guides = dx + fx, dy + fy, guides
        self._value = (dx, dy)
        self._box = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
        self._ghost = [
            edit.translated(self.view.contours[i], dx, dy) for i in group[:200]
        ]

    def _drag_resize(self, ev: "MouseEvent", box: Box) -> None:
        """Redimensiona mantendo fixo o lado oposto."""
        chosen = self.ed.selected()
        p = self.view.find_snap(ev, exclude=set(chosen))
        new, (hx, hy) = list(box), self._handle
        low = 0.1
        if hx != 1:
            side = 0 if hx == 0 else 2
            new[side] = min(p[0], box[2] - low) if hx == 0 else max(p[0], box[0] + low)
        if hy != 1:
            side = 1 if hy == 0 else 3
            new[side] = min(p[1], box[3] - low) if hy == 0 else max(p[1], box[1] + low)
        if hx != 1 and hy != 1 and not ev.shift:
            w, h = box[2] - box[0], box[3] - box[1]
            factor = max((new[2] - new[0]) / w, (new[3] - new[1]) / h)
            new[0 if hx == 0 else 2] = (
                box[2] - w * factor if hx == 0 else box[0] + w * factor
            )
            new[1 if hy == 0 else 3] = (
                box[3] - h * factor if hy == 0 else box[1] + h * factor
            )
        self._box = self._value = (new[0], new[1], new[2], new[3])
        self._ghost = modify.fit_to_box(
            [self.view.contours[i] for i in chosen], self._box
        )

    def _drag_rotate(self, ev: "MouseEvent", box: Box) -> None:
        """Gira em torno do centro, em passos de 1 ou 15 graus."""
        center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        # Reason: a alça fica no canto; o giro conta a partir de onde foi pega.
        angle = dims.angle_of(center, ev.p) - dims.angle_of(center, self._start.p)
        step = 15 if ev.shift else 1
        angle = (round(angle / step) * step + 180) % 360 - 180
        self._value = float(angle)
        self._ghost = [
            edit.rotated(self.view.contours[i], angle, center)
            for i in self.ed.with_contents()[:200]
        ]

    def release(self, ev: "MouseEvent", moved: bool) -> None:
        """Aplica a ação."""
        mode, value, start = self._mode, self._value, self._start
        alone = self._was_selected and not ev.shift
        self._reset()
        self.view.snap = None
        if not moved:
            if mode == "move" and alone:
                index, point = self.view.pick(ev.x, ev.y)
                self.ed.select(() if index is None else {index}, point)
        elif mode == "box" and start:
            a, b = start.p, ev.p
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            inside = {
                i for i, c in enumerate(self.view.index.boxes)
                if c and x0 <= c[0] and c[2] <= x1 and y0 <= c[1] and c[3] <= y1
            }  # fmt: skip
            self.ed.select(inside | (set(self.ed.selected()) if ev.shift else set()))
        elif value is None:
            return
        elif mode == "move" and value != (0.0, 0.0):
            self.ed.move(*value)
        elif mode == "resize":
            self.ed.resize(value)
        elif mode == "rotate" and value:
            self.ed.rotate(value)

    def double(self, ev: "MouseEvent") -> bool:
        """Duplo clique numa peça edita seus vértices."""
        self._reset()
        if self._hit(ev)[0] or self.view.pick(ev.x, ev.y)[0] is None:
            return False
        self.ed.choose_tool("node")
        return True

    def cancel(self) -> bool:
        """Abandona o arraste.

        Returns:
            bool: True se havia arraste.
        """
        busy = bool(self._ghost)
        self._reset()
        return busy

    def _reset(self) -> None:
        """Volta ao repouso."""
        self._mode, self._start, self._value = "", None, None
        self._ghost, self._box, self._guides = [], None, []

    def overlay(self) -> None:
        """Desenha alças, cotas, folgas e a posição provisória."""
        view = self.view
        if self._mode == "box" and self._start and self._value is not None:
            x, y = view.to_screen(view.cursor)
            view.create_rectangle(
                self._start.x, self._start.y, x, y, outline=theme.ACCENT,
                dash=(4, 3), tags=dims.TAG,
            )  # fmt: skip
            return
        if self._ghost:
            self.outline(self._ghost)
            for a, b in self._guides:
                view.create_line(
                    *view.to_screen(a), *view.to_screen(b), fill=theme.GUIDE,
                    dash=(3, 3), tags=dims.TAG,
                )  # fmt: skip
            if self._mode == "rotate":
                x, y = view.to_screen(view.cursor)
                text = "%s°" % dims.fmt(self._value)
                dims.label(view, x + 18, y, text, theme.ACCENT, "w")
            elif self._box:
                self._gaps(self._box)
                dims.box_dimensions(view, self._box)
            return
        chosen, box = self.ed.selected(), self._bounds()
        if not box:
            return
        x0, y0 = view.to_screen((box[0], box[3]))
        x1, y1 = view.to_screen((box[2], box[1]))
        view.create_rectangle(
            x0, y0, x1, y1, outline=theme.ACCENT, dash=(2, 3), tags=dims.TAG
        )
        self._gaps(box)
        kx, ky = self._knob(box)
        view.create_line(kx, ky, x1, y0, fill=theme.ACCENT, tags=dims.TAG)
        style = {"fill": "white", "outline": theme.ACCENT, "width": 2}
        view.create_oval(kx - 5, ky - 5, kx + 5, ky + 5, tags=dims.TAG, **style)
        self.measure_selection()
        for _, (x, y) in self._handles(box):
            view.create_rectangle(x - 4, y - 4, x + 4, y + 4, tags=dims.TAG, **style)
        self._picked_point(chosen)

    def _picked_point(self, chosen: List[int]) -> None:
        """Marca o vértice que receberá a entrada."""
        point = self.view.selected_point
        if point is not None and len(chosen) == 1:
            pts = self.view.contours[chosen[0]].points
            if point < len(pts):
                x, y = self.view.to_screen(pts[point])
                self.view.create_oval(
                    x - 3, y - 3, x + 3, y + 3, fill=theme.DANGER, outline="",
                    tags=dims.TAG,
                )  # fmt: skip

    def measure_selection(self) -> None:
        """Mostra as cotas das peças selecionadas."""
        box = self._bounds()
        if box:
            shapes = [self.view.contours[i] for i in self.ed.selected()]
            self._shape_dimensions(shapes, box)

    def _shape_dimensions(self, shapes: List[Contour], box: Box) -> None:
        """Cotas próprias de cada tipo de figura."""
        view = self.view
        circle = as_circle(shapes[0]) if len(shapes) == 1 else None
        if circle:
            (cx, cy), r = circle
            c = math.sqrt(0.5) * r
            text = "Ø %s" % dims.fmt(2 * r)
            dims.dimension(view, (cx - c, cy - c), (cx + c, cy + c), 0, text)
            return
        dims.box_dimensions(view, box)
        if len(shapes) != 1 or len(shapes[0].points) > 12:
            return
        pts = shapes[0].points
        ends = pts[1:] + pts[:1] if shapes[0].closed else pts[1:]
        middle = view.to_screen(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
        for a, b in zip(pts, ends):
            if abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6:
                continue  # Trecho reto já aparece na largura ou altura.
            pa, pb = view.to_screen(a), view.to_screen(b)
            side = (pb[0] - pa[0]) * (middle[1] - pa[1]) - (pb[1] - pa[1]) * (
                middle[0] - pa[0]
            )
            dims.dimension(view, a, b, 14 if side >= 0 else -14, color=theme.MUTED)

    def _gaps(self, box: Box) -> None:
        """Distâncias até as peças vizinhas e as bordas da mesa."""
        for gap in self.view.index.gaps(box, set(self.ed.with_contents())):
            color = theme.TAN if gap.to_table else theme.GAP
            dims.dimension(self.view, gap.a, gap.b, 0, color=color, min_px=26)
