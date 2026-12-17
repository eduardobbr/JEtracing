"""Planejamento do trajeto do fio a partir dos contornos."""

import math
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Tuple, Union

import numpy as np

from .chain import ChainPlanner
from .clearspace import crosses_itself, crowded_pairs, point_gaps
from .errors import BadCut, HomeBlocked, TooClose
from .finish import durations, finish_moves
from .geometry import Contour, bounds, distance, join_contours, point_in_polygon
from .nesting import Node, apply_kerf, build_tree
from .planner import HOME, Move, NoPath, Planner, part_boxes, violations
from .router import segments_of
from .settings import JobSettings
from .sheet import plan_cuts
from .tour import TourPlanner


@dataclass
class Plan:
    """Resultado do planejamento."""

    moves: List[Move]
    contours: List[Contour]
    warnings: List[str] = field(default_factory=list)
    stats: Dict[str, float] = field(default_factory=dict)


def prepare(contours: List[Contour], settings: JobSettings) -> List[Contour]:
    """Aplica escala e posicionamento na mesa.

    Args:
        contours (List[Contour]): Contornos do desenho.
        settings (JobSettings): Configurações.

    Returns:
        List[Contour]: Cópias transformadas.
    """
    box = bounds(contours)
    if box is None:
        return []
    s = settings.scale
    dx = settings.margin - box[0] * s if settings.move_to_origin else 0.0
    dy = settings.margin - box[1] * s if settings.move_to_origin else 0.0
    result = []
    for contour in contours:
        new = replace(
            contour, points=[(x * s + dx, y * s + dy) for x, y in contour.points]
        )
        for name in ("start_index", "exit_index"):
            idx = getattr(new, name)
            if idx is not None and not 0 <= idx < len(new.points):
                setattr(new, name, None)
        result.append(new)
    return result


def _mm(value: float) -> str:
    """Escreve uma medida com vírgula."""
    return ("%g" % value).replace(".", ",")


def _join_open(contours: List[Contour]) -> List[Contour]:
    """Une linhas soltas que se tocam pelas pontas, para um corte contínuo.

    Args:
        contours (List[Contour]): Contornos.

    Returns:
        List[Contour]: Os mesmos contornos, ou a lista com as linhas unidas.
    """
    opened = [c for c in contours if not c.closed]
    joined, _ = join_contours(opened)
    if len(joined) == len(opened):
        return contours  # Nada a unir: preserva a entrada escolhida.
    return [c for c in contours if c.closed] + joined


def _check_spacing(contours: List[Contour], gap: float) -> None:
    """Impede contornos que fariam o fio repassar no mesmo lugar.

    Args:
        contours (List[Contour]): Contornos que serão cortados.
        gap (float): Distância mínima.

    Raises:
        ValueError: Com a posição das peças.
    """
    pairs = crowded_pairs(contours, gap)
    if pairs:
        hint = ""
        if gap > JobSettings().min_gap:
            hint = (
                '\n\nA "Distância mínima" da aba Corte está em %s mm; o normal é %s. '
                "Diminuir esse valor também resolve, se as peças não se tocam."
                % (_mm(gap), _mm(JobSettings().min_gap))
            )
        raise TooClose(
            "%d par(es) de contornos se tocam ou estão a menos de %s mm um do outro; "
            "o fio passaria duas vezes no mesmo lugar e queimaria a peça.\n\n"
            "Afaste, una ou apague: %s.%s"
            % (len(pairs), _mm(gap), part_boxes([contours[i] for i in pairs[0]]), hint),
            [contours[i] for i in sorted({i for p in pairs for i in p})],
        )


def _sheet_cuts(contours: List[Contour], settings: JobSettings) -> Optional[Plan]:
    """Divide a placa, se o desenho tiver linhas abertas e houver uma placa.

    Args:
        contours (List[Contour]): Contornos posicionados.
        settings (JobSettings): Configurações.

    Returns:
        Optional[Plan]: Plano, ou None se não for esse o caso.

    Raises:
        ValueError: Se algum corte não puder ser feito.
    """
    opened = [c for c in contours if not c.closed]
    size = settings.block_width, settings.block_height
    if not opened or min(size) <= 0 or settings.has_z or settings.move_to_origin:
        return None
    if len(opened) < len(contours):
        raise BadCut(
            "O desenho mistura linhas que dividem a placa com peças fechadas. O fio "
            "cortaria uma por cima da outra.\n\nGere em dois programas: selecione as "
            "linhas, use o botão direito > Cortar só a seleção, salve o G-code, "
            "desfaça e repita com as peças.",
            opened,
        )
    x, y = settings.block_x, settings.block_y
    moves, notes = plan_cuts(opened, (x, y, x + size[0], y + size[1]), settings)
    moves = finish_moves(moves, opened, settings)
    crossed = sum(crosses_itself(c) for c in opened)
    if crossed:
        notes.append("%d corte(s) passam por cima deles mesmos." % crossed)
    plan = Plan(moves, opened, notes)
    plan.stats = _statistics(moves, opened, settings)
    _check_table(plan, settings)
    return plan


