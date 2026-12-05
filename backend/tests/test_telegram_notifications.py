from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import (
    BaggageAllowance,
    BookingLink,
    CheapestDateResult,
    FlightOffer,
    Notification,
    SearchConfig,
    SearchRun,
)
from app.notifications.telegram import TelegramNotifier, dispatch_notifications_for_run
from app.providers.ignav import IgnavClient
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


@pytest.mark.asyncio
async def test_telegram_sends_and_deduplicates_alerts(db_session: Session) -> None:
    cfg = db_session.scalar(select(SearchConfig).limit(1))
    assert cfg is not None
    cfg.telegram_enabled = True

    run = SearchRun(run_type="FULL", trigger_type="MANUAL", status="COMPLETED")
    db_session.add(run)
    db_session.flush()

    now = datetime.now(UTC)
    offer = FlightOffer(
        run_id=run.id,
        ignav_id="tg-offer-1",
        origin="IGU",
        destination="SDU",
        departure_date=date(2027, 3, 13),
        return_date=date(2027, 3, 24),
        adults=4,
        total_price=Decimal("636.00"),
        price_per_adult=Decimal("159.00"),
        currency="USD",
        verification_status="VERIFIED",
        outbound_carrier="LATAM",
        outbound_stops=1,
        inbound_carrier="LATAM",
        inbound_stops=1,
        queried_at=now,
        raw_payload={},
    )
    db_session.add(offer)
    db_session.flush()

    db_session.add(
        BaggageAllowance(
            offer_id=offer.id,
            bag_type="CARRY_ON",
            quantity=1,
            max_weight_kg="UNKNOWN",
            max_dimensions_cm="UNKNOWN",
            inclusion_status="INCLUDED",
            source="ignav_api",
            verified_at=now,
        )
    )
    db_session.add(
        BookingLink(
            offer_id=offer.id,
            provider_name="LATAM",
            provider_type="airline",
            url="https://www.latamairlines.com/br/pt/oferta-voos",
            legs=["outbound", "inbound"],
            leg_indexes=[0, 1],
            fetched_at=now,
        )
    )
    cheapest = CheapestDateResult(
        run_id=run.id,
        origin="IGU",
        destination="GIG",
        departure_date=date(2027, 3, 14),
        return_date=date(2027, 3, 25),
        adults=4,
        availability_status="priced",
        total_price=Decimal("650.00"),
        currency="USD",
        verification_status="ESTIMATED",
        queried_at=now,
        raw_payload={},
    )
    db_session.add(cheapest)
    db_session.commit()

    sent_messages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        data = json.loads(request.read().decode())
        assert data["chat_id"] == "-10012345"
        sent_messages.append(data["text"])
        return httpx.Response(200, json={"ok": True})

    notifier = TelegramNotifier(
        bot_token="123:ABC",
        chat_id="-10012345",
        transport=httpx.MockTransport(handler),
    )

    first_count = await dispatch_notifications_for_run(
        db_session, run, cfg, [cheapest], [offer], [], notifier=notifier
    )
    assert first_count == 2
    assert len(sent_messages) == 2
    assert "IGU -> SDU" in sent_messages[0]
    assert "636.00 USD" in sent_messages[0]
    assert "No informado" in sent_messages[0]
    assert "https://www.latamairlines.com/br/pt/oferta-voos" in sent_messages[0]

    # Segunda llamada con los mismos datos: no debe duplicar mensajes
    second_count = await dispatch_notifications_for_run(
        db_session, run, cfg, [cheapest], [offer], [], notifier=notifier
    )
    assert second_count == 0
    assert len(sent_messages) == 2


@pytest.mark.asyncio
async def test_telegram_failure_is_recorded_without_crashing(db_session: Session) -> None:
    cfg = db_session.scalar(select(SearchConfig).limit(1))
    assert cfg is not None
    cfg.telegram_enabled = True

    run = SearchRun(
        run_type="FULL",
        trigger_type="SCHEDULED",
        status="FAILED",
        error_message="Error de red",
    )
    db_session.add(run)
    db_session.commit()

    notifier = TelegramNotifier(
        bot_token="123:ABC",
        chat_id="-10012345",
        transport=httpx.MockTransport(lambda req: httpx.Response(500)),
    )
    count = await dispatch_notifications_for_run(
        db_session, run, cfg, [], [], [], notifier=notifier
    )
    assert count == 0
    notif = db_session.scalar(select(Notification).limit(1))
    assert notif is not None
    assert notif.status == "FAILED"


@pytest.mark.asyncio
async def test_telegram_fetches_booking_links_on_demand_if_missing(db_session: Session) -> None:
    cfg = db_session.scalar(select(SearchConfig).limit(1))
    assert cfg is not None
    cfg.telegram_enabled = True

    run = SearchRun(run_type="FULL", trigger_type="MANUAL", status="COMPLETED")
    db_session.add(run)
    db_session.flush()

    now = datetime.now(UTC)
    offer = FlightOffer(
        run_id=run.id,
        ignav_id="on-demand-link-id",
        origin="IGU",
        destination="GIG",
        departure_date=date(2027, 3, 13),
        return_date=date(2027, 3, 23),
        adults=4,
        total_price=Decimal("649.00"),
        price_per_adult=Decimal("162.25"),
        currency="USD",
        verification_status="VERIFIED",
        outbound_carrier="Gol",
        outbound_stops=1,
        inbound_carrier="Gol",
        inbound_stops=1,
        queried_at=now,
        raw_payload={},
    )
    db_session.add(offer)
    db_session.commit()

    ignav_client = IgnavClient(
        api_key="test-key",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "booking_options": [
                        {
                            "leg_indexes": [0, 1],
                            "legs": ["outbound", "inbound"],
                            "links": [
                                {
                                    "provider_name": "Gol",
                                    "provider_type": "airline",
                                    "url": "https://www.voegol.com.br/example",
                                }
                            ],
                        }
                    ]
                },
            )
        ),
    )

    sent_messages: list[str] = []

    def tg_handler(req: httpx.Request) -> httpx.Response:
        import json

        sent_messages.append(json.loads(req.read().decode())["text"])
        return httpx.Response(200, json={"ok": True})

    notifier = TelegramNotifier(
        bot_token="123:ABC",
        chat_id="-10012345",
        transport=httpx.MockTransport(tg_handler),
    )

    count = await dispatch_notifications_for_run(
        db_session,
        run,
        cfg,
        [],
        [offer],
        [],
        notifier=notifier,
        ignav_client=ignav_client,
    )
    assert count == 1
    assert "https://www.voegol.com.br/example" in sent_messages[0]
