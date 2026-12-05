from datetime import date
from decimal import Decimal

import httpx
import pytest

from app.providers.ignav.client import IgnavClient
from app.providers.ignav.exceptions import IgnavAuthError, IgnavRateLimitError
from app.providers.ignav.schemas import VerificationStatus


@pytest.mark.asyncio
async def test_cheapest_dates_normalizes_and_forces_estimated() -> None:
    sample_response = {
        "origin": "AEP",
        "destination": "GIG",
        "observed_at": "2026-12-05T13:00:00Z",
        "dates": [
            {
                "departure_date": "2027-03-12",
                "return_date": "2027-03-26",
                "status": "priced",
                "price": {"amount": 740, "currency": "USD", "status": "verified"},
            },
            {
                "departure_date": "2027-03-13",
                "return_date": "2027-03-27",
                "status": "no_price",
                "price": None,
            },
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Api-Key"] == "test-key"
        assert request.url.path == "/api/fares/cheapest-dates"
        return httpx.Response(200, json=sample_response)

    client = IgnavClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )
    result = await client.search_cheapest_dates(
        origin="aep",
        destination="gig",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 13),
        stay_days=14,
        adults=4,
    )

    assert len(result.items) == 2
    first = result.items[0]
    assert first.total_price == Decimal("740")
    assert first.currency == "USD"
    # Incluso si el proveedor dice "verified", Cheapest Dates debe ser ESTIMATED
    assert first.verification_status == VerificationStatus.ESTIMATED
    assert first.provider_price_status == "verified"
    assert first.raw_payload == sample_response["dates"][0]

    second = result.items[1]
    assert second.availability_status == "no_price"
    assert second.total_price is None
    assert second.verification_status == VerificationStatus.ESTIMATED


@pytest.mark.asyncio
async def test_round_trip_fares_normalizes_segments_and_unknown_baggage() -> None:
    sample_response = {
        "origin": "EZE",
        "destination": "GIG",
        "departure_date": "2027-03-12",
        "return_date": "2027-03-26",
        "observed_at": "2026-12-05T13:10:00Z",
        "itineraries": [
            {
                "price": {"amount": 780, "currency": "USD", "status": "verified"},
                "outbound": {
                    "carrier": "Aerolineas Argentinas",
                    "duration_minutes": 180,
                    "segments": [
                        {
                            "marketing_carrier_code": "AR",
                            "flight_number": "1250",
                            "operating_carrier_name": "Aerolineas Argentinas",
                            "departure_airport": "EZE",
                            "departure_time_local": "2027-03-12T08:00:00",
                            "departure_timezone": "America/Argentina/Buenos_Aires",
                            "departure_time_utc": "2027-03-12T11:00:00Z",
                            "arrival_airport": "GIG",
                            "arrival_time_local": "2027-03-12T11:00:00",
                            "arrival_timezone": "America/Sao_Paulo",
                            "arrival_time_utc": "2027-03-12T14:00:00Z",
                            "duration_minutes": 180,
                            "aircraft": "Boeing 737",
                        }
                    ],
                },
                "inbound": {
                    "carrier": "Aerolineas Argentinas",
                    "duration_minutes": 195,
                    "segments": [
                        {
                            "marketing_carrier_code": "AR",
                            "flight_number": "1251",
                            "departure_airport": "GIG",
                            "arrival_airport": "EZE",
                            "duration_minutes": 195,
                        }
                    ],
                },
                "bags": {"carry_on": 1, "checked": 0},
                "cabin_class": "economy",
                "has_mixed_carriers": False,
                "ignav_id": "abc123",
            }
        ],
    }

    client = IgnavClient(
        api_key="test-key",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=sample_response)),
    )
    result = await client.search_round_trip_fares(
        origin="EZE",
        destination="GIG",
        departure_date=date(2027, 3, 12),
        return_date=date(2027, 3, 26),
        adults=4,
        carry_on_bags=1,
    )

    assert len(result.offers) == 1
    offer = result.offers[0]
    assert offer.ignav_id == "abc123"
    assert offer.total_price == Decimal("780")
    assert offer.price_per_adult == Decimal("195.00")
    assert offer.verification_status == VerificationStatus.VERIFIED
    assert offer.outbound.stops_count == 0
    assert offer.return_leg.carrier == "Aerolineas Argentinas"
    assert offer.return_leg.duration_minutes == 195
    assert offer.baggage.carry_on_quantity == 1
    assert offer.baggage.checked_quantity == 0
    assert offer.baggage.carry_on_max_weight_kg == "UNKNOWN"
    assert offer.baggage.carry_on_max_dimensions_cm == "UNKNOWN"
    assert offer.baggage.personal_item_included == "UNKNOWN"


@pytest.mark.asyncio
async def test_booking_links_handles_success_and_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode()
        if "missing" in body:
            return httpx.Response(404, json={"detail": "Not found"})
        return httpx.Response(
            200,
            json={
                "booking_options": [
                    {
                        "leg_indexes": [0, 1],
                        "legs": ["outbound", "return"],
                        "links": [
                            {
                                "provider_name": "Aerolineas Argentinas",
                                "provider_type": "airline",
                                "fare_name": "Base",
                                "url": "https://example.com/book/abc123",
                            }
                        ],
                    }
                ]
            },
        )

    client = IgnavClient(api_key="test-key", transport=httpx.MockTransport(handler))

    found_res = await client.get_fare_booking_links("abc123")
    assert found_res.found is True
    assert len(found_res.links) == 1
    assert found_res.links[0].url == "https://example.com/book/abc123"

    missing_res = await client.get_fare_booking_links("missing-id")
    assert missing_res.found is False
    assert missing_res.links == []


@pytest.mark.asyncio
async def test_auth_and_rate_limit_errors() -> None:
    client_no_key = IgnavClient(api_key="")
    with pytest.raises(IgnavAuthError):
        await client_no_key.get_fare_booking_links("abc")

    client_429 = IgnavClient(
        api_key="test-key",
        transport=httpx.MockTransport(lambda req: httpx.Response(429)),
    )
    with pytest.raises(IgnavRateLimitError):
        await client_429.get_fare_booking_links("abc")
