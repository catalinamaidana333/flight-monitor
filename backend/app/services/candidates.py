from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.models import CheapestDateResult, SearchConfig


@dataclass
class SelectedCandidate:
    cheapest_result: CheapestDateResult
    score: float
    within_budget: bool
    reason: str


def _date_distance_days(target: date, start: date, end: date) -> int:
    if start <= target <= end:
        return 0
    if target < start:
        return (start - target).days
    return (target - end).days


def select_validation_candidates(
    results: list[CheapestDateResult],
    config: SearchConfig,
) -> list[SelectedCandidate]:
    """
    Selecciona hasta `config.max_exact_validations` combinaciones candidatas
    equilibrando precio, cercanía a fechas preferidas y diversidad de rutas.
    """
    limit = max(1, config.max_exact_validations)
    budget = config.budget_total_usd

    # Filtrar solo resultados con precio y fecha de regreso válida, evitando duplicados de ruta+fechas
    seen_keys: set[tuple[str, str, date, date]] = set()
    scored_by_route: dict[tuple[str, str], list[SelectedCandidate]] = defaultdict(list)

    for item in results:
        if (
            item.availability_status != "priced"
            or item.total_price is None
            or item.return_date is None
        ):
            continue

        # Regla estricta: ida y vuelta dentro de la ventana y estadía dentro de [min_stay_days, max_stay_days]
        if item.departure_date < config.window_start_date or item.return_date > config.window_end_date:
            continue
        stay_days = (item.return_date - item.departure_date).days
        if stay_days < config.min_stay_days or stay_days > config.max_stay_days:
            continue

        key = (item.origin, item.destination, item.departure_date, item.return_date)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        within_budget = item.total_price <= budget
        dep_dist = _date_distance_days(
            item.departure_date,
            config.preferred_departure_start,
            config.preferred_departure_end,
        )
        ret_dist = _date_distance_days(
            item.return_date,
            config.preferred_return_start,
            config.preferred_return_end,
        )

        # Menor puntaje = mejor candidata.
        # Priorizamos precio respecto al presupuesto + cercanía a fechas preferidas.
        price_ratio = float(item.total_price / budget) if budget > Decimal("0") else float(item.total_price)
        date_penalty = (dep_dist + ret_dist) * 0.03
        budget_bonus = -0.25 if within_budget else 0.0
        score = price_ratio + date_penalty + budget_bonus

        reason = (
            "Estimación dentro del presupuesto"
            if within_budget
            else "Referencia de mercado (fuera de presupuesto)"
        )
        scored_by_route[(item.origin, item.destination)].append(
            SelectedCandidate(
                cheapest_result=item,
                score=score,
                within_budget=within_budget,
                reason=reason,
            )
        )

    for route_list in scored_by_route.values():
        route_list.sort(key=lambda c: c.score)

    # Selección round-robin por ruta para evitar que una sola ruta monopolice las consultas
    selected: list[SelectedCandidate] = []
    routes = sorted(
        scored_by_route.keys(),
        key=lambda r: scored_by_route[r][0].score,
    )
    idx = 0
    while len(selected) < limit:
        added_in_round = False
        for route in routes:
            if len(selected) >= limit:
                break
            route_items = scored_by_route[route]
            if idx < len(route_items):
                selected.append(route_items[idx])
                added_in_round = True
        if not added_in_round:
            break
        idx += 1

    return selected
