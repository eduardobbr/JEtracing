"""Gera os ícones da interface (requer Pillow; só para desenvolvimento).

Uso: python tools/make_icons.py
"""

import math
import os

from PIL import Image, ImageDraw

OUT = os.path.join(
    os.path.dirname(__file__), "..", "src", "jetracing", "assets", "icons"
)
SIZE, K = 22, 12
INK, ACCENT, SOFT = (71, 48, 28, 255), (31, 111, 209, 255), (158, 124, 95, 255)


class Pen:
    """Desenha numa grade de 22 x 22 com superamostragem."""

    def __init__(self):
        self.im = Image.new("RGBA", (SIZE * K, SIZE * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def line(self, *pts, c=INK, w=1.7, close=False):
        pts = [(x * K, y * K) for x, y in pts]
        pts += pts[:1] if close else []
        self.d.line(pts, fill=c, width=int(w * K), joint="curve")
        r = w * K / 2
        for x, y in pts:
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=c)

    def arc(self, cx, cy, r, a, b, c=INK, w=1.7):
        steps = [math.radians(a + (b - a) * i / 48) for i in range(49)]
        self.line(
            *[(cx + r * math.cos(t), cy + r * math.sin(t)) for t in steps], c=c, w=w
        )

    def dot(self, x, y, r=1.9, c=ACCENT):
        self.d.ellipse(((x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K), fill=c)

    def box(self, x0, y0, x1, y1, c=INK, w=1.7, fill=None):
        if fill:
            self.d.rectangle((x0 * K, y0 * K, x1 * K, y1 * K), fill=fill)
        self.line((x0, y0), (x1, y0), (x1, y1), (x0, y1), c=c, w=w, close=True)

    def poly(self, *pts, c=INK):
        self.d.polygon([(x * K, y * K) for x, y in pts], fill=c)


def icons():
    """Devolve nome e função de desenho de cada ícone."""
    half = (158, 124, 95, 110)

    def regular(p, n, cx, cy, r, turn=-90, **kw):
        p.line(
            *[
                (
                    cx + r * math.cos(math.radians(turn + i * 360 / n)),
                    cy + r * math.sin(math.radians(turn + i * 360 / n)),
                )
                for i in range(n)
            ],
            close=True,
            **kw,
        )

    def align(vertical, where):
        def draw(p):
            def b(x0, y0, x1, y1):
                p.box(
                    *((y0, x0, y1, x1) if vertical else (x0, y0, x1, y1)),
                    w=1.3,
                    fill=half,
                )

            at = {0: 3, 1: 11, 2: 19}[where]
            long_, short = {
                0: ((3, 17), (3, 11)),
                1: ((4, 18), (7, 15)),
                2: ((5, 19), (11, 19)),
            }[where]
            b(long_[0], 5, long_[1], 9)
            b(short[0], 13, short[1], 17)
            p.line(
                *(((2, at), (20, at)) if vertical else ((at, 2), (at, 20))), c=ACCENT
            )

        return draw

    return {
        "select": lambda p: p.poly(
            (5, 2.5),
            (5, 18),
            (9, 14.4),
            (11.6, 20),
            (14.2, 18.8),
            (11.6, 13.4),
            (17, 13),
        ),
        "node": lambda p: (
            p.line((4, 17), (9, 5), (18, 12)),
            p.dot(4, 17),
            p.dot(9, 5),
            p.dot(18, 12),
        ),
        "line": lambda p: (p.line((4, 18), (18, 4)), p.dot(4, 18), p.dot(18, 4)),
        "rect": lambda p: (p.box(3, 5, 19, 17), p.dot(3, 5), p.dot(19, 17)),
        "circle": lambda p: (p.arc(11, 11, 8, 0, 360), p.dot(11, 11)),
        "arc": lambda p: (
            p.arc(11, 16, 8.5, 180, 360),
            p.dot(2.5, 16),
            p.dot(11, 7.5),
            p.dot(19.5, 16),
        ),
        "sheetcut": lambda p: (
            p.box(3, 4, 8.5, 18),
            p.box(13.5, 4, 19, 18),
            p.line((11, 1.5), (11, 20.5), c=ACCENT, w=2),
        ),
        "pencil": lambda p: (
            p.line((4, 18), (5.5, 13), (15, 3.5), (18.5, 7), (9, 16.5), close=True),
            p.line((12.5, 6), (16, 9.5), w=1.2),
            p.poly((3.2, 18.8), (4.6, 14.8), (7.2, 17.4), c=ACCENT),
        ),
        "curve": lambda p: (
            p.line(
                *[
                    (3 + i / 3, 11 - 6.5 * math.sin(i / 48 * 2 * math.pi))
                    for i in range(49)
                ]
            ),
            p.dot(3, 11),
            p.dot(11, 11),
            p.dot(19, 11),
        ),
        "bend": lambda p: (
            p.line((3, 9), (3, 19), (19, 19), (19, 9)),
            p.line((3, 9), (19, 9), c=SOFT, w=0.9),
            p.arc(11, 13, 9, 206, 334, c=ACCENT, w=2.1),
        ),
        "polygon": lambda p: regular(p, 6, 11, 11, 8.5),
        "text": lambda p: (
            p.line((4, 4), (18, 4), w=2.2),
            p.line((11, 4), (11, 18), w=2.2),
            p.line((8, 18), (14, 18), w=1.6),
        ),
        "measure": lambda p: (
            p.line((3, 4), (3, 18), c=SOFT),
            p.line((19, 4), (19, 18), c=SOFT),
            p.line((4, 11), (18, 11), c=ACCENT),
            p.poly((3.6, 11), (7.6, 8.6), (7.6, 13.4), c=ACCENT),
            p.poly((18.4, 11), (14.4, 8.6), (14.4, 13.4), c=ACCENT),
        ),
        "trim": lambda p: (
            p.arc(6, 16.5, 2.6, 0, 360),
            p.arc(16, 16.5, 2.6, 0, 360),
            p.line((7.4, 14.3), (15, 3)),
            p.line((14.6, 14.3), (7, 3)),
        ),
        "fillet": lambda p: (
            p.line((3, 19), (3, 12)),
            p.arc(12, 12, 9, 180, 270, c=ACCENT, w=2.1),
            p.line((12, 3), (19, 3)),
            p.line((3, 8), (3, 3), (8, 3), c=half, w=1.2),
        ),
        "pan": lambda p: (
            p.line((11, 3), (11, 19)),
            p.line((3, 11), (19, 11)),
            p.line((8.5, 5.5), (11, 3), (13.5, 5.5)),
            p.line((8.5, 16.5), (11, 19), (13.5, 16.5)),
            p.line((5.5, 8.5), (3, 11), (5.5, 13.5)),
            p.line((16.5, 8.5), (19, 11), (16.5, 13.5)),
        ),
        "new": lambda p: (
            p.line((5, 2.5), (13, 2.5), (17.5, 7), (17.5, 19.5), (5, 19.5), close=True),
            p.line((13, 2.5), (13, 7), (17.5, 7), w=1.3),
        ),
        "open": lambda p: (
            p.line((3, 18), (3, 5), (8.5, 5), (10.5, 7.5), (18, 7.5), (18, 10)),
            p.line((3, 18), (6, 10), (20.5, 10), (17.5, 18), close=True),
        ),
        "save": lambda p: (
            p.line((3, 3), (15.5, 3), (19, 6.5), (19, 19), (3, 19), close=True),
            p.box(7, 12, 15, 19, w=1.3),
            p.box(7, 3, 13.5, 7.5, w=1.3),
        ),
        "undo": lambda p: (
            p.arc(11, 12.5, 6.5, 200, 420),
            p.poly((2, 11.5), (8.4, 11.8), (4, 5.6)),
        ),
        "redo": lambda p: (
            p.arc(11, 12.5, 6.5, 120, 340),
            p.poly((20, 11.5), (13.6, 11.8), (18, 5.6)),
        ),
        "fit": lambda p: (
            p.line((3, 8), (3, 3), (8, 3)),
            p.line((14, 3), (19, 3), (19, 8)),
            p.line((19, 14), (19, 19), (14, 19)),
            p.line((8, 19), (3, 19), (3, 14)),
            p.box(8, 8, 14, 14, c=ACCENT, w=1.5),
        ),
        "table": lambda p: (
            p.box(3, 3, 19, 19),
            p.line((8.3, 3), (8.3, 19), c=SOFT, w=0.8),
            p.line((13.7, 3), (13.7, 19), c=SOFT, w=0.8),
            p.line((3, 8.3), (19, 8.3), c=SOFT, w=0.8),
            p.line((3, 13.7), (19, 13.7), c=SOFT, w=0.8),
        ),
        "zoomin": lambda p: (
            p.arc(9.5, 9.5, 6.3, 0, 360),
            p.line((14.2, 14.2), (19, 19), w=2.4),
            p.line((6.5, 9.5), (12.5, 9.5), c=ACCENT),
            p.line((9.5, 6.5), (9.5, 12.5), c=ACCENT),
        ),
        "zoomout": lambda p: (
            p.arc(9.5, 9.5, 6.3, 0, 360),
            p.line((14.2, 14.2), (19, 19), w=2.4),
            p.line((6.5, 9.5), (12.5, 9.5), c=ACCENT),
        ),
        "rotate": lambda p: (
            p.arc(11, 11.5, 7, -50, 230),
            p.poly((17.6, 3), (17.4, 9.4), (11.8, 6.2)),
        ),
        "mirror_h": lambda p: (
            p.line((11, 2), (11, 20), c=ACCENT, w=1.2),
            p.line((8, 5), (8, 17), (2.5, 17), close=True),
            p.poly((14, 5), (14, 17), (19.5, 17), c=SOFT),
        ),
        "mirror_v": lambda p: (
            p.line((2, 11), (20, 11), c=ACCENT, w=1.2),
            p.line((5, 8), (17, 8), (17, 2.5), close=True),
            p.poly((5, 14), (17, 14), (17, 19.5), c=SOFT),
        ),
        "duplicate": lambda p: (
            p.box(3, 3, 14, 14),
            p.box(8, 8, 19, 19, c=ACCENT, fill=(255, 255, 255, 255)),
        ),
        "array": lambda p: [
            p.box(x, y, x + 6, y + 6, w=1.4, c=INK if x + y == 6 else SOFT)
            for x in (3, 13)
            for y in (3, 13)
        ],
        "offset": lambda p: (
            p.box(3, 3, 19, 19),
            p.box(7.5, 7.5, 14.5, 14.5, c=ACCENT, w=1.5),
        ),
        "join": lambda p: (
            p.line((3, 17), (9, 11)),
            p.line((13, 11), (19, 5)),
            p.line((9, 11), (13, 11), c=ACCENT, w=2.2),
            p.dot(9, 11),
            p.dot(13, 11),
        ),
        "delete": lambda p: (
            p.line((4, 5.5), (18, 5.5)),
            p.line((8.5, 5.5), (8.5, 3), (13.5, 3), (13.5, 5.5)),
            p.line((5.5, 5.5), (6.5, 19), (15.5, 19), (16.5, 5.5)),
            p.line((9.3, 9), (9.3, 15.5), w=1.2),
            p.line((12.7, 9), (12.7, 15.5), w=1.2),
        ),
        "play": lambda p: p.poly((6, 3), (6, 19), (19, 11), c=ACCENT),
        "pause": lambda p: (
            p.line((8, 4), (8, 18), c=ACCENT, w=3),
            p.line((14, 4), (14, 18), c=ACCENT, w=3),
        ),
        "center": lambda p: (
            p.box(3, 3, 19, 19, c=SOFT, w=1.2),
            p.box(8, 8, 14, 14, fill=half),
            p.line((11, 1.5), (11, 20.5), c=ACCENT, w=1),
            p.line((1.5, 11), (20.5, 11), c=ACCENT, w=1),
        ),
        "al_left": align(False, 0),
        "al_hcenter": align(False, 1),
        "al_right": align(False, 2),
        "al_top": align(True, 0),
        "al_vcenter": align(True, 1),
        "al_bottom": align(True, 2),
    }


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, draw in icons().items():
        pen = Pen()
        draw(pen)
        pen.im.resize((SIZE, SIZE), Image.LANCZOS).save(
            os.path.join(OUT, name + ".png"), optimize=True
        )
