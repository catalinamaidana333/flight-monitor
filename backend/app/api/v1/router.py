from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import get_db
from app.models import (
    Airport,
    CheapestDateResult,
    FlightOffer,
    PassengerConfiguration,
    PriceHistory,
    Recommendation,
    SearchConfig,
    SearchRun,
)
from app.providers.ignav import IgnavClient, IgnavError
from app.notifications.telegram import TelegramNotifier
from app.schemas.api import (
    AirportOut,
    FullConfigResponse,
    FullConfigUpdateRequest,
    HealthResponse,
    OfferDetailOut,
    OfferSummaryOut,
    PassengerConfigOut,
    PriceHistoryOut,
    RecommendationOut,
    SearchConfigOut,
    SearchRunOut,
)
from app.services.monitor import (
    MonitoringAlreadyRunningError,
    build_discovery_windows,
    run_full_monitoring,
)
from app.services.persistence import (
    save_booking_links,
    save_cheapest_dates_results,
    save_round_trip_offers,
)
from app.services.seed import ensure_initial_data
from app.scheduler.runner import get_scheduler_status, reschedule_monitor_job

router = APIRouter(prefix="/api/v1")


def get_ignav_client() -> IgnavClient:
    return IgnavClient()


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        ignav_configured=bool(settings.ignav_api_key.strip()),
    )


@router.get("/config", response_model=FullConfigResponse, tags=["config"])
def get_config(db: Session = Depends(get_db)) -> FullConfigResponse:
    ensure_initial_data(db)
    search_cfg = db.scalar(select(SearchConfig).limit(1))
    pax_cfg = db.scalar(select(PassengerConfiguration).limit(1))
    airports = db.scalars(select(Airport).order_by(Airport.role.desc(), Airport.iata_code)).all()
    assert search_cfg is not None and pax_cfg is not None
    return FullConfigResponse(
        search_config=SearchConfigOut.model_validate(search_cfg),
        passenger_config=PassengerConfigOut.model_validate(pax_cfg),
        airports=[AirportOut.model_validate(a) for a in airports],
    )


@router.put("/config", response_model=FullConfigResponse, tags=["config"])
def update_config(
    payload: FullConfigUpdateRequest,
    db: Session = Depends(get_db),
) -> FullConfigResponse:
    ensure_initial_data(db)
    search_cfg = db.scalar(select(SearchConfig).limit(1))
    pax_cfg = db.scalar(select(PassengerConfiguration).limit(1))
    assert search_cfg is not None and pax_cfg is not None

    if payload.search_config is not None:
        for key, value in payload.search_config.model_dump(exclude_unset=True).items():
            setattr(search_cfg, key, value)

    if payload.passenger_config is not None:
        for key, value in payload.passenger_config.model_dump(exclude_unset=True).items():
            setattr(pax_cfg, key, value)

    if payload.airports is not None:
        for toggle in payload.airports:
            airport = db.get(Airport, toggle.iata_code.upper())
            if airport is not None:
                airport.is_active = toggle.is_active

    db.commit()
    reschedule_monitor_job(
        enabled=search_cfg.scheduler_enabled,
        hour=search_cfg.schedule_hour,
        minute=search_cfg.schedule_minute,
        tz_name=search_cfg.timezone,
    )
    return get_config(db)


@router.post("/search/run-full", response_model=SearchRunOut, tags=["search"])
async def trigger_full_monitoring(
    db: Session = Depends(get_db),
    client: IgnavClient = Depends(get_ignav_client),
) -> SearchRunOut:
    """Ejecuta manualmente el flujo completo de 5 etapas."""
    try:
        run = await run_full_monitoring(db, client, trigger_type="MANUAL")
    except MonitoringAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return SearchRunOut.model_validate(run)


@router.get("/scheduler/status", tags=["system"])
def scheduler_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    ensure_initial_data(db)
    cfg = db.scalar(select(SearchConfig).limit(1))
    status = get_scheduler_status()
    return {
        **status,
        "scheduler_enabled": cfg.scheduler_enabled if cfg else False,
        "schedule_hour": cfg.schedule_hour if cfg else 9,
        "schedule_minute": cfg.schedule_minute if cfg else 0,
        "timezone": cfg.timezone if cfg else "America/Argentina/Cordoba",
    }


