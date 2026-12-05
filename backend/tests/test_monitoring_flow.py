from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import Airport, CheapestDateResult, PriceHistory, Recommendation, SearchConfig, SearchRun
from app.providers.ignav import IgnavClient
from app.services.candidates import select_validation_candidates
from app.services.monitor import build_discovery_windows, run_full_monitoring
from app.services.persistence import sanitize_booking_url
from app.services.recommendations import generate_recommendations_for_offer
from app.services.seed import ensure_initial_data


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()
    ensure_initial_data(session)
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_candidate_selection_enforces_route_diversity(db_session: Session) -> None:
    cfg = db_session.scalar(select(SearchConfig).limit(1))
    assert cfg is not None
    cfg.max_exact_validations = 4

    run = SearchRun(run_type="DISCOVERY", trigger_type="MANUAL", status="COMPLETED")
    db_session.add(run)
    db_session.flush()

    now = datetime.now(UTC)
    results = []
    # 5 fechas muy baratas en IGU->GIG y 2 en EZE->GIG
    for day in range(10, 15):
        results.append(
            CheapestDateResult(
                run_id=run.id,
                origin="IGU",
                destination="GIG",
                departure_date=date(2027, 3, day),
                return_date=date(2027, 3, day + 14),
                adults=4,
                availability_status="priced",
                total_price=Decimal("700.00") + Decimal(day),
                currency="USD",
                verification_status="ESTIMATED",
                queried_at=now,
                raw_payload={},
            )
        )
    for day in range(12, 14):
        results.append(
            CheapestDateResult(
                run_id=run.id,
                origin="EZE",
                destination="GIG",
                departure_date=date(2027, 3, day),
                return_date=date(2027, 3, day + 14),
                adults=4,
                availability_status="priced",
                total_price=Decimal("790.00"),
                currency="USD",
                verification_status="ESTIMATED",
                queried_at=now,
                raw_payload={},
            )
        )

    selected = select_validation_candidates(results, cfg)
    assert len(selected) == 4
    origins_selected = {c.cheapest_result.origin for c in selected}
    assert origins_selected == {"IGU", "EZE"}


