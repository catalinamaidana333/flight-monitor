from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType


class Airline(Base):
    """Catálogo de aerolíneas por código IATA."""

    __tablename__ = "airlines"

    iata_code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)


class SearchRun(Base):
    """Registro de cada ejecución manual o programada del monitoreo."""

    __tablename__ = "search_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_type: Mapped[str] = mapped_column(String(20), nullable=False)  # DISCOVERY | VALIDATION | FULL
    trigger_type: Mapped[str] = mapped_column(String(20), nullable=False)  # MANUAL | SCHEDULED
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # RUNNING | COMPLETED | PARTIAL | FAILED
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    cheapest_dates: Mapped[list["CheapestDateResult"]] = relationship(back_populates="run")
    offers: Mapped[list["FlightOffer"]] = relationship(back_populates="run")


class CheapestDateResult(Base):
    """Resultado de Cheapest Dates (siempre ESTIMATED)."""

    __tablename__ = "cheapest_date_results"
    __table_args__ = (
        Index("ix_cheapest_route_dates", "origin", "destination", "departure_date", "return_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("search_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    origin: Mapped[str] = mapped_column(String(3), nullable=False)
    destination: Mapped[str] = mapped_column(String(3), nullable=False)
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    return_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    adults: Mapped[int] = mapped_column(Integer, nullable=False)
    availability_status: Mapped[str] = mapped_column(String(20), nullable=False)  # priced | no_price
    total_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(20), default="ESTIMATED", nullable=False)
    provider_price_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    queried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)

    run: Mapped["SearchRun"] = relationship(back_populates="cheapest_dates")
    validated_offers: Mapped[list["FlightOffer"]] = relationship(back_populates="cheapest_date_result")


class FlightOffer(Base):
    """Oferta exacta obtenida desde Round Trip Fares."""

    __tablename__ = "flight_offers"
    __table_args__ = (
        Index("ix_offers_route_dates", "origin", "destination", "departure_date", "return_date"),
        Index("ix_offers_ignav_id", "ignav_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("search_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    cheapest_date_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("cheapest_date_results.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ignav_id: Mapped[str] = mapped_column(String(128), nullable=False)
    origin: Mapped[str] = mapped_column(String(3), nullable=False)
    destination: Mapped[str] = mapped_column(String(3), nullable=False)
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    return_date: Mapped[date] = mapped_column(Date, nullable=False)
    adults: Mapped[int] = mapped_column(Integer, nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    price_per_adult: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    is_total_group_price: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    taxes_status: Mapped[str] = mapped_column(String(20), default="UNKNOWN", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # VERIFIED | ESTIMATED | UNKNOWN
    provider_price_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    cabin_class: Mapped[str | None] = mapped_column(String(30), nullable=True)
    has_mixed_carriers: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    outbound_carrier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    outbound_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outbound_stops: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    inbound_carrier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    inbound_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inbound_stops: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    queried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)

    run: Mapped["SearchRun"] = relationship(back_populates="offers")
    cheapest_date_result: Mapped["CheapestDateResult | None"] = relationship(back_populates="validated_offers")
    segments: Mapped[list["FlightSegment"]] = relationship(
        back_populates="offer", cascade="all, delete-orphan", order_by="FlightSegment.leg_type, FlightSegment.segment_order"
    )
    baggage_allowances: Mapped[list["BaggageAllowance"]] = relationship(
        back_populates="offer", cascade="all, delete-orphan"
    )
    booking_links: Mapped[list["BookingLink"]] = relationship(
        back_populates="offer", cascade="all, delete-orphan"
    )


class FlightSegment(Base):
    """Segmentos individuales de ida y vuelta de una oferta."""

    __tablename__ = "flight_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("flight_offers.id", ondelete="CASCADE"), nullable=False, index=True)
    leg_type: Mapped[str] = mapped_column(String(10), nullable=False)  # OUTBOUND | INBOUND
    segment_order: Mapped[int] = mapped_column(Integer, nullable=False)
    airline_code: Mapped[str | None] = mapped_column(ForeignKey("airlines.iata_code", ondelete="SET NULL"), nullable=True)
    marketing_carrier_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    flight_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    operating_carrier_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    departure_airport: Mapped[str] = mapped_column(String(3), nullable=False)
    departure_time_local: Mapped[str | None] = mapped_column(String(40), nullable=True)
    departure_timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    departure_time_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrival_airport: Mapped[str] = mapped_column(String(3), nullable=False)
    arrival_time_local: Mapped[str | None] = mapped_column(String(40), nullable=True)
    arrival_timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    arrival_time_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aircraft: Mapped[str | None] = mapped_column(String(80), nullable=True)

    offer: Mapped["FlightOffer"] = relationship(back_populates="segments")


class BaggageAllowance(Base):
    """Condiciones de equipaje por oferta, sin inferir pesos ni dimensiones."""

    __tablename__ = "baggage_allowances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("flight_offers.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_id: Mapped[int | None] = mapped_column(ForeignKey("flight_segments.id", ondelete="SET NULL"), nullable=True)
    passenger_type: Mapped[str] = mapped_column(String(20), default="ADULT", nullable=False)
    bag_type: Mapped[str] = mapped_column(String(20), nullable=False)  # PERSONAL_ITEM | CARRY_ON | CHECKED
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_weight_kg: Mapped[str] = mapped_column(String(20), default="UNKNOWN", nullable=False)
    max_dimensions_cm: Mapped[str] = mapped_column(String(40), default="UNKNOWN", nullable=False)
    inclusion_status: Mapped[str] = mapped_column(String(20), default="UNKNOWN", nullable=False)  # INCLUDED | ADDITIONAL | UNKNOWN
    cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    cost_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    source: Mapped[str] = mapped_column(String(60), default="ignav_api", nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    offer: Mapped["FlightOffer"] = relationship(back_populates="baggage_allowances")


class BookingLink(Base):
    """Enlaces de reserva obtenidos desde Fares Booking Links."""

    __tablename__ = "booking_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("flight_offers.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fare_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    legs: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    leg_indexes: Mapped[list[int]] = mapped_column(JSONType, default=list, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    offer: Mapped["FlightOffer"] = relationship(back_populates="booking_links")