@router.post("/notifications/test", tags=["notifications"])
async def test_telegram_notification() -> dict[str, Any]:
    """Envía un mensaje de prueba al chat/grupo de Telegram configurado en .env."""
    notifier = TelegramNotifier()
    if not notifier.is_configured:
        raise HTTPException(
            status_code=400,
            detail="Falta configurar TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en .env.",
        )
    try:
        await notifier.send_message(
            "Flight Monitor conectado correctamente a este grupo de Telegram."
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"sent": True}


class DiscoveryTriggerRequest(BaseModel):
    origin: str | None = None
    destination: str | None = None
    stay_days: int | None = None


@router.post("/search/discovery", response_model=SearchRunOut, tags=["search"])
async def trigger_discovery(
    payload: DiscoveryTriggerRequest | None = None,
    db: Session = Depends(get_db),
    client: IgnavClient = Depends(get_ignav_client),
) -> SearchRunOut:
    ensure_initial_data(db)
    search_cfg = db.scalar(select(SearchConfig).limit(1))
    pax_cfg = db.scalar(select(PassengerConfiguration).limit(1))
    assert search_cfg is not None and pax_cfg is not None

    origins = (
        [payload.origin.upper()]
        if payload and payload.origin
        else list(
            db.scalars(
                select(Airport.iata_code).where(Airport.role == "ORIGIN", Airport.is_active.is_(True))
            ).all()
        )
    )
    destinations = (
        [payload.destination.upper()]
        if payload and payload.destination
        else list(
            db.scalars(
                select(Airport.iata_code).where(
                    Airport.role == "DESTINATION", Airport.is_active.is_(True)
                )
            ).all()
        )
    )
    if payload and payload.stay_days is not None:
        discovery_windows = build_discovery_windows(
            search_cfg.window_start_date,
            search_cfg.window_end_date,
            payload.stay_days,
            payload.stay_days,
        )
    else:
        discovery_windows = build_discovery_windows(
            search_cfg.window_start_date,
            search_cfg.window_end_date,
            search_cfg.min_stay_days,
            search_cfg.max_stay_days,
        )

    run = SearchRun(run_type="DISCOVERY", trigger_type="MANUAL", status="RUNNING")
    db.add(run)
    db.commit()
    db.refresh(run)

    total_items = 0
    errors: list[str] = []
    for orig in origins:
        for dest in destinations:
            for start_d, end_d, stay_days in discovery_windows:
                try:
                    res = await client.search_cheapest_dates(
                        origin=orig,
                        destination=dest,
                        start_date=start_d,
                        end_date=end_d,
                        stay_days=stay_days,
                        adults=pax_cfg.adults,
                        market=search_cfg.market,
                    )
                    res.items = [
                        it
                        for it in res.items
                        if search_cfg.window_start_date <= it.departure_date
                        and (it.return_date is None or it.return_date <= search_cfg.window_end_date)
                    ]
                    saved = save_cheapest_dates_results(db, run, res)
                    total_items += len(saved)
                except IgnavError as exc:
                    errors.append(f"{orig}->{dest} ({stay_days}d): {exc}")

    run.finished_at = datetime.now(UTC)
    run.status = "PARTIAL" if errors and total_items > 0 else ("FAILED" if errors else "COMPLETED")
    run.summary = {"routes_queried": len(origins) * len(destinations), "dates_saved": total_items, "errors": errors}
    if errors and total_items == 0:
        run.error_message = "; ".join(errors)
    db.commit()
    db.refresh(run)
    return SearchRunOut.model_validate(run)


class ValidationTriggerRequest(BaseModel):
    origin: str
    destination: str
    departure_date: date
    return_date: date
    cheapest_date_result_id: int | None = None


