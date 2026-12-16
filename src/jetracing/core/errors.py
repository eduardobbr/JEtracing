"""Erros de planejamento que a tela sabe ajudar a resolver."""

from typing import List

from .geometry import Contour


class HomeBlocked(ValueError):
    """Há uma peça ou a placa em cima do X0 Y0, de onde o fio sai."""


class TooClose(ValueError):
    """Contornos com problema; ``parts`` são eles, para a tela selecionar."""

    title = "Peças encostadas"

    def __init__(self, message: str, parts: List[Contour]) -> None:
        """Guarda a mensagem e os contornos.

        Args:
            message (str): Texto para o usuário.
            parts (List[Contour]): Contornos em conflito.
        """
        super().__init__(message)
        self.parts = parts


class BadCut(TooClose):
    """Corte da placa que não pode ser feito."""

    title = "Confira os cortes da placa"
