"""Testes do importador de ``.dc1`` com arquivos sintéticos."""

import struct

import pytest

from jetracing.core.geometry import bounds
from jetracing.importers import load_drawing
from jetracing.importers.base import DrawingError


def record(number, kind, body):
    """Monta um objeto com o cabeçalho de 21 bytes."""
    head = struct.pack("<IHH", number, kind, 0) + b"\xff" * 6 + b"\0\0"
    return head + struct.pack("<fB", 1.0, 0) + body


def polyline(number, points):
    """Monta uma polilinha com bulge."""
    body = struct.pack("<ddI", points[0][0], points[0][1], len(points))
    body += b"".join(struct.pack("<3d", *p) for p in points)
    return record(number, 4, body + struct.pack("<4d", 0, 0, 1, 1))


def write(tmp_path, records, count=None, unit=b"millimeter"):
    """Grava um arquivo mínimo, com a folha de impressão no início."""
    data = b"dc1V0.03\0cdkV0.03\0" + struct.pack("<dI", 1.0, len(unit)) + unit
    total = (len(records) if count is None else count) + 1
    data += b"v1.00\0\0\0\0" + struct.pack("<IIH", total, 1, 0x1C) + b"\xff" * 40
    path = tmp_path / "a.dc1"
    path.write_bytes(data + b"".join(records) + b"\0" * 64)
    return str(path)


def square(first=5):
    """Quatro linhas que formam um quadrado de 100."""
    pts = [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]
    return [
        record(first + i, 1, struct.pack("<4d", *a, *b))
        for i, (a, b) in enumerate(zip(pts, pts[1:]))
    ]


def test_lines_and_arc(tmp_path):
    # O bulge final contém lixo de memória nos arquivos reais.
    arc = polyline(9, [(200, 0, 1.0), (300, 0, 5e250)])
    result = load_drawing(write(tmp_path, square() + [arc]))
    assert [c.closed for c in result.contours] == [True, False]
    assert not result.warnings
    box = bounds([result.contours[1]])
    assert box == pytest.approx((200, -50, 300, 0), abs=0.05)


def test_inches_and_unknown_objects(tmp_path):
    items = square() + [record(9, 77, b"\x07" * 33)] + square(10)[:1]
    result = load_drawing(write(tmp_path, items, unit=b"inch"))
    assert bounds(result.contours)[2] == pytest.approx(2540)
    assert any("1 objeto(s)" in w for w in result.warnings)


def test_invalid_files(tmp_path):
    path = tmp_path / "b.dc1"
    for content in (b"outra coisa", b"dc1V9.99" + b"\0" * 50):
        path.write_bytes(content)
        with pytest.raises(DrawingError):
            load_drawing(str(path))