@router.post("/search/validation", response_model=SearchRunOut, tags=["search"])
async def trigger_validation(
    payload: ValidationTriggerRequest,
    db: Session = Depends(get_db),
    client: IgnavClient = Depends(get_ignav_client),
) -> SearchRunOut:
    ensure_initial_data(db)
    search_cfg = db.scalar(select(SearchConfig).limit(1))
    pax_cfg = db.scalar(select(PassengerConfiguration).limit(1))
    assert search_cfg is not None and pax_cfg is not None

    run = SearchRun(run_type="VALIDATION", trigger_type="MANUAL", status="RUNNING")
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        res = await client.search_round_trip_fares(
            origin=payload.origin.upper(),
            destination=payload.destination.upper(),
            departure_date=payload.departure_date,
            return_date=payload.return_date,
            adults=pax_cfg.adults,
            market=search_cfg.market,
            carry_on_bags=1 if pax_cfg.require_carry_on else None,
            checked_bags=1 if pax_cfg.require_checked_bag else None,
        )
        saved = save_round_trip_offers(
            db, run, res, cheapest_date_result_id=payload.cheapest_date_result_id
        )
        run.status = "COMPLETED"
        run.summary = {"offers_saved": len(saved)}
    except IgnavError as exc:
        run.status = "FAILED"
        run.error_message = str(exc)
    finally:
        run.finished_at = datetime.now(UTC)
        db.commit()
        db.refresh(run)

    return SearchRunOut.model_validate(run)


class BookingLinksTriggerRequest(BaseModel):
    offer_id: int