@pytest.mark.asyncio
async def test_full_monitoring_pipeline_and_recommendations(db_session: Session) -> None:
    # Dejar activos solo IGU y EZE -> GIG para acotar el test
    for airport in db_session.scalars(select(Airport)).all():
        airport.is_active = airport.iata_code in {"IGU", "EZE", "GIG"}
    cfg = db_session.scalar(select(SearchConfig).limit(1))
    assert cfg is not None
    cfg.max_exact_validations = 2
    cfg.min_stay_days = 14
    cfg.max_stay_days = 14

    # Insertar historial VERIFIED previo más caro en IGU->GIG para probar detección de baja de precio
    db_session.add(
        PriceHistory(
            origin="IGU",
            destination="GIG",
            departure_date=date(2027, 3, 12),
            return_date=date(2027, 3, 26),
            adults=4,
            price_type="VERIFIED",
            total_price=Decimal("900.00"),
            price_per_adult=Decimal("225.00"),
            currency="USD",
            verification_status="VERIFIED",
            recorded_at=datetime(2026, 12, 1, tzinfo=UTC),
        )
    )
    db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/fares/cheapest-dates":
            body = request.read().decode()
            orig = "IGU" if '"IGU"' in body else "EZE"
            price = 740 if orig == "IGU" else 1100
            return httpx.Response(
                200,
                json={
                    "origin": orig,
                    "destination": "GIG",
                    "dates": [
                        {
                            "departure_date": "2027-03-12",
                            "return_date": "2027-03-26",
                            "status": "priced",
                            "price": {"amount": price, "currency": "USD", "status": "unverified"},
                        }
                    ],
                },
            )
        if request.url.path == "/api/fares/round-trip":
            body = request.read().decode()
            orig = "IGU" if '"IGU"' in body else "EZE"
            price = 760 if orig == "IGU" else 1150
            return httpx.Response(
                200,
                json={
                    "origin": orig,
                    "destination": "GIG",
                    "departure_date": "2027-03-12",
                    "return_date": "2027-03-26",
                    "itineraries": [
                        {
                            "price": {"amount": price, "currency": "USD", "status": "verified"},
                            "outbound": {"carrier": "LATAM", "duration_minutes": 130, "segments": []},
                            "inbound": {"carrier": "LATAM", "duration_minutes": 135, "segments": []},
                            "bags": {"carry_on": 1},
                            "cabin_class": "economy",
                            "has_mixed_carriers": False,
                            "ignav_id": f"id-{orig}",
                        }
                    ],
                },
            )
        if request.url.path == "/api/fares/booking-links":
            return httpx.Response(
                200,
                json={
                    "booking_options": [
                        {
                            "leg_indexes": [0, 1],
                            "legs": ["outbound", "inbound"],
                            "links": [
                                {
                                    "provider_name": "LATAM",
                                    "provider_type": "airline",
                                    "url": "https://latam.example/book",
                                }
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    client = IgnavClient(api_key="test-key", transport=httpx.MockTransport(handler))
    run = await run_full_monitoring(db_session, client, trigger_type="MANUAL", max_booking_link_offers=1)

    assert run.status == "COMPLETED"
    assert run.summary is not None
    assert run.summary["cheapest_dates_saved"] == 2
    assert run.summary["candidates_selected"] == 2
    assert run.summary["offers_validated"] == 2
    assert run.summary["booking_links_saved"] == 1
    assert run.summary["recommendations_created"] >= 2

    recs = db_session.scalars(select(Recommendation)).all()
    codes = {r.code for r in recs}
    assert "WITHIN_BUDGET" in codes
    assert "PRICE_DROP" in codes
    assert "BAGGAGE_UNVERIFIED" in codes


def test_discovery_windows_respects_return_limit_and_stay_range() -> None:
    windows = build_discovery_windows(
        window_start=date(2027, 3, 13),
        window_end=date(2027, 3, 27),
        min_stay_days=10,
        max_stay_days=11,
    )
    assert windows == [
        (date(2027, 3, 13), date(2027, 3, 17), 10),
        (date(2027, 3, 13), date(2027, 3, 16), 11),
    ]


def test_candidate_selection_rejects_out_of_window_dates(db_session: Session) -> None:
    cfg = db_session.scalar(select(SearchConfig).limit(1))
    assert cfg is not None
    cfg.window_start_date = date(2027, 3, 13)
    cfg.window_end_date = date(2027, 3, 27)
    cfg.min_stay_days = 10
    cfg.max_stay_days = 11

    run = SearchRun(run_type="DISCOVERY", trigger_type="MANUAL", status="COMPLETED")
    db_session.add(run)
    db_session.flush()
    now = datetime.now(UTC)

    out_of_window = CheapestDateResult(
        run_id=run.id,
        origin="IGU",
        destination="SDU",
        departure_date=date(2027, 3, 16),
        return_date=date(2027, 3, 30),  # Excede el 27/03 y tiene 14 días
        adults=4,
        availability_status="priced",
        total_price=Decimal("500.00"),
        currency="USD",
        verification_status="ESTIMATED",
        queried_at=now,
        raw_payload={},
    )
    valid = CheapestDateResult(
        run_id=run.id,
        origin="IGU",
        destination="SDU",
        departure_date=date(2027, 3, 15),
        return_date=date(2027, 3, 25),  # 10 días dentro de ventana
        adults=4,
        availability_status="priced",
        total_price=Decimal("750.00"),
        currency="USD",
        verification_status="ESTIMATED",
        queried_at=now,
        raw_payload={},
    )
    selected = select_validation_candidates([out_of_window, valid], cfg)
    assert len(selected) == 1
    assert selected[0].cheapest_result.departure_date == date(2027, 3, 15)


def test_sanitize_booking_url_strips_tracking_only_on_direct_airline_links() -> None:
    latam_raw = (
        "https://www.latamairlines.com/br/pt/oferta-voos?"
        "dataFlight=%7B%22tripTypeSelected%22%3A%7B%22value%22%3A%22RT%22%7D%7D"
        "&sort=PRICE,asc&utm_medium=metasearch&utm_source=gfs&gclid=ABC123&gclsrc=gf"
    )
    cleaned = sanitize_booking_url(latam_raw)
    assert "dataFlight=" in cleaned
    assert "sort=PRICE" in cleaned
    assert "gclid=" not in cleaned
    assert "utm_source=" not in cleaned

    redirector = "https://britishairwaysmetasearch.sjv.io/55LN9D?SubId1=xyz123"
    assert sanitize_booking_url(redirector) == redirector
