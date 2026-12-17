"""Testes das curvas na tela."""

import numpy as np
import pytest

from jetracing.core.edit import arc_through, circle
from jetracing.ui.pixels import snap_path, to_pixels


def screen(points, scale=1.4, shift=(150.3, 400.6)):
    """Converte mm em pixels, como a área de trabalho."""
    return np.asarray(points, dtype=float) * (scale, -scale) + shift


def turns(path):
    """Giro em cada vértice, em graus e com sinal."""
    sides = np.diff(path, axis=0)
    angles = np.unwrap(np.arctan2(sides[:, 1], sides[:, 0]))
    return np.degrees(np.diff(angles))


def gap(path, center, radius):
    """Maior distância entre os lados de um caminho e um círculo."""
    t = np.linspace(0, 1, 20)[:, None, None]
    spots = (path[:-1] * (1 - t) + path[1:] * t).reshape(-1, 2)
    return np.abs(np.hypot(*(spots - center).T) - radius).max()


@pytest.mark.parametrize("shift", [(150.3, 400.6), (10.5, 20.5), (77.1, 93.9)])
@pytest.mark.parametrize("scale", [0.8, 1.4, 3.0, 9.0])
def test_circle_has_no_ripple(scale, shift):
    """O círculo gira sempre para o mesmo lado e fica no lugar."""
    points = circle((0, 0), 50).points
    path = snap_path(screen(points + points[:1], scale, shift))
    assert (path == np.round(path)).all()
    assert (path[0] == path[-1]).all()
    side = turns(path) * np.sign(turns(path).sum())
    assert side.min() > -2.5
    assert gap(path, shift, 50 * scale) < 0.9


def test_cove_arc_is_smoother_than_plain_rounding():
    """O arco da sanca não vai e volta, como acontecia ao arredondar."""
    exact = screen(arc_through((35, 57), (53, 39), (80.3, 30)).points)
    assert np.ptp(turns(np.round(exact))) > 30
    assert np.ptp(turns(snap_path(exact))) < 15


def test_corners_are_kept():
    """Cantos continuam no lugar, mesmo quando o início é no meio de um lado."""
    path = snap_path(
        np.array([(5, 0), (10, 0), (10, 10), (0, 10), (0, 0), (5, 0)], float)
    )
    assert {(0, 0), (10, 0), (10, 10), (0, 10)} <= {tuple(p) for p in path}


def test_tiny_and_repeated_points():
    """Caminhos mínimos, parados ou enormes não falham."""
    assert snap_path(np.array([(1.2, 3.7)])).tolist() == [[1, 4]]
    assert len(snap_path(np.array([(1.0, 1.0)] * 5))) == 5
    assert snap_path(np.array([(0, 0.5), (9, 0.5 - 1e-12)])).tolist() == [
        [0, 1],
        [9, 1],
    ]
    huge = screen(circle((0, 0), 50).points, 1000)
    assert len(snap_path(huge)) == len(huge)


def test_moving_the_view_keeps_the_curve():
    """Mover a vista desloca a curva inteira, sem mudar a forma."""
    points = np.array(circle((0, 0), 50).points)
    before = np.array(to_pixels(points, 1.4, 150.3, 400.6))
    after = np.array(to_pixels(points, 1.4, 150.3 + 7, 400.6 - 3))
    assert np.allclose((after - before).reshape(-1, 2), (7, -3))
