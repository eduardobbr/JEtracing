"""Tipos comuns aos importadores."""

from dataclasses import dataclass, field
from typing import List

from ..core.geometry import Contour


class DrawingError(ValueError):
    """Falha de importação com mensagem própria para o usuário."""


@dataclass
class ImportResult:
    """Contornos importados, sempre em milímetros."""

    contours: List[Contour]
    warnings: List[str] = field(default_factory=list)
