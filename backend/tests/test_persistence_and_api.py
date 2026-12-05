from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.router import get_ignav_client
from app.core.database import Base, get_db
from app.main import app
from app.models import PriceHistory
from app.providers.ignav import IgnavClient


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
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/fares/cheapest-dates":
            return httpx.Response(
                200,
                json={
                    "origin": "IGU",
                    "destination": "GIG",
                    "observed_at": "2026-12-05T14:00:00Z",
                    "dates": [
                        {
                            "departure_date": "2027-03-12",
                            "return_date": "2027-03-26",
                            "status": "priced",
                            "price": {"amount": 720, "currency": "USD", "status": "unverified"},
                        }
                    ],
                },
            )
        if request.url.path == "/api/fares/round-trip":
            return httpx.Response(
                200,
                json={
                    "origin": "IGU",
                    "destination": "GIG",
                    "departure_date": "2027-03-12",
                    "return_date": "2027-03-26",
                    "observed_at": "2026-12-05T14:05:00Z",
                    "itineraries": [
                        {
                            "price": {"amount": 760, "currency": "USD", "status": "verified"},
                            "outbound": {
                                "carrier": "LATAM",
                                "duration_minutes": 130,
                                "segments": [
                                    {
                                        "marketing_carrier_code": "LA",
                                        "flight_number": "3300",
                                        "operating_carrier_name": "LATAM",
                                        "departure_airport": "IGU",
                                        "arrival_airport": "GIG",
                                        "duration_minutes": 130,
                                    }
                                ],
                            },
                            "inbound": {
                                "carrier": "LATAM",
                                "duration_minutes": 135,
                                "segments": [
                                    {
                                        "marketing_carrier_code": "LA",
                                        "flight_number": "3301",
                                        "operating_carrier_name": "LATAM",
                                        "departure_airport": "GIG",
                                        "arrival_airport": "IGU",
                                        "duration_minutes": 135,
                                    }
                                ],
                            },
                            "bags": {"carry_on": 1},
                            "cabin_class": "economy",
                            "has_mixed_carriers": False,
                            "ignav_id": "igu-offer-1",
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
                                    "fare_name": "Light",
                                    "url": "https://www.latamairlines.com/example",
                                }
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ignav_client] = lambda: IgnavClient(
        api_key="test-key", transport=httpx.MockTransport(handler)
    )
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def test_health_and_initial_config(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "ok"

    cfg_res = client.get("/api/v1/config")
    assert cfg_res.status_code == 200
    data = cfg_res.json()
    assert data["passenger_config"]["adults"] == 4
    assert Decimal(str(data["search_config"]["budget_total_usd"])) == Decimal("800.00")
    iata_codes = {a["iata_code"] for a in data["airports"]}
    assert {"CNQ", "RES", "AEP", "EZE", "ASU", "AGT", "IGU", "GIG", "SDU"} == iata_codes


def test_update_config(client: TestClient) -> None:
    res = client.put(
        "/api/v1/config",
        json={
            "search_config": {"budget_total_usd": 850, "max_exact_validations": 12},
            "airports": [{"iata_code": "AGT", "is_active": False}],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert Decimal(str(body["search_config"]["budget_total_usd"])) == Decimal("850.00")
    assert body["search_config"]["max_exact_validations"] == 12
    agt = next(a for a in body["airports"] if a["iata_code"] == "AGT")
    assert agt["is_active"] is False


def test_discovery_validation_links_and_history_append(
    client: TestClient, db_session: Session
) -> None:
    disc = client.post(
        "/api/v1/search/discovery",
        json={"origin": "IGU", "destination": "GIG", "stay_days": 14},
    )
    assert disc.status_code == 200
    assert disc.json()["status"] == "COMPLETED"
    assert disc.json()["summary"]["dates_saved"] == 1

    val = client.post(
        "/api/v1/search/validation",
        json={
            "origin": "IGU",
            "destination": "GIG",
            "departure_date": "2027-03-12",
            "return_date": "2027-03-26",
        },
    )
    assert val.status_code == 200
    assert val.json()["summary"]["offers_saved"] == 1

    offers = client.get("/api/v1/offers?origin=IGU&destination=GIG").json()
    assert len(offers) == 1
    offer_id = offers[0]["id"]
    assert offers[0]["verification_status"] == "VERIFIED"
    assert Decimal(str(offers[0]["total_price"])) == Decimal("760.00")

    links = client.post("/api/v1/search/booking-links", json={"offer_id": offer_id})
    assert links.status_code == 200
    assert links.json()["found"] is True
    assert links.json()["links_added"] == 1

    detail = client.get(f"/api/v1/offers/{offer_id}").json()
    assert len(detail["segments"]) == 2
    assert len(detail["booking_links"]) == 1
    carry_on = next(b for b in detail["baggage_allowances"] if b["bag_type"] == "CARRY_ON")
    assert carry_on["quantity"] == 1
    assert carry_on["max_weight_kg"] == "UNKNOWN"
    assert carry_on["max_dimensions_cm"] == "UNKNOWN"

    # Verifica que el historial conservó tanto la estimación como la oferta verificada
    history = client.get("/api/v1/prices/history?origin=IGU&destination=GIG").json()
    assert len(history) == 2
    assert {h["price_type"] for h in history} == {"ESTIMATED", "VERIFIED"}

    report = client.get("/api/v1/reports/daily").json()
    assert report["best_estimated_price"] == 720.0
    assert report["best_verified_price"] == 760.0
    assert report["verified_within_budget_count"] == 1