@router.post("/search/booking-links", tags=["search"])
async def trigger_booking_links(
    payload: BookingLinksTriggerRequest,
    db: Session = Depends(get_db),
    client: IgnavClient = Depends(get_ignav_client),
) -> dict[str, Any]:
    offer = db.get(FlightOffer, payload.offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Oferta no encontrada.")

    try:
        res = await client.get_fare_booking_links(offer.ignav_id)
    except IgnavError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    saved = save_booking_links(db, offer, res)
    return {
        "offer_id": offer.id,
        "found": res.found,
        "links_added": len(saved),
        "total_links": len(res.links),
    }


@router.get("/search/runs", response_model=list[SearchRunOut], tags=["search"])
def list_search_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[SearchRunOut]:
    runs = db.scalars(select(SearchRun).order_by(desc(SearchRun.started_at)).limit(limit)).all()
    return [SearchRunOut.model_validate(r) for r in runs]


@router.get("/offers", response_model=list[OfferSummaryOut], tags=["offers"])
def list_offers(
    origin: str | None = None,
    destination: str | None = None,
    departure_date: date | None = None,
    return_date: date | None = None,
    max_price: Decimal | None = None,
    airline: str | None = None,
    verification_status: str | None = None,
    diversify_dates: bool = True,
    max_per_date: int = Query(default=3, ge=1, le=20),
    respect_config_window: bool = True,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[OfferSummaryOut]:
    ensure_initial_data(db)
    search_cfg = db.scalar(select(SearchConfig).limit(1))

    stmt = (
        select(FlightOffer)
        .options(
            selectinload(FlightOffer.baggage_allowances),
            selectinload(FlightOffer.booking_links),
        )
        .order_by(FlightOffer.total_price.asc(), desc(FlightOffer.queried_at))
    )
    if respect_config_window and search_cfg is not None:
        stmt = stmt.where(
            FlightOffer.departure_date >= search_cfg.window_start_date,
            FlightOffer.return_date <= search_cfg.window_end_date,
        )
    if origin:
        stmt = stmt.where(FlightOffer.origin == origin.upper())
    if destination:
        stmt = stmt.where(FlightOffer.destination == destination.upper())
    if departure_date:
        stmt = stmt.where(FlightOffer.departure_date == departure_date)
    if return_date:
        stmt = stmt.where(FlightOffer.return_date == return_date)
    if max_price is not None:
        stmt = stmt.where(FlightOffer.total_price <= max_price)
    if verification_status:
        stmt = stmt.where(FlightOffer.verification_status == verification_status.upper())
    if airline:
        pattern = f"%{airline}%"
        stmt = stmt.where(
            FlightOffer.outbound_carrier.ilike(pattern)
            | FlightOffer.inbound_carrier.ilike(pattern)
        )

    raw_offers = db.scalars(stmt.limit(500 if diversify_dates else limit)).all()

    if respect_config_window and search_cfg is not None:
        raw_offers = [
            o
            for o in raw_offers
            if search_cfg.min_stay_days <= (o.return_date - o.departure_date).days <= search_cfg.max_stay_days
        ]

    if not diversify_dates:
        return [OfferSummaryOut.model_validate(o) for o in raw_offers[:limit]]

    # Diversificar por combinación (origen, destino, ida, vuelta) para evitar resultados repetidos de un único par de fechas
    counts_by_date: dict[tuple[str, str, date, date], int] = {}
    selected: list[FlightOffer] = []
    for offer in raw_offers:
        key = (offer.origin, offer.destination, offer.departure_date, offer.return_date)
        current_count = counts_by_date.get(key, 0)
        if current_count < max_per_date:
            counts_by_date[key] = current_count + 1
            selected.append(offer)
            if len(selected) >= limit:
                break

    return [OfferSummaryOut.model_validate(o) for o in selected]


@router.get("/offers/{offer_id}", response_model=OfferDetailOut, tags=["offers"])
def get_offer_detail(offer_id: int, db: Session = Depends(get_db)) -> OfferDetailOut:
    stmt = (
        select(FlightOffer)
        .where(FlightOffer.id == offer_id)
        .options(
            selectinload(FlightOffer.segments),
            selectinload(FlightOffer.baggage_allowances),
            selectinload(FlightOffer.booking_links),
        )
    )
    offer = db.scalar(stmt)
    if offer is None:
        raise HTTPException(status_code=404, detail="Oferta no encontrada.")
    return OfferDetailOut.model_validate(offer)


@router.get("/prices/history", response_model=list[PriceHistoryOut], tags=["prices"])
def get_price_history(
    origin: str | None = None,
    destination: str | None = None,
    price_type: str | None = None,
    departure_date: date | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[PriceHistoryOut]:
    stmt = select(PriceHistory).order_by(PriceHistory.recorded_at.asc()).limit(limit)
    if origin:
        stmt = stmt.where(PriceHistory.origin == origin.upper())
    if destination:
        stmt = stmt.where(PriceHistory.destination == destination.upper())
    if price_type:
        stmt = stmt.where(PriceHistory.price_type == price_type.upper())
    if departure_date:
        stmt = stmt.where(PriceHistory.departure_date == departure_date)
    rows = db.scalars(stmt).all()
    return [PriceHistoryOut.model_validate(r) for r in rows]


@router.get("/recommendations", response_model=list[RecommendationOut], tags=["recommendations"])
def list_recommendations(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[RecommendationOut]:
    rows = db.scalars(
        select(Recommendation).order_by(desc(Recommendation.created_at)).limit(limit)
    ).all()
    return [RecommendationOut.model_validate(r) for r in rows]


@router.get("/reports/daily", tags=["reports"])
def get_daily_report(db: Session = Depends(get_db)) -> dict[str, Any]:
    ensure_initial_data(db)
    search_cfg = db.scalar(select(SearchConfig).limit(1))
    assert search_cfg is not None

    last_run = db.scalar(select(SearchRun).order_by(desc(SearchRun.started_at)).limit(1))
    best_estimated = db.scalar(
        select(func.min(CheapestDateResult.total_price)).where(
            CheapestDateResult.availability_status == "priced"
        )
    )
    best_verified = db.scalar(
        select(func.min(FlightOffer.total_price)).where(
            FlightOffer.verification_status == "VERIFIED"
        )
    )
    within_budget_count = db.scalar(
        select(func.count(FlightOffer.id)).where(
            FlightOffer.verification_status == "VERIFIED",
            FlightOffer.total_price <= search_cfg.budget_total_usd,
        )
    )
    total_offers = db.scalar(select(func.count(FlightOffer.id)))

    return {
        "budget_total_usd": float(search_cfg.budget_total_usd),
        "last_run": SearchRunOut.model_validate(last_run) if last_run else None,
        "best_estimated_price": float(best_estimated) if best_estimated is not None else None,
        "best_verified_price": float(best_verified) if best_verified is not None else None,
        "verified_within_budget_count": int(within_budget_count or 0),
        "total_offers": int(total_offers or 0),
    }
