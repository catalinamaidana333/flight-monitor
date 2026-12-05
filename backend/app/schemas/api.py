from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    database: str
    ignav_configured: bool


class AirportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    iata_code: str
    name: str
    city: str
    country: str
    role: str
    is_active: bool


class AirportToggleIn(BaseModel):
    iata_code: str = Field(min_length=3, max_length=3)
    is_active: bool


class PassengerConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    adults: int
    children: int
    infants: int
    cabin_class: str
    require_personal_item: bool
    require_carry_on: bool
    require_checked_bag: bool


class PassengerConfigUpdate(BaseModel):
    adults: int = Field(default=4, ge=1, le=9)
    children: int = Field(default=0, ge=0, le=8)
    infants: int = Field(default=0, ge=0, le=8)
    cabin_class: str = "economy"
    require_personal_item: bool = True
    require_carry_on: bool = True
    require_checked_bag: bool = False


class SearchConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    budget_total_usd: Decimal
    budget_per_adult_usd: Decimal
    market: str
    window_start_date: date
    window_end_date: date
    preferred_departure_start: date
    preferred_departure_end: date
    preferred_return_start: date
    preferred_return_end: date
    min_stay_days: int
    max_stay_days: int
    max_exact_validations: int
    scheduler_enabled: bool
    schedule_hour: int
    schedule_minute: int
    timezone: str
    telegram_enabled: bool


class SearchConfigUpdate(BaseModel):
    budget_total_usd: Decimal | None = Field(default=None, gt=0)
    budget_per_adult_usd: Decimal | None = Field(default=None, gt=0)
    market: str | None = Field(default=None, min_length=2, max_length=2)
    window_start_date: date | None = None
    window_end_date: date | None = None
    preferred_departure_start: date | None = None
    preferred_departure_end: date | None = None
    preferred_return_start: date | None = None
    preferred_return_end: date | None = None
    min_stay_days: int | None = Field(default=None, ge=1, le=365)
    max_stay_days: int | None = Field(default=None, ge=1, le=365)
    max_exact_validations: int | None = Field(default=None, ge=1, le=50)
    scheduler_enabled: bool | None = None
    schedule_hour: int | None = Field(default=None, ge=0, le=23)
    schedule_minute: int | None = Field(default=None, ge=0, le=59)
    timezone: str | None = None
    telegram_enabled: bool | None = None


class FullConfigResponse(BaseModel):
    search_config: SearchConfigOut
    passenger_config: PassengerConfigOut
    airports: list[AirportOut]


class FullConfigUpdateRequest(BaseModel):
    search_config: SearchConfigUpdate | None = None
    passenger_config: PassengerConfigUpdate | None = None
    airports: list[AirportToggleIn] | None = None


class SearchRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_type: str
    trigger_type: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    summary: dict[str, Any] | None
    error_message: str | None


class SegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    leg_type: str
    segment_order: int
    marketing_carrier_code: str | None
    flight_number: str | None
    operating_carrier_name: str | None
    departure_airport: str
    departure_time_local: str | None
    departure_timezone: str | None
    arrival_airport: str
    arrival_time_local: str | None
    arrival_timezone: str | None
    duration_minutes: int | None
    aircraft: str | None


class BaggageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    bag_type: str
    quantity: int | None
    max_weight_kg: str
    max_dimensions_cm: str
    inclusion_status: str
    cost_amount: Decimal | None
    cost_currency: str | None
    source: str
    verified_at: datetime


class BookingLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider_name: str
    provider_type: str | None
    fare_name: str | None
    url: str
    legs: list[str]
    fetched_at: datetime


class OfferSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    ignav_id: str
    origin: str
    destination: str
    departure_date: date
    return_date: date
    adults: int
    total_price: Decimal
    price_per_adult: Decimal | None
    currency: str
    verification_status: str
    cabin_class: str | None
    has_mixed_carriers: bool | None
    outbound_carrier: str | None
    outbound_duration_minutes: int | None
    outbound_stops: int
    inbound_carrier: str | None
    inbound_duration_minutes: int | None
    inbound_stops: int
    queried_at: datetime
    baggage_allowances: list[BaggageOut] = []
    booking_links: list[BookingLinkOut] = []


class OfferDetailOut(OfferSummaryOut):
    segments: list[SegmentOut] = []
    taxes_status: str
    observed_at: datetime | None


class PriceHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    origin: str
    destination: str
    departure_date: date
    return_date: date | None
    adults: int
    price_type: str
    total_price: Decimal
    price_per_adult: Decimal | None
    currency: str
    verification_status: str
    recorded_at: datetime


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    offer_id: int | None
    cheapest_date_result_id: int | None
    code: str
    title: str
    message: str
    action: str
    created_at: datetime