def _planners(
    settings: JobSettings, count: int, closed: bool
) -> List[List[Union[Planner, TourPlanner]]]:
    """Formas de planejar, em grupos; um grupo só é usado se o anterior falhar.

    Args:
        settings (JobSettings): Configurações.
        count (int): Quantas peças.
        closed (bool): Se todas são fechadas.

    Returns:
        list: Grupos; dentro de cada um, vale o trajeto mais rápido.
    """
    # Linhas abertas entram por uma ponta e saem pela outra, o que a árvore
    # não permite; nesta forma as peças são cortadas em sequência.
    in_order = [
        Planner(settings, reserve, tight)
        for reserve, tight in ((True, False), (False, False), (False, True))
    ]
    groups: List[List[Union[Planner, TourPlanner]]] = []
    if closed:
        first: List[Union[Planner, TourPlanner]] = [ChainPlanner(settings)]
        # Reason: com muitas peças a corrente sempre ganha; calcular a outra
        # forma dobraria a espera.
        if count > 30:
            groups.append(first)
            first = []
        first.append(TourPlanner(settings))
        if 2 < count <= 60:
            first.append(ChainPlanner(settings, 30.0))
        # Reason: com muitas peças a sequência é lenta e nunca ganha.
        if count <= 8:
            first.append(in_order.pop(0))
        groups.append(first)
        if count <= 60:
            groups.append([TourPlanner(settings, careful=True)])
    if count <= 40:
        groups += [[planner] for planner in in_order]
    return groups


def _plan_without_z(
    roots: List[Node], settings: JobSettings
) -> Tuple[Union[Planner, TourPlanner], List[Move]]:
    """Planeja com o fio sempre no plano e escolhe o trajeto mais rápido.

    Args:
        roots (List[Node]): Peças.
        settings (JobSettings): Configurações.

    Returns:
        tuple: Planejador usado e o trajeto pronto e conferido.

    Raises:
        ValueError: Se nenhum trajeto respeitar a distância mínima.
    """
    gap = settings.min_gap
    for node in roots:
        contour = node.contour
        lines = segments_of(contour.points, contour.closed)
        inside = contour.closed and point_in_polygon(HOME, contour.points)
        if inside or point_gaps(np.asarray([HOME]), lines).min() < 1.8 * gap:
            raise HomeBlocked(
                "Há uma peça em cima do X0 Y0, de onde o fio sai. Mova o desenho para "
                "dentro da mesa; 10 mm de folga bastam."
            )
    closed = all(n.contour.closed for n in roots)
    parts = [n.contour for n in roots]
    best, lowest = None, (True, math.inf)
    for group in _planners(settings, len(roots), closed):
        for planner in group:
            try:
                planner.run(roots)
            except NoPath:
                continue
            # Reason: conferência independente; trajeto ruim nunca vira G-code.
            if violations(planner.moves, gap):
                continue
            moves = finish_moves(planner.moves, parts, settings)
            stats = _statistics(moves, parts, settings)
            # Reason: economia nenhuma compensa bater no fim de curso.
            cost = (_leaves_table(stats, settings), stats["seconds"])
            if cost < lowest:
                best, lowest = (planner, moves), cost
        if best:
            return best
    raise ValueError(
        "O fio não tem por onde passar entre as peças sem repassar ou atravessar "
        "alguma.\n\nAfaste as peças no desenho, deixando um vão de pelo menos %s mm "
        'entre elas. Não aumente a "Distância mínima" da aba Corte (agora em %s mm): '
        "isso exige ainda mais espaço.\n\nSe houver várias linhas abertas, corte-as em "
        "programas separados." % (_mm(4 * gap), _mm(gap))
    )


