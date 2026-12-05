from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Airline,
    BaggageAllowance,
    BookingLink,
    CheapestDateResult,
    FlightOffer,
    FlightSegment,
    PriceHistory,
    SearchRun,
)
from app.providers.ignav.schemas import (
    NormalizedBookingLinksResponse,
    NormalizedCheapestDatesResponse,
    NormalizedFlightSegment,
    NormalizedRoundTripResponse,
)


def _ensure_airline(db: Session, code: str | None, name: str | None) -> str | None:
    if not code:
        return None
    norm_code = code.upper()[:3]
    existing = db.get(Airline, norm_code)
    if existing is None:
        db.add(Airline(iata_code=norm_code, name=name or norm_code))
        db.flush()
    return norm_code


def save_cheapest_dates_results(
    db: Session,
    run: SearchRun,
    response: NormalizedCheapestDatesResponse,
) -> list[CheapestDateResult]:
    """Guarda los resultados de Cheapest Dates y registra su historial (ESTIMATED)."""
    saved: list[CheapestDateResult] = []
    for item in response.items:
        row = CheapestDateResult(
            run_id=run.id,
            origin=item.origin,
            destination=item.destination,
            departure_date=item.departure_date,
            return_date=item.return_date,
            adults=item.adults,
            availability_status=item.availability_status,
            total_price=item.total_price,
            currency=item.currency,
            verification_status=item.verification_status.value,
            provider_price_status=item.provider_price_status,
            observed_at=item.observed_at,
            queried_at=item.queried_at,
            raw_payload=item.raw_payload,
        )
        db.add(row)
        db.flush()
        saved.append(row)

        if item.availability_status == "priced" and item.total_price is not None and item.currency:
            db.add(
                PriceHistory(
                    origin=item.origin,
                    destination=item.destination,
                    departure_date=item.departure_date,
                    return_date=item.return_date,
                    adults=item.adults,
                    price_type="ESTIMATED",
                    total_price=item.total_price,
                    price_per_adult=None,
                    currency=item.currency,
                    verification_status=item.verification_status.value,
                    source_cheapest_id=row.id,
                    observed_at=item.observed_at,
                    recorded_at=item.queried_at,
                )
            )

    db.commit()
    return saved


def _add_segments(
    db: Session,
    offer: FlightOffer,
    leg_type: str,
    segments: list[NormalizedFlightSegment],
) -> None:
    for idx, seg in enumerate(segments, start=1):
        airline_code = _ensure_airline(db, seg.marketing_carrier_code, seg.operating_carrier_name)
        db.add(
            FlightSegment(
                offer_id=offer.id,
                leg_type=leg_type,
                segment_order=idx,
                airline_code=airline_code,
                marketing_carrier_code=seg.marketing_carrier_code,
                flight_number=seg.flight_number,
                operating_carrier_name=seg.operating_carrier_name,
                departure_airport=seg.departure_airport,
                departure_time_local=seg.departure_time_local,
                departure_timezone=seg.departure_timezone,
                departure_time_utc=seg.departure_time_utc,
                arrival_airport=seg.arrival_airport,
                arrival_time_local=seg.arrival_time_local,
                arrival_timezone=seg.arrival_timezone,
                arrival_time_utc=seg.arrival_time_utc,
                duration_minutes=seg.duration_minutes,
                aircraft=seg.aircraft,
            )
        )


