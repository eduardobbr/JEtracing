"""Configurações de corte e de máquina, com validação."""

import json
import math
import os
import sys
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, List


@dataclass
class JobSettings:
    """Parâmetros de um trabalho. Todas as medidas em mm e mm/min.

    Reason: usa dataclass em vez de pydantic para manter o executável leve e
    compatível com Python 3.8 em Windows de 32 bits.
    """

    feed_rate: float = 300.0
    travel_feed: float = 300.0
    kerf: float = 0.0
    lead_length: float = 3.0
    # Distância mínima entre o fio e as peças ou por onde ele já passou.
    min_gap: float = 0.3
    scale: float = 1.0
    move_to_origin: bool = True
    margin: float = 10.0
    units: str = "mm"
    # Máquina
    has_z: bool = False
    safe_z: float = 10.0
    cut_z: float = 0.0
    plunge_feed: float = 300.0
    wire_control: bool = True
    wire_power: float = 0.0
    warmup_seconds: float = 5.0
    dwell_in_ms: bool = False
    exact_stop: bool = False
    table_width: float = 0.0
    table_height: float = 0.0
    # Placa de isopor na mesa; largura 0 = sem placa. Nunca é cortada.
    block_x: float = 0.0
    block_y: float = 0.0
    block_width: float = 0.0
    block_height: float = 0.0

    def validate(self) -> None:
        """Verifica se os valores são seguros para gerar G-code.

        Raises:
            ValueError: Com uma mensagem para cada valor inválido.
        """
        errors: List[str] = []
        for f in fields(self):
            value = getattr(self, f.name)
            if f.type in (float, "float") and not math.isfinite(value):
                errors.append("Há um valor numérico inválido (%s)." % f.name)
        for name, label in (
            ("feed_rate", "A velocidade de corte"),
            ("travel_feed", "A velocidade de deslocamento"),
            ("plunge_feed", "A velocidade de descida"),
            ("scale", "A escala"),
        ):
            if not getattr(self, name) > 0:
                errors.append("%s deve ser maior que zero." % label)
        for name, label in (
            ("kerf", "A largura do corte"),
            ("lead_length", "A entrada/saída"),
            ("margin", "A margem"),
            ("wire_power", "A potência do fio"),
            ("warmup_seconds", "O aquecimento"),
            ("table_width", "A largura da mesa"),
            ("table_height", "A altura da mesa"),
        ):
            if getattr(self, name) < 0:
                errors.append("%s não pode ser negativa." % label)
        if not 0.05 <= self.min_gap <= 50:
            errors.append("A distância mínima do fio deve ficar entre 0,05 e 50 mm.")
        if self.units not in ("mm", "inches"):
            errors.append("A unidade deve ser mm ou inches.")
        if self.has_z and self.safe_z <= self.cut_z:
            errors.append("A altura segura deve ser maior que a altura de corte.")
        if errors:
            raise ValueError("\n".join(errors))

    def to_dict(self) -> Dict[str, Any]:
        """Converte para dicionário.

        Returns:
            dict: Valores das configurações.
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JobSettings":
        """Cria a partir de um dicionário, ignorando chaves desconhecidas.

        Args:
            data (dict): Valores; números podem vir como texto com vírgula.

        Returns:
            JobSettings: Configurações ainda não validadas.

        Raises:
            ValueError: Se um número não puder ser interpretado.
        """
        values: Dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in data or data[f.name] is None:
                continue
            value = data[f.name]
            if isinstance(f.default, bool):
                if not isinstance(value, bool):
                    raise ValueError("Valor inválido em %s: %r" % (f.name, value))
                values[f.name] = value
            elif isinstance(f.default, float):
                try:
                    values[f.name] = float(str(value).strip().replace(",", "."))
                except ValueError:
                    raise ValueError("Número inválido em %s: %r" % (f.name, value))
            else:
                values[f.name] = "inches" if value in ("in", "inch") else str(value)
        return cls(**values)


def data_dir() -> str:
    """Pasta de configurações e log do usuário, criada se necessário.

    Returns:
        str: Caminho da pasta.
    """
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        path = os.path.join(os.environ["APPDATA"], "JEtracing")
    else:
        path = os.path.join(os.path.expanduser("~"), ".jetracing")
    os.makedirs(path, exist_ok=True)
    return path


def load_settings(path: str) -> JobSettings:
    """Lê as configurações; usa o padrão se o arquivo faltar ou for inválido.

    Args:
        path (str): Caminho do JSON.

    Returns:
        JobSettings: Configurações válidas.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            settings = JobSettings.from_dict(json.load(handle))
        settings.validate()
        return settings
    except (OSError, ValueError, TypeError, AttributeError):
        return JobSettings()


def save_settings(settings: JobSettings, path: str) -> None:
    """Grava as configurações em JSON.

    Args:
        settings (JobSettings): Configurações.
        path (str): Caminho do JSON.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(settings.to_dict(), handle, indent=2)
