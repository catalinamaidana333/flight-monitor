from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.core.config import settings
from app.providers.ignav.exceptions import (
    IgnavAuthError,
    IgnavNotFoundError,
    IgnavRateLimitError,
    IgnavRequestError,
    IgnavValidationError,
)
from app.providers.ignav.schemas import (
    BookingLinksRequest,
    CheapestDatesRequest,
    DateRange,
    NormalizedBaggageSummary,
    NormalizedBookingLink,
    NormalizedBookingLinksResponse,
    NormalizedCheapestDateItem,
    NormalizedCheapestDatesResponse,
    NormalizedFlightLeg,
    NormalizedFlightSegment,
    NormalizedRoundTripOffer,
    NormalizedRoundTripResponse,
    RoundTripFaresRequest,
    TimeRange,
    VerificationStatus,
)


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _map_round_trip_status(provider_status: str | None) -> VerificationStatus:
    if provider_status == "verified":
        return VerificationStatus.VERIFIED
    if provider_status == "unverified":
        return VerificationStatus.ESTIMATED
    return VerificationStatus.UNKNOWN


class IgnavClient:
    """Cliente HTTP asíncrono para los endpoints oficiales de Ignav."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.ignav_api_key).strip()
        self._base_url = (base_url or settings.ignav_base_url).rstrip("/")
        self._timeout = timeout
        self._transport = transport

    def _build_headers(self) -> dict[str, str]:
        if not self._api_key:
            raise IgnavAuthError("Falta configurar IGNAV_API_KEY en el entorno.")
        return {
            "X-Api-Key": self._api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _post(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        allow_404: bool = False,
    ) -> tuple[int, dict[str, Any]]:
        headers = self._build_headers()
        url = f"{self._base_url}{path}"

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise IgnavRequestError(f"Timeout al consultar Ignav ({path}).") from exc
        except httpx.HTTPError as exc:
            raise IgnavRequestError(f"Error de red al consultar Ignav ({path}): {exc}") from exc

        if response.status_code in (401, 403):
            raise IgnavAuthError("Credenciales inválidas o sin autorización en Ignav.")
        if response.status_code == 429:
            raise IgnavRateLimitError("Límite de peticiones alcanzado en Ignav (HTTP 429).")
        if response.status_code == 404:
            if allow_404:
                try:
                    data = response.json() if response.content else {}
                except ValueError:
                    data = {}
                return 404, data if isinstance(data, dict) else {}
            raise IgnavNotFoundError(f"Recurso no encontrado en Ignav ({path}).")
        if response.status_code >= 400:
            raise IgnavRequestError(
                f"Ignav devolvió HTTP {response.status_code} en {path}."
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise IgnavValidationError(f"Respuesta no es JSON válido en {path}.") from exc

        if not isinstance(data, dict):
            raise IgnavValidationError(f"Se esperaba un objeto JSON en {path}.")

        return response.status_code, data

    async def search_cheapest_dates(
        self,
        origin: str,
        destination: str,
        start_date: date,
        end_date: date,
        *,
        stay_days: int | None = None,
        adults: int = 4,
        market: str | None = None,
        carry_on_bags: int | None = None,
        checked_bags: int | None = None,
        return_time_range: TimeRange | None = None,
    ) -> NormalizedCheapestDatesResponse:
        """
        Consulta /fares/cheapest-dates para descubrir fechas potencialmente económicas.
        Todos los resultados se marcan como ESTIMATED.
        """
        req = CheapestDatesRequest(
            origin=origin.upper(),
            destination=destination.upper(),
            departure_date_range=DateRange(start=start_date, end=end_date),
            stay_days=stay_days,
            adults=adults,
            market=market.upper() if market else None,
            carry_on_bags=carry_on_bags,
            checked_bags=checked_bags,
            return_time_range=return_time_range,
        )
        payload = req.model_dump(mode="json", exclude_none=True)

        queried_at = datetime.now(UTC)
        _, raw = await self._post("/fares/cheapest-dates", payload)

        raw_dates = raw.get("dates")
        if not isinstance(raw_dates, list):
            raise IgnavValidationError("Falta la lista 'dates' en la respuesta de cheapest-dates.")

        observed_at = _parse_datetime(raw.get("observed_at"))
        resp_origin = str(raw.get("origin") or req.origin)
        resp_destination = str(raw.get("destination") or req.destination)

        items: list[NormalizedCheapestDateItem] = []
        for entry in raw_dates:
            if not isinstance(entry, dict):
                continue
            dep_date = _parse_date(entry.get("departure_date"))
            if dep_date is None:
                raise IgnavValidationError("Entrada en cheapest-dates sin departure_date válido.")

            ret_date = _parse_date(entry.get("return_date"))
            availability_status = str(entry.get("status") or "no_price")
            price_obj = entry.get("price")

            total_price: Decimal | None = None
            currency: str | None = None
            provider_price_status: str | None = None

            if isinstance(price_obj, dict):
                total_price = _parse_decimal(price_obj.get("amount"))
                currency_val = price_obj.get("currency")
                currency = str(currency_val) if currency_val else None
                status_val = price_obj.get("status")
                provider_price_status = str(status_val) if status_val else None

            items.append(
                NormalizedCheapestDateItem(
                    origin=resp_origin,
                    destination=resp_destination,
                    departure_date=dep_date,
                    return_date=ret_date,
                    adults=adults,
                    availability_status=availability_status,
                    total_price=total_price,
                    currency=currency,
                    # Regla obligatoria: Cheapest Dates nunca se presenta como VERIFIED.
                    verification_status=VerificationStatus.ESTIMATED,
                    provider_price_status=provider_price_status,
                    observed_at=observed_at,
                    queried_at=queried_at,
                    raw_payload=entry,
                )
            )

        return NormalizedCheapestDatesResponse(
            origin=resp_origin,
            destination=resp_destination,
            adults=adults,
            observed_at=observed_at,
            queried_at=queried_at,
            items=items,
            raw_payload=raw,
        )

    async def search_round_trip_fares(
        self,
        origin: str,
        destination: str,
        departure_date: date,
        return_date: date,
        *,
        adults: int = 4,
        children: int | None = None,
        infants: int | None = None,
        market: str | None = None,
        carry_on_bags: int | None = None,
        checked_bags: int | None = None,
        return_time_range: TimeRange | None = None,
    ) -> NormalizedRoundTripResponse:
        """
        Consulta /fares/round-trip para validar itinerarios exactos de ida y vuelta.
        """
        req = RoundTripFaresRequest(
            origin=origin.upper(),
            destination=destination.upper(),
            departure_date=departure_date,
            return_date=return_date,
            adults=adults,
            children=children,
            infants=infants,
            market=market.upper() if market else None,
            carry_on_bags=carry_on_bags,
            checked_bags=checked_bags,
            return_time_range=return_time_range,
        )
        payload = req.model_dump(mode="json", exclude_none=True)

        queried_at = datetime.now(UTC)
        _, raw = await self._post("/fares/round-trip", payload)

        raw_itineraries = raw.get("itineraries")
        if not isinstance(raw_itineraries, list):
            raise IgnavValidationError("Falta la lista 'itineraries' en la respuesta de round-trip.")

        observed_at = _parse_datetime(raw.get("observed_at"))
        resp_origin = str(raw.get("origin") or req.origin)
        resp_destination = str(raw.get("destination") or req.destination)
        resp_dep = _parse_date(raw.get("departure_date")) or departure_date
        resp_ret = _parse_date(raw.get("return_date")) or return_date

        offers: list[NormalizedRoundTripOffer] = []
        for it in raw_itineraries:
            if not isinstance(it, dict):
                continue

            ignav_id = it.get("ignav_id")
            price_obj = it.get("price")
            if not ignav_id or not isinstance(price_obj, dict):
                raise IgnavValidationError("Itinerario sin ignav_id o sin objeto price.")

            total_price = _parse_decimal(price_obj.get("amount"))
            currency = price_obj.get("currency")
            if total_price is None or not currency:
                raise IgnavValidationError("Precio inválido en itinerario de round-trip.")

            provider_price_status = (
                str(price_obj["status"]) if price_obj.get("status") else None
            )
            verification_status = _map_round_trip_status(provider_price_status)
            price_per_adult = (
                (total_price / Decimal(adults)).quantize(Decimal("0.01"))
                if adults > 0
                else None
            )

            outbound_leg = self._normalize_leg(it.get("outbound"))
            return_leg = self._normalize_leg(it.get("inbound") or it.get("return"))

            raw_bags = it.get("bags") if isinstance(it.get("bags"), dict) else {}
            carry_on_qty = raw_bags.get("carry_on") if isinstance(raw_bags.get("carry_on"), int) else carry_on_bags
            checked_qty = raw_bags.get("checked") if isinstance(raw_bags.get("checked"), int) else checked_bags

            baggage = NormalizedBaggageSummary(
                personal_item_included="UNKNOWN",
                carry_on_quantity=carry_on_qty,
                carry_on_max_weight_kg="UNKNOWN",
                carry_on_max_dimensions_cm="UNKNOWN",
                checked_quantity=checked_qty,
                checked_max_weight_kg="UNKNOWN",
                checked_max_dimensions_cm="UNKNOWN",
                source="ignav_api",
            )

            offers.append(
                NormalizedRoundTripOffer(
                    ignav_id=str(ignav_id),
                    origin=resp_origin,
                    destination=resp_destination,
                    departure_date=resp_dep,
                    return_date=resp_ret,
                    adults=adults,
                    total_price=total_price,
                    price_per_adult=price_per_adult,
                    currency=str(currency),
                    verification_status=verification_status,
                    provider_price_status=provider_price_status,
                    cabin_class=str(it["cabin_class"]) if it.get("cabin_class") else None,
                    has_mixed_carriers=it.get("has_mixed_carriers"),
                    outbound=outbound_leg,
                    return_leg=return_leg,
                    baggage=baggage,
                    observed_at=observed_at,
                    queried_at=queried_at,
                    raw_payload=it,
                )
            )

        return NormalizedRoundTripResponse(
            origin=resp_origin,
            destination=resp_destination,
            departure_date=resp_dep,
            return_date=resp_ret,
            adults=adults,
            observed_at=observed_at,
            queried_at=queried_at,
            offers=offers,
            raw_payload=raw,
        )

    def _normalize_leg(self, leg_data: Any) -> NormalizedFlightLeg:
        if not isinstance(leg_data, dict):
            return NormalizedFlightLeg(segments=[], stops_count=0)

        raw_segments = leg_data.get("segments") or []
        segments: list[NormalizedFlightSegment] = []
        for seg in raw_segments:
            if not isinstance(seg, dict):
                continue
            dep_airport = seg.get("departure_airport")
            arr_airport = seg.get("arrival_airport")
            if not dep_airport or not arr_airport:
                continue
            segments.append(
                NormalizedFlightSegment(
                    marketing_carrier_code=seg.get("marketing_carrier_code"),
                    flight_number=str(seg["flight_number"]) if seg.get("flight_number") is not None else None,
                    operating_carrier_name=seg.get("operating_carrier_name"),
                    departure_airport=str(dep_airport),
                    departure_time_local=seg.get("departure_time_local"),
                    departure_timezone=seg.get("departure_timezone"),
                    departure_time_utc=_parse_datetime(seg.get("departure_time_utc")),
                    arrival_airport=str(arr_airport),
                    arrival_time_local=seg.get("arrival_time_local"),
                    arrival_timezone=seg.get("arrival_timezone"),
                    arrival_time_utc=_parse_datetime(seg.get("arrival_time_utc")),
                    duration_minutes=seg.get("duration_minutes"),
                    aircraft=seg.get("aircraft"),
                )
            )

        stops_count = max(0, len(segments) - 1)
        return NormalizedFlightLeg(
            carrier=leg_data.get("carrier"),
            duration_minutes=leg_data.get("duration_minutes"),
            stops_count=stops_count,
            segments=segments,
        )

    async def get_fare_booking_links(self, ignav_id: str) -> NormalizedBookingLinksResponse:
        """
        Consulta /fares/booking-links usando el ignav_id real de una oferta.
        Nunca deduce ni construye URLs manualmente.
        """
        req = BookingLinksRequest(ignav_id=ignav_id)
        payload = req.model_dump(mode="json")
        queried_at = datetime.now(UTC)

        status_code, raw = await self._post(
            "/fares/booking-links",
            payload,
            allow_404=True,
        )
        if status_code == 404:
            return NormalizedBookingLinksResponse(
                ignav_id=ignav_id,
                found=False,
                links=[],
                queried_at=queried_at,
                raw_payload=raw,
            )

        booking_options = raw.get("booking_options")
        if not isinstance(booking_options, list):
            raise IgnavValidationError(
                "Falta la lista 'booking_options' en la respuesta de booking-links."
            )

        links: list[NormalizedBookingLink] = []
        for option in booking_options:
            if not isinstance(option, dict):
                continue
            legs = [str(x) for x in (option.get("legs") or [])]
            leg_indexes = [int(x) for x in (option.get("leg_indexes") or [])]
            for link_item in option.get("links") or []:
                if not isinstance(link_item, dict):
                    continue
                url = link_item.get("url")
                provider_name = link_item.get("provider_name")
                if not url or not provider_name:
                    continue
                links.append(
                    NormalizedBookingLink(
                        provider_name=str(provider_name),
                        provider_type=link_item.get("provider_type"),
                        fare_name=link_item.get("fare_name"),
                        url=str(url),
                        legs=legs,
                        leg_indexes=leg_indexes,
                    )
                )

        return NormalizedBookingLinksResponse(
            ignav_id=ignav_id,
            found=len(links) > 0,
            links=links,
            queried_at=queried_at,
            raw_payload=raw,
        )
