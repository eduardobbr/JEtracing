"""Pós-processador Mach3: transforma o plano em G-code."""

import unicodedata
from typing import List

from .finish import speed_of
from .settings import JobSettings
from .toolpath import Plan

MM_PER_INCH = 25.4


def _comment(text: str) -> str:
    """Formata um comentário aceito pelo Mach3.

    Args:
        text (str): Texto livre.

    Returns:
        str: Comentário ASCII entre parênteses, sem parênteses internos.
    """
    ascii_text = (
        unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    )
    cleaned = "".join(c for c in ascii_text if c.isprintable() and c not in "()")
    return "(%s)" % cleaned


def generate_gcode(plan: Plan, settings: JobSettings, title: str = "") -> str:
    """Gera o programa para o Mach3.

    Reason: curvas saem como segmentos G1 curtos, e não G2/G3, para que o
    resultado não dependa da opção "IJ Mode" configurada em cada máquina.

    Args:
        plan (Plan): Trajeto planejado.
        settings (JobSettings): Configurações.
        title (str): Nome do desenho, usado só em comentário.

    Returns:
        str: Programa completo.
    """
    factor = 1.0 / MM_PER_INCH if settings.units == "inches" else 1.0
    digits = 4 if settings.units == "inches" else 3

    def num(value: float, places: int = digits) -> str:
        text = "%.*f" % (places, value)
        return text[1:] if float(text) == 0 and text.startswith("-") else text

    def z_word(value: float) -> str:
        return "Z" + num(value * factor)

    stats = plan.stats
    lines: List[str] = [
        _comment("JEtracing - JE Molduras - Mach3 - fio quente"),
        _comment("Desenho: %s" % (title or "sem nome")),
        _comment("Peca: %.1f x %.1f mm" % (stats["width"], stats["height"])),
        _comment("Zere X e Y com o fio fora do bloco"),
        "G20" if settings.units == "inches" else "G21",
        "G17 G40 G49 G80 G90 G94",
        "G61" if settings.exact_stop else "G64",
    ]
    if settings.has_z:
        lines.append("G0 " + z_word(settings.safe_z))
    second = 1000 if settings.dwell_in_ms else 1
    if settings.wire_control:
        power = " S%g" % settings.wire_power if settings.wire_power > 0 else ""
        lines.append("M3" + power)
        if settings.warmup_seconds > 0:
            lines.append("G4 P%g" % (settings.warmup_seconds * second))

    lowered = False
    last_feed = ""
    last_xy = ""
    for move in plan.moves:
        xy = "X%s Y%s" % (num(move.x * factor), num(move.y * factor))
        if move.kind == "rapid":
            if lowered:
                lines.append("G0 " + z_word(settings.safe_z))
                lowered = False
            if xy != last_xy:
                lines.append("G0 " + xy)
            last_xy = xy
            continue
        if settings.has_z and not lowered:
            last_feed = "F" + num(settings.plunge_feed * factor)
            lines.append("G1 %s %s" % (z_word(settings.cut_z), last_feed))
            lowered = True
        if xy == last_xy:
            continue
        feed = "F" + num(speed_of(move, settings) * factor)
        lines.append("G1 " + xy + ("" if feed == last_feed else " " + feed))
        last_feed, last_xy = feed, xy
        if move.pause > 0:
            lines.append("G4 P%g" % (move.pause * second))
    if lowered:
        lines.append("G0 " + z_word(settings.safe_z))
    if settings.wire_control:
        lines.append("M5")
    lines.append("M30")
    return "\n".join(lines) + "\n"


def save_gcode(gcode: str, path: str) -> None:
    """Grava o programa em ASCII com quebras de linha do Windows.

    Args:
        gcode (str): Programa.
        path (str): Arquivo de destino.
    """
    with open(path, "w", encoding="ascii", errors="replace", newline="\r\n") as out:
        out.write(gcode)
