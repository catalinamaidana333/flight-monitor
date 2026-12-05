from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Airport(Base):
    """Aeropuertos de origen y destino configurables."""

    __tablename__ = "airports"

    iata_code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    country: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # ORIGIN | DESTINATION
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PassengerConfiguration(Base):
    """Configuración de pasajeros y requisitos de equipaje."""

    __tablename__ = "passenger_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    adults: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    children: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    infants: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cabin_class: Mapped[str] = mapped_column(String(20), default="economy", nullable=False)
    require_personal_item: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_carry_on: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_checked_bag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SearchConfig(Base):
    """Parámetros globales de búsqueda, presupuesto, ventana de fechas y scheduler."""

    __tablename__ = "search_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    budget_total_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("800.00"), nullable=False)
    budget_per_adult_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("200.00"), nullable=False)
    market: Mapped[str] = mapped_column(String(2), default="US", nullable=False)
    window_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    window_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    preferred_departure_start: Mapped[date] = mapped_column(Date, nullable=False)
    preferred_departure_end: Mapped[date] = mapped_column(Date, nullable=False)
    preferred_return_start: Mapped[date] = mapped_column(Date, nullable=False)
    preferred_return_end: Mapped[date] = mapped_column(Date, nullable=False)
    min_stay_days: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    max_stay_days: Mapped[int] = mapped_column(Integer, default=16, nullable=False)
    max_exact_validations: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    scheduler_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    schedule_hour: Mapped[int] = mapped_column(Integer, default=9, nullable=False)
    schedule_minute: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Argentina/Cordoba", nullable=False)
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