def save_round_trip_offers(
    db: Session,
    run: SearchRun,
    response: NormalizedRoundTripResponse,
    cheapest_date_result_id: int | None = None,
) -> list[FlightOffer]:
    """Guarda ofertas exactas, segmentos, equipaje (sin inferir datos faltantes) e historial."""
    saved: list[FlightOffer] = []
    for item in response.offers:
        offer = FlightOffer(
            run_id=run.id,
            cheapest_date_result_id=cheapest_date_result_id,
            ignav_id=item.ignav_id,
            origin=item.origin,
            destination=item.destination,
            departure_date=item.departure_date,
            return_date=item.return_date,
            adults=item.adults,
            total_price=item.total_price,
            price_per_adult=item.price_per_adult,
            currency=item.currency,
            is_total_group_price=True,
            taxes_status="UNKNOWN",
            verification_status=item.verification_status.value,
            provider_price_status=item.provider_price_status,
            cabin_class=item.cabin_class,
            has_mixed_carriers=item.has_mixed_carriers,
            outbound_carrier=item.outbound.carrier,
            outbound_duration_minutes=item.outbound.duration_minutes,
            outbound_stops=item.outbound.stops_count,
            inbound_carrier=item.return_leg.carrier,
            inbound_duration_minutes=item.return_leg.duration_minutes,
            inbound_stops=item.return_leg.stops_count,
            observed_at=item.observed_at,
            queried_at=item.queried_at,
            raw_payload=item.raw_payload,
        )
        db.add(offer)
        db.flush()
        saved.append(offer)

        _add_segments(db, offer, "OUTBOUND", item.outbound.segments)
        _add_segments(db, offer, "INBOUND", item.return_leg.segments)

        # Registrar las 3 categorías de equipaje sin inventar pesos ni dimensiones
        bag = item.baggage
        db.add_all(
            [
                BaggageAllowance(
                    offer_id=offer.id,
                    passenger_type="ADULT",
                    bag_type="PERSONAL_ITEM",
                    quantity=None,
                    max_weight_kg="UNKNOWN",
                    max_dimensions_cm="UNKNOWN",
                    inclusion_status=bag.personal_item_included,
                    source=bag.source,
                    verified_at=item.queried_at,
                ),
                BaggageAllowance(
                    offer_id=offer.id,
                    passenger_type="ADULT",
                    bag_type="CARRY_ON",
                    quantity=bag.carry_on_quantity,
                    max_weight_kg=bag.carry_on_max_weight_kg,
                    max_dimensions_cm=bag.carry_on_max_dimensions_cm,
                    inclusion_status="INCLUDED" if (bag.carry_on_quantity or 0) > 0 else "UNKNOWN",
                    source=bag.source,
                    verified_at=item.queried_at,
                ),
                BaggageAllowance(
                    offer_id=offer.id,
                    passenger_type="ADULT",
                    bag_type="CHECKED",
                    quantity=bag.checked_quantity,
                    max_weight_kg=bag.checked_max_weight_kg,
                    max_dimensions_cm=bag.checked_max_dimensions_cm,
                    inclusion_status="INCLUDED" if (bag.checked_quantity or 0) > 0 else "UNKNOWN",
                    source=bag.source,
                    verified_at=item.queried_at,
                ),
            ]
        )

        db.add(
            PriceHistory(
                origin=item.origin,
                destination=item.destination,
                departure_date=item.departure_date,
                return_date=item.return_date,
                adults=item.adults,
                price_type="VERIFIED" if item.verification_status.value == "VERIFIED" else "ESTIMATED",
                total_price=item.total_price,
                price_per_adult=item.price_per_adult,
                currency=item.currency,
                verification_status=item.verification_status.value,
                source_offer_id=offer.id,
                observed_at=item.observed_at,
                recorded_at=item.queried_at,
            )
        )

    db.commit()
    return saved


_EPHEMERAL_TRACKING_PARAMS = {
    "gclid",
    "gclsrc",
    "dclid",
    "fbclid",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_content",
    "utm_term",
}


def sanitize_booking_url(url: str) -> str:
    """
    Elimina parámetros de tracking publicitario efímeros (gclid, utm_*) en URLs
    directas de aerolíneas (ej. latamairlines.com) para evitar timeouts de sesión,
    manteniendo intactos los parámetros funcionales como dataFlight o redirectores.
    """
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if "sjv.io" in host or not parsed.query:
        return url
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in _EPHEMERAL_TRACKING_PARAMS
    ]
    new_query = urlencode(filtered_params)
    return urlunparse(parsed._replace(query=new_query))


def save_booking_links(
    db: Session,
    offer: FlightOffer,
    response: NormalizedBookingLinksResponse,
) -> list[BookingLink]:
    """Asocia los enlaces reales obtenidos a una oferta existente."""
    now = response.queried_at or datetime.now(UTC)
    existing_urls = set(
        db.scalars(select(BookingLink.url).where(BookingLink.offer_id == offer.id)).all()
    )
    saved: list[BookingLink] = []
    for item in response.links:
        clean_url = sanitize_booking_url(item.url)
        if clean_url in existing_urls:
            continue
        existing_urls.add(clean_url)
        link = BookingLink(
            offer_id=offer.id,
            provider_name=item.provider_name,
            provider_type=item.provider_type,
            fare_name=item.fare_name,
            url=clean_url,
            legs=item.legs,
            leg_indexes=item.leg_indexes,
            fetched_at=now,
        )
        db.add(link)
        saved.append(link)
    db.commit()
    return saved
