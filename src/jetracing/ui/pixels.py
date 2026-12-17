"""Curvas lisas numa tela que só aceita pixels inteiros."""

from functools import lru_cache
from typing import List

import numpy as np

CORNER = np.radians(12.0)  # Desvio a partir do qual o vértice é um canto.
STEP = 0.25  # Distância entre os candidatos a vértice, em pixels.
SAG = 0.3  # Quanto a tela pode se afastar da curva, em pixels.
REACH = 40.0  # Maior trecho reto usado numa curva, em pixels.
LONGEST = 20000.0  # Curvas maiores que isso, em pixels, ficam como estão.


def to_pixels(
    points: np.ndarray, scale: float, left: float, bottom: float
) -> List[float]:
    """Converte um caminho em mm para a lista de pixels do Tk.

    Args:
        points (np.ndarray): Pontos em mm, (n, 2).
        scale (float): Pixels por mm.
        left (float): Pixel X da origem.
        bottom (float): Pixel Y da origem.

    Returns:
        List[float]: ``x1, y1, x2, y2...``.
    """
    # Reason: mover a vista desloca pixels inteiros; só a fração muda a curva,
    # então o resultado guardado serve enquanto o zoom for o mesmo.
    whole = np.floor((left, bottom))
    part_x, part_y = round(left - whole[0], 6), round(bottom - whole[1], 6)
    path = _cached(points.tobytes(), scale, part_x, part_y)
    return (path + whole).ravel().tolist()


@lru_cache(maxsize=1024)
def _cached(data: bytes, scale: float, left: float, bottom: float) -> np.ndarray:
    """Curva pronta para a tela, guardada para os próximos quadros."""
    points = np.frombuffer(data, dtype=float).reshape(-1, 2)
    return snap_path(points * (scale, -scale) + (left, bottom))


def snap_path(path: np.ndarray) -> np.ndarray:
    """Escolhe pixels inteiros que representam bem um caminho.

    O Tk arredonda cada vértice para um pixel inteiro. Numa curva de trechos
    curtos isso entorta a linha. Aqui os cantos são mantidos e as curvas são
    refeitas com menos vértices, nos lugares em que já passam perto do centro
    de um pixel. Só muda a imagem: o desenho e o G-code não passam por aqui.

    Args:
        path (np.ndarray): Vértices em pixels, (n, 2); fechado se o último
            repetir o primeiro.

    Returns:
        np.ndarray: Vértices inteiros, na mesma ordem.
    """
    if len(path) < 2:
        return _whole(path)
    moved = np.hypot(*np.diff(path, axis=0).T) > 1e-9
    if not moved.any():
        return _whole(path)
    path = path[np.concatenate([[True], moved])]
    if len(path) < 4:
        return _whole(path)
    closed = bool(np.allclose(path[0], path[-1], atol=1e-6))
    sides = np.diff(path, axis=0)
    turn = _turns(sides, np.roll(sides, -1, axis=0))  # No fim de cada lado.
    knots = np.nonzero(turn[:-1] > CORNER)[0] + 1
    if closed and turn[-1] <= CORNER:
        # Reason: o início do contorno não é um canto; começar ali deixaria um
        # dente na curva. Começa num canto ou no ponto mais próximo de um pixel.
        if len(knots):
            first = int(knots[0])
        else:
            first = int(np.argmin(_miss(path[:-1])))
        path = np.vstack([path[first:-1], path[: first + 1]])
        knots = knots[1:] - first
    marks = [0] + [int(k) for k in knots] + [len(path) - 1]
    parts = [_whole(path[:1])]
    for a, b in zip(marks, marks[1:]):
        parts.append(_snap_curve(path[a : b + 1])[1:])
    return np.vstack(parts)


def _turns(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    """Ângulo, sem sinal, entre lados seguidos."""
    cross = before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0]
    return np.abs(np.arctan2(cross, (before * after).sum(axis=1)))


def _whole(points: np.ndarray) -> np.ndarray:
    """Pixel mais próximo; a folga evita que 10,5 oscile entre 10 e 11."""
    return np.floor(points + 0.5 + 1e-6)


def _miss(points: np.ndarray) -> np.ndarray:
    """Distância de cada ponto até o seu pixel."""
    return np.hypot(*(points - _whole(points)).T)


def _snap_curve(curve: np.ndarray) -> np.ndarray:
    """Refaz um trecho sem cantos; as pontas continuam nele."""
    sides = np.diff(curve, axis=0)
    ends = np.concatenate([[0.0], np.cumsum(np.hypot(*sides.T))])
    if len(curve) < 3 or ends[-1] > LONGEST:
        return _whole(curve)
    spots = np.linspace(0.0, ends[-1], int(ends[-1] / STEP) + 2)
    dense = np.column_stack([np.interp(spots, ends, curve[:, k]) for k in (0, 1)])
    bend = np.concatenate([[0.0], np.cumsum(_turns(sides[:-1], sides[1:]))])
    # Reason: o giro é repartido pelos lados para medir a curva entre vértices.
    angle = np.interp(spots, (ends[:-1] + ends[1:]) / 2, bend)
    miss = _miss(dense)
    chosen, i, last = [0], 0, len(spots) - 1
    window = int(REACH / STEP)
    while i < last:
        ahead = slice(i + 1, min(i + window, last) + 1)
        sag = (spots[ahead] - spots[i]) * (angle[ahead] - angle[i]) / 8
        far = max(int(np.searchsorted(sag, SAG, side="right")), 1)
        if i + far >= last:
            break
        near = far // 2
        i += 1 + near + int(np.argmin(miss[i + 1 + near : i + 1 + far]))
        chosen.append(i)
    return _whole(dense[chosen + [last]])
