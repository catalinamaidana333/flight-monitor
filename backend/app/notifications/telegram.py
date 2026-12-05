from datetime import UTC, datetime
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    BaggageAllowance,
    BookingLink,
    CheapestDateResult,
    FlightOffer,
    Notification,
    Recommendation,
    SearchConfig,
    SearchRun,
)
from app.providers.ignav import IgnavClient, IgnavError
from app.services.persistence import save_booking_links

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Cliente liviano para enviar mensajes mediante Telegram Bot API."""

    def __init__(
        self,
        bot_token: str | None = None,
        chat_id: str | None = None,
        timeout: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = (bot_token if bot_token is not None else settings.telegram_bot_token).strip()
        self._chat_id = (chat_id if chat_id is not None else settings.telegram_chat_id).strip()
        self._timeout = timeout
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._token and self._chat_id)

    async def send_message(self, text: str) -> None:
        if not self.is_configured:
            raise RuntimeError("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID.")
        url = f"https://api.telegram.org/bot{self._token}/sendMessage"
        payload = {
            "chat_id": self._chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            resp = await client.post(url, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Telegram API devolvió HTTP {resp.status_code}.")


def _format_baggage_lines(baggage_rows: list[BaggageAllowance]) -> str:
    if not baggage_rows:
        return "Equipaje: No informado"
    carry = next((b for b in baggage_rows if b.bag_type == "CARRY_ON"), None)
    personal = next((b for b in baggage_rows if b.bag_type == "PERSONAL_ITEM"), None)
    parts: list[str] = []
    if carry:
        qty = f"{carry.quantity} pieza(s)" if carry.quantity is not None else "No informado"
        parts.append(
            f"Cabina: {qty} (peso/medidas: "
            f"{'No informado' if carry.max_weight_kg == 'UNKNOWN' else carry.max_weight_kg})"
        )
    if personal:
        parts.append(
            f"Art. personal: {'No informado' if personal.inclusion_status == 'UNKNOWN' else personal.inclusion_status}"
        )
    return "Equipaje: " + (" | ".join(parts) if parts else "No informado")


def format_verified_offer_message(
    offer: FlightOffer,
    baggage_rows: list[BaggageAllowance],
    booking_links: list[BookingLink],
    *,
    is_price_drop: bool = False,
) -> str:
    header = (
        "BAJA DE PRECIO VERIFICADA"
        if is_price_drop
        else "OFERTA VERIFICADA DENTRO DEL PRESUPUESTO"
    )
    carriers = f"Ida: {offer.outbound_carrier or 'No informado'} ({offer.outbound_stops} esc.) | Vuelta: {offer.inbound_carrier or 'No informado'} ({offer.inbound_stops} esc.)"
    baggage_text = _format_baggage_lines(baggage_rows)
    if booking_links:
        link_lines = "\n".join(
            f"Reserva ({lnk.provider_name}): {lnk.url}" for lnk in booking_links[:2]
        )
    else:
        link_lines = "Reserva: No disponible en Ignav para esta tarifa"
    return (
        f"[{header}]\n"
        f"Ruta: {offer.origin} -> {offer.destination}\n"
        f"Fechas: {offer.departure_date} al {offer.return_date}\n"
        f"Aerolíneas: {carriers}\n"
        f"Precio total ({offer.adults} adultos): {offer.total_price} {offer.currency}\n"
        f"Estado: {offer.verification_status}\n"
        f"{baggage_text}\n"
        f"{link_lines}"
    )


def format_estimated_opportunity_message(row: CheapestDateResult) -> str:
    return (
        "[OPORTUNIDAD ESTIMADA]\n"
        f"Ruta: {row.origin} -> {row.destination}\n"
        f"Fechas: {row.departure_date} al {row.return_date}\n"
        f"Precio total ({row.adults} adultos): {row.total_price} {row.currency}\n"
        "Estado: ESTIMATED (requiere validación exacta)\n"
        "Aerolínea y equipaje: No informado"
    )


def format_run_failure_message(run: SearchRun) -> str:
    return (
        f"[ALERTA MONITOREO #{run.id}]\n"
        f"Estado: {run.status}\n"
        f"Detalle: {run.error_message or 'Error durante la ejecución programada/manual.'}"
    )


async def _send_with_dedup(
    db: Session,
    notifier: TelegramNotifier,
    *,
    event_type: str,
    dedup_key: str,
    text: str,
    offer_id: int | None = None,
    cheapest_date_result_id: int | None = None,
) -> bool:
    existing = db.scalar(
        select(Notification).where(Notification.dedup_key == dedup_key)
    )
    if existing is not None:
        if existing.status == "SENT":
            return False
        notif = existing
        notif.payload_summary = text[:500]
        notif.status = "PENDING"
        notif.error_message = None
    else:
        notif = Notification(
            channel="TELEGRAM",
            event_type=event_type,
            dedup_key=dedup_key,
            offer_id=offer_id,
            cheapest_date_result_id=cheapest_date_result_id,
            payload_summary=text[:500],
            status="PENDING",
        )
        db.add(notif)
    db.flush()

    try:
        await notifier.send_message(text)
        notif.status = "SENT"
        notif.sent_at = datetime.now(UTC)
        db.commit()
        return True
    except Exception as exc:
        logger.warning("Error al enviar notificación Telegram (%s): %s", dedup_key, exc)
        notif.status = "FAILED"
        notif.error_message = str(exc)
        db.commit()
        return False


async def dispatch_notifications_for_run(
    db: Session,
    run: SearchRun,
    config: SearchConfig,
    cheapest_rows: list[CheapestDateResult],
    validated_offers: list[FlightOffer],
    recommendations: list[Recommendation],
    notifier: TelegramNotifier | None = None,
    ignav_client: IgnavClient | None = None,
) -> int:
    """Envía alertas de Telegram si están habilitadas y configuradas, evitando duplicados."""
    if not config.telegram_enabled:
        return 0

    tg = notifier or TelegramNotifier()
    if not tg.is_configured:
        return 0

    sent_count = 0
    price_drop_offer_ids = {r.offer_id for r in recommendations if r.code == "PRICE_DROP" and r.offer_id}

    # 1. Ofertas verificadas dentro del presupuesto o con baja importante de precio
    for offer in validated_offers:
        if offer.verification_status != "VERIFIED":
            continue
        within_budget = offer.total_price <= config.budget_total_usd
        is_drop = offer.id in price_drop_offer_ids
        if not (within_budget or is_drop):
            continue

        dedup_key = f"verified:{offer.ignav_id}:{offer.total_price}"
        already_sent = db.scalar(
            select(Notification.id).where(
                Notification.dedup_key == dedup_key,
                Notification.status == "SENT",
            )
        )
        if already_sent is not None:
            continue

        links = list(
            db.scalars(select(BookingLink).where(BookingLink.offer_id == offer.id)).all()
        )
        # Si la oferta se va a notificar y aún no tiene enlaces, los obtenemos bajo demanda desde Ignav
        if not links and ignav_client is not None:
            try:
                links_res = await ignav_client.get_fare_booking_links(offer.ignav_id)
                links = save_booking_links(db, offer, links_res)
            except IgnavError as exc:
                logger.warning("No se pudo obtener booking-links para offer=%s: %s", offer.id, exc)

        baggage_rows = list(
            db.scalars(select(BaggageAllowance).where(BaggageAllowance.offer_id == offer.id)).all()
        )
        text = format_verified_offer_message(
            offer, baggage_rows, links, is_price_drop=is_drop
        )
        if await _send_with_dedup(
            db,
            tg,
            event_type="PRICE_DROP" if is_drop else "VERIFIED_WITHIN_BUDGET",
            dedup_key=dedup_key,
            text=text,
            offer_id=offer.id,
        ):
            sent_count += 1

    # 2. Oportunidades estimadas debajo del presupuesto (máx. 3 por corrida para no spamear)
    est_candidates = sorted(
        [
            r
            for r in cheapest_rows
            if r.availability_status == "priced"
            and r.total_price is not None
            and r.total_price <= config.budget_total_usd
        ],
        key=lambda r: r.total_price or 0,
    )[:3]
    for row in est_candidates:
        dedup_key = f"estimated:{row.origin}:{row.destination}:{row.departure_date}:{row.return_date}:{row.total_price}"
        if await _send_with_dedup(
            db,
            tg,
            event_type="ESTIMATED_OPPORTUNITY",
            dedup_key=dedup_key,
            text=format_estimated_opportunity_message(row),
            cheapest_date_result_id=row.id,
        ):
            sent_count += 1

    # 3. Alerta si la corrida falló por completo
    if run.status == "FAILED":
        if await _send_with_dedup(
            db,
            tg,
            event_type="RUN_FAILED",
            dedup_key=f"run_failed:{run.id}",
            text=format_run_failure_message(run),
        ):
            sent_count += 1

    return sent_count
