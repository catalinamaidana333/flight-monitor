from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models import (
    BaggageAllowance,
    BookingLink,
    FlightOffer,
    PriceHistory,
    Recommendation,
    SearchConfig,
)


def generate_recommendations_for_offer(
    db: Session,
    offer: FlightOffer,
    config: SearchConfig,
) -> list[Recommendation]:
    """
    Genera recomendaciones determinísticas para una oferta de Round Trip Fares.
    Nunca recomienda comprar basándose en Cheapest Dates.
    """
    created: list[Recommendation] = []
    budget = config.budget_total_usd

    if offer.verification_status != "VERIFIED":
        rec = Recommendation(
            offer_id=offer.id,
            code="UNVERIFIED_OFFER",
            title="Tarifa pendiente de verificación",
            message=(
                f"{offer.origin}->{offer.destination} ({offer.departure_date} al {offer.return_date}) "
                f"figura como {offer.verification_status} por {offer.total_price} {offer.currency}. "
                "No se recomienda comprar sin verificación exacta."
            ),
            action="WAIT",
        )
        db.add(rec)
        created.append(rec)
        db.commit()
        return created

    # 1. Evaluación contra el presupuesto
    near_limit = budget * Decimal("1.15")
    if offer.total_price <= budget:
        action = "BUY_CHECK"
        code = "WITHIN_BUDGET"
        title = f"Dentro del presupuesto ({offer.total_price} {offer.currency})"
        msg = (
            f"Oferta verificada para {offer.adults} adultos en {offer.origin}->{offer.destination} "
            f"por {offer.total_price} {offer.currency} (objetivo: {budget} USD)."
        )
    elif offer.total_price <= near_limit:
        action = "MONITOR"
        code = "NEAR_BUDGET"
        title = f"Cerca del presupuesto ({offer.total_price} {offer.currency})"
        msg = (
            f"Oferta verificada un poco por encima del objetivo ({budget} USD): "
            f"{offer.total_price} {offer.currency}."
        )
    else:
        action = "WAIT"
        code = "OVER_BUDGET"
        title = f"Fuera del presupuesto ({offer.total_price} {offer.currency})"
        msg = (
            f"El precio verificado ({offer.total_price} {offer.currency}) supera el presupuesto "
            f"de {budget} USD para {offer.adults} adultos."
        )

    rec_budget = Recommendation(
        offer_id=offer.id,
        code=code,
        title=title,
        message=msg,
        action=action,
    )
    db.add(rec_budget)
    created.append(rec_budget)

    # 2. Comparación histórica con la última tarifa VERIFIED previa en la misma ruta
    prev_history = db.scalar(
        select(PriceHistory)
        .where(
            PriceHistory.origin == offer.origin,
            PriceHistory.destination == offer.destination,
            PriceHistory.price_type == "VERIFIED",
            (
                PriceHistory.source_offer_id.is_(None)
                | (PriceHistory.source_offer_id != offer.id)
            ),
        )
        .order_by(desc(PriceHistory.recorded_at))
        .limit(1)
    )
    if prev_history is not None and prev_history.currency == offer.currency:
        diff = offer.total_price - prev_history.total_price
        if diff <= Decimal("-40.00"):
            rec_drop = Recommendation(
                offer_id=offer.id,
                code="PRICE_DROP",
                title=f"Bajó {abs(diff)} {offer.currency} respecto de la consulta previa",
                message=(
                    f"Antes: {prev_history.total_price} {prev_history.currency} -> "
                    f"Ahora: {offer.total_price} {offer.currency}."
                ),
                action=action,
            )
            db.add(rec_drop)
            created.append(rec_drop)
        elif diff >= Decimal("40.00"):
            rec_up = Recommendation(
                offer_id=offer.id,
                code="PRICE_INCREASE",
                title=f"Subió {diff} {offer.currency} respecto de la consulta previa",
                message=(
                    f"Antes: {prev_history.total_price} {prev_history.currency} -> "
                    f"Ahora: {offer.total_price} {offer.currency}."
                ),
                action="WAIT",
            )
            db.add(rec_up)
            created.append(rec_up)

    # 3. Verificación explícita de equipaje desconocido
    baggage_rows = db.scalars(
        select(BaggageAllowance).where(BaggageAllowance.offer_id == offer.id)
    ).all()
    has_unknown_baggage = any(
        b.bag_type in ("PERSONAL_ITEM", "CARRY_ON")
        and (b.max_weight_kg == "UNKNOWN" or b.max_dimensions_cm == "UNKNOWN")
        for b in baggage_rows
    )
    if has_unknown_baggage or not baggage_rows:
        rec_bag = Recommendation(
            offer_id=offer.id,
            code="BAGGAGE_UNVERIFIED",
            title="Falta verificar peso y medidas del equipaje",
            message=(
                "Ignav no informa kg ni dimensiones en cm para artículo personal / cabina. "
                "Confirmar en la aerolínea antes de comprar."
            ),
            action="MONITOR" if action == "BUY_CHECK" else action,
        )
        db.add(rec_bag)
        created.append(rec_bag)

    # 4. Verificación de enlaces de reserva
    has_links = (
        db.scalar(select(BookingLink.id).where(BookingLink.offer_id == offer.id).limit(1))
        is not None
    )
    if not has_links:
        rec_link = Recommendation(
            offer_id=offer.id,
            code="INCOMPLETE_OFFER",
            title="Sin enlace de reserva disponible",
            message="No se obtuvieron enlaces de reserva desde Fares Booking Links para esta oferta.",
            action="MONITOR",
        )
        db.add(rec_link)
        created.append(rec_link)

    db.commit()
    return created
