from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class VerificationStatus(str, Enum):
    """Estado interno de verificación de una tarifa."""

    ESTIMATED = "ESTIMATED"
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"


class DateRange(BaseModel):
    start: date
    end: date


class TimeRange(BaseModel):
    start_hour: int = Field(ge=0, le=23)
    end_hour: int = Field(ge=0, le=23)


class CheapestDatesRequest(BaseModel):
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    departure_date_range: DateRange
    stay_days: int | None = Field(default=None, ge=0, le=365)
    adults: int = Field(default=4, ge=1, le=9)
    market: str | None = Field(default=None, min_length=2, max_length=2)
    carry_on_bags: int | None = Field(default=None, ge=0)
    checked_bags: int | None = Field(default=None, ge=0)
    return_time_range: TimeRange | None = None


class RoundTripFaresRequest(BaseModel):
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    departure_date: date
    return_date: date
    adults: int = Field(default=4, ge=1, le=9)
    children: int | None = Field(default=None, ge=0)
    infants: int | None = Field(default=None, ge=0)
    market: str | None = Field(default=None, min_length=2, max_length=2)
    carry_on_bags: int | None = Field(default=None, ge=0)
    checked_bags: int | None = Field(default=None, ge=0)
    return_time_range: TimeRange | None = None


class BookingLinksRequest(BaseModel):
    ignav_id: str = Field(min_length=1)


# --- Modelos normalizados internos ---


class NormalizedCheapestDateItem(BaseModel):
    """Resultado normalizado de Cheapest Dates. Siempre es ESTIMATED."""

    origin: str
    destination: str
    departure_date: date
    return_date: date | None = None
    adults: int
    availability_status: str  # "priced" | "no_price"
    total_price: Decimal | None = None
    currency: str | None = None
    verification_status: VerificationStatus = VerificationStatus.ESTIMATED
    provider_price_status: str | None = None
    observed_at: datetime | None = None
    queried_at: datetime
    raw_payload: dict[str, Any]


class NormalizedCheapestDatesResponse(BaseModel):
    origin: str
    destination: str
    adults: int
    observed_at: datetime | None = None
    queried_at: datetime
    items: list[NormalizedCheapestDateItem]
    raw_payload: dict[str, Any]


class NormalizedFlightSegment(BaseModel):
    marketing_carrier_code: str | None = None
    flight_number: str | None = None
    operating_carrier_name: str | None = None
    departure_airport: str
    departure_time_local: str | None = None
    departure_timezone: str | None = None
    departure_time_utc: datetime | None = None
    arrival_airport: str
    arrival_time_local: str | None = None
    arrival_timezone: str | None = None
    arrival_time_utc: datetime | None = None
    duration_minutes: int | None = None
    aircraft: str | None = None


class NormalizedFlightLeg(BaseModel):
    carrier: str | None = None
    duration_minutes: int | None = None
    stops_count: int = 0
    segments: list[NormalizedFlightSegment]


class NormalizedBaggageSummary(BaseModel):
    """Resumen de equipaje sin inferir pesos ni dimensiones faltantes."""

    personal_item_included: str = "UNKNOWN"
    carry_on_quantity: int | None = None
    carry_on_max_weight_kg: str = "UNKNOWN"
    carry_on_max_dimensions_cm: str = "UNKNOWN"
    checked_quantity: int | None = None
    checked_max_weight_kg: str = "UNKNOWN"
    checked_max_dimensions_cm: str = "UNKNOWN"
    source: str = "ignav_api"


class NormalizedRoundTripOffer(BaseModel):
    ignav_id: str
    origin: str
    destination: str
    departure_date: date
    return_date: date
    adults: int
    total_price: Decimal
    price_per_adult: Decimal | None = None
    currency: str
    verification_status: VerificationStatus
    provider_price_status: str | None = None
    cabin_class: str | None = None
    has_mixed_carriers: bool | None = None
    outbound: NormalizedFlightLeg
    return_leg: NormalizedFlightLeg
    baggage: NormalizedBaggageSummary
    observed_at: datetime | None = None
    queried_at: datetime
    raw_payload: dict[str, Any]


class NormalizedRoundTripResponse(BaseModel):
    origin: str
    destination: str
    departure_date: date
    return_date: date
    adults: int
    observed_at: datetime | None = None
    queried_at: datetime
    offers: list[NormalizedRoundTripOffer]
    raw_payload: dict[str, Any]


class NormalizedBookingLink(BaseModel):
    provider_name: str
    provider_type: str | None = None
    fare_name: str | None = None
    url: str
    legs: list[str] = Field(default_factory=list)
    leg_indexes: list[int] = Field(default_factory=list)


class NormalizedBookingLinksResponse(BaseModel):
    ignav_id: str
    found: bool
    links: list[NormalizedBookingLink]
    queried_at: datetime
    raw_payload: dict[str, Any]
