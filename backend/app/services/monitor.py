import asyncio
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Airport,
    CheapestDateResult,
    FlightOffer,
    PassengerConfiguration,
    SearchConfig,
    SearchRun,
)
from app.providers.ignav import IgnavClient, IgnavError
from app.services.candidates import select_validation_candidates
from app.services.persistence import (
    save_booking_links,
    save_cheapest_dates_results,
    save_round_trip_offers,
)
from app.services.recommendations import generate_recommendations_for_offer
from app.services.seed import ensure_initial_data

_monitor_lock = asyncio.Lock()


class MonitoringAlreadyRunningError(RuntimeError):
    """Se lanza si ya hay una ejecución de monitoreo en curso."""


async def run_full_monitoring(
    db: Session,
    client: IgnavClient,
    *,
    trigger_type: str = "MANUAL",
    max_booking_link_offers: int = 5,
) -> SearchRun:
    """
    Ejecuta el flujo completo de 5 etapas:
    1) Exploración (Cheapest Dates)
    2) Selección de candidatas
    3) Validación exacta (Round Trip Fares)
    4) Obtención selectiva de Booking Links
    5) Recomendaciones determinísticas
    """
    if _monitor_lock.locked():
        raise MonitoringAlreadyRunningError("Ya hay una ejecución de monitoreo en curso.")

    async with _monitor_lock:
        ensure_initial_data(db)
        active_run = db.scalar(
            select(SearchRun).where(SearchRun.status == "RUNNING").limit(1)
        )
        if active_run is not None:
            raise MonitoringAlreadyRunningError(
                f"La ejecución #{active_run.id} sigue marcada como RUNNING."
            )

        search_cfg = db.scalar(select(SearchConfig).limit(1))
        pax_cfg = db.scalar(select(PassengerConfiguration).limit(1))
        assert search_cfg is not None and pax_cfg is not None

        origins = list(
            db.scalars(
                select(Airport.iata_code).where(
                    Airport.role == "ORIGIN", Airport.is_active.is_(True)
                )
            ).all()
        )
        destinations = list(
            db.scalars(
                select(Airport.iata_code).where(
                    Airport.role == "DESTINATION", Airport.is_active.is_(True)
                )
            ).all()
        )

        stay_days = max(
            1,
            (search_cfg.preferred_return_start - search_cfg.preferred_departure_start).days,
        )

        run = SearchRun(run_type="FULL", trigger_type=trigger_type, status="RUNNING")
        db.add(run)
        db.commit()
        db.refresh(run)

        errors: list[str] = []
        cheapest_rows: list[CheapestDateResult] = []
        validated_offers: list[FlightOffer] = []
        links_fetched = 0
        recommendations_created = 0

        try:
            # Etapa 1: Exploración diaria (Cheapest Dates)
            for orig in origins:
                for dest in destinations:
                    try:
                        res = await client.search_cheapest_dates(
                            origin=orig,
                            destination=dest,
                            start_date=search_cfg.window_start_date,
                            end_date=search_cfg.window_end_date,
                            stay_days=stay_days,
                            adults=pax_cfg.adults,
                            market=search_cfg.market,
                        )
                        saved = save_cheapest_dates_results(db, run, res)
                        cheapest_rows.extend(saved)
                    except IgnavError as exc:
                        errors.append(f"discovery {orig}->{dest}: {exc}")

            # Etapa 2: Selección de candidatas
            candidates = select_validation_candidates(cheapest_rows, search_cfg)

            # Etapa 3: Validación exacta (Round Trip Fares)
            queried_combinations: set[tuple[str, str, object, object]] = set()
            for cand in candidates:
                c_row = cand.cheapest_result
                if c_row.return_date is None:
                    continue
                combo_key = (
                    c_row.origin,
                    c_row.destination,
                    c_row.departure_date,
                    c_row.return_date,
                )
                if combo_key in queried_combinations:
                    continue
                queried_combinations.add(combo_key)

                try:
                    rt_res = await client.search_round_trip_fares(
                        origin=c_row.origin,
                        destination=c_row.destination,
                        departure_date=c_row.departure_date,
                        return_date=c_row.return_date,
                        adults=pax_cfg.adults,
                        market=search_cfg.market,
                        carry_on_bags=1 if pax_cfg.require_carry_on else None,
                        checked_bags=1 if pax_cfg.require_checked_bag else None,
                    )
                    offers = save_round_trip_offers(
                        db, run, rt_res, cheapest_date_result_id=c_row.id
                    )
                    validated_offers.extend(offers)
                except IgnavError as exc:
                    errors.append(
                        f"validation {c_row.origin}->{c_row.destination} {c_row.departure_date}: {exc}"
                    )

            # Etapa 4: Obtención selectiva de Booking Links (solo mejores ofertas verificadas)
            verified_sorted = sorted(
                [o for o in validated_offers if o.verification_status == "VERIFIED"],
                key=lambda o: o.total_price,
            )
            prioritized_offers = verified_sorted[:max_booking_link_offers]
            for offer in prioritized_offers:
                try:
                    links_res = await client.get_fare_booking_links(offer.ignav_id)
                    saved_links = save_booking_links(db, offer, links_res)
                    links_fetched += len(saved_links)
                except IgnavError as exc:
                    errors.append(f"booking-links offer={offer.id}: {exc}")

            # Etapa 5: Recomendaciones determinísticas sobre las ofertas priorizadas
            for offer in prioritized_offers:
                recs = generate_recommendations_for_offer(db, offer, search_cfg)
                recommendations_created += len(recs)

            has_any_data = len(cheapest_rows) > 0 or len(validated_offers) > 0
            if errors and has_any_data:
                run.status = "PARTIAL"
            elif errors:
                run.status = "FAILED"
            else:
                run.status = "COMPLETED"

            run.summary = {
                "routes_configured": len(origins) * len(destinations),
                "cheapest_dates_saved": len(cheapest_rows),
                "candidates_selected": len(candidates),
                "offers_validated": len(validated_offers),
                "booking_links_saved": links_fetched,
                "recommendations_created": recommendations_created,
                "errors": errors,
            }
            if errors and not has_any_data:
                run.error_message = "; ".join(errors)

        except Exception as exc:
            run.status = "FAILED"
            run.error_message = str(exc)
            raise
        finally:
            run.finished_at = datetime.now(UTC)
            db.commit()
            db.refresh(run)

        return run