def plan_job(contours: List[Contour], settings: JobSettings) -> Plan:
    """Gera o trajeto completo.

    Args:
        contours (List[Contour]): Contornos do desenho.
        settings (JobSettings): Configurações.

    Returns:
        Plan: Movimentos, avisos e estatísticas.

    Raises:
        ValueError: Se não houver o que cortar, a configuração for inválida ou
            não existir trajeto que preserve as peças.
    """
    settings.validate()
    ready = prepare(contours, settings)
    ready, warnings = apply_kerf(ready, settings.kerf)
    if not ready:
        raise ValueError("O desenho não tem nenhum contorno para cortar.")
    ready = _join_open(ready)
    divided = _sheet_cuts(ready, settings)
    if divided:
        divided.warnings = warnings + divided.warnings
        return divided
    roots = build_tree(ready)
    cutting = ready if settings.has_z else [n.contour for n in roots]
    _check_spacing(cutting, settings.min_gap)
    skipped = len(ready) - len(cutting)
    if skipped:
        warnings.append(
            "%d contorno(s) dentro de peças NÃO serão cortados: sem recuo, o fio teria "
            "de atravessar a peça. Se o contorno de fora é só o bloco, apague-o."
            % skipped
        )
    crossed = sum(crosses_itself(c) for c in cutting)
    if crossed:
        warnings.append(
            "%d contorno(s) passam por cima deles mesmos e podem queimar nesse ponto. "
            "Corrija o desenho." % crossed
        )
    if any(c.closed and c.exit_index not in (None, c.start_index) for c in cutting):
        warnings.append(
            "A saída escolhida foi ignorada: ela faria o fio repassar no contorno. "
            "A saída fica no ponto de entrada."
        )
    if settings.has_z:
        planner = Planner(settings)
        planner.prepare_z(ready)
        planner.run_with_z(roots)
        planner.moves.append(Move("rapid", *HOME))
        moves = finish_moves(planner.moves, cutting, settings)
    else:
        planner, moves = _plan_without_z(roots, settings)
    if planner.changed_entries:
        warnings.append(
            "Em %d peça(s) não havia espaço livre na entrada escolhida; foi usado "
            "outro ponto." % planner.changed_entries
        )
    if settings.travel_feed > settings.feed_rate and not settings.has_z:
        if min(settings.block_width, settings.block_height) <= 0:
            warnings.append(
                "O deslocamento vai na velocidade de corte: sem a placa, não dá para "
                'saber onde o fio está fora do isopor. Informe em "Placa de isopor...".'
            )
    plan = Plan(moves, ready, warnings)
    plan.stats = _statistics(plan.moves, cutting, settings)
    _check_table(plan, settings)
    return plan


def _statistics(
    moves: List[Move], contours: List[Contour], settings: JobSettings
) -> Dict[str, float]:
    """Calcula comprimentos, tempo estimado e dimensões.

    Args:
        moves (List[Move]): Movimentos.
        contours (List[Contour]): Contornos posicionados.
        settings (JobSettings): Configurações.

    Returns:
        dict: Estatísticas em mm e segundos.
    """
    cut = travel = 0.0
    position = HOME
    for move in moves:
        size = distance(position, (move.x, move.y))
        if move.kind in ("cut", "lead", "tab"):
            cut += size
        else:
            travel += size
        position = (move.x, move.y)
    box = bounds(contours) or (0.0, 0.0, 0.0, 0.0)
    seconds = sum(durations(moves, settings))
    if settings.wire_control:
        seconds += settings.warmup_seconds
    xs = [m.x for m in moves] + [0.0]
    ys = [m.y for m in moves] + [0.0]
    return {
        "cut_length": cut,
        "travel_length": travel,
        "seconds": seconds,
        "width": box[2] - box[0],
        "height": box[3] - box[1],
        "min_x": min(xs),
        "min_y": min(ys),
        "max_x": max(xs),
        "max_y": max(ys),
    }


def _leaves_table(stats: Dict[str, float], settings: JobSettings) -> bool:
    """Informa se o trajeto sai da mesa ou usa coordenadas negativas."""
    width, height = settings.table_width, settings.table_height
    return (
        min(stats["min_x"], stats["min_y"]) < -1e-6
        or 0 < width < stats["max_x"]
        or 0 < height < stats["max_y"]
    )


def _check_table(plan: Plan, settings: JobSettings) -> None:
    """Avisa se o trajeto sai da área útil.

    Args:
        plan (Plan): Plano a verificar (recebe os avisos).
        settings (JobSettings): Configurações.
    """
    s = plan.stats
    if s["min_x"] < -1e-6 or s["min_y"] < -1e-6:
        plan.warnings.append("O trajeto usa coordenadas negativas.")
    if (settings.table_width and s["max_x"] > settings.table_width) or (
        settings.table_height and s["max_y"] > settings.table_height
    ):
        plan.warnings.append(
            "O trajeto (%.0f x %.0f mm) é maior que a mesa configurada."
            % (s["max_x"], s["max_y"])
        )
