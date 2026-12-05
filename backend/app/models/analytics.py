from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PriceHistory(Base):
    """Serie histórica de precios estimados y verificados (nunca se sobrescribe)."""

    __tablename__ = "price_history"
    __table_args__ = (
        Index("ix_price_history_route_date", "origin", "destination", "departure_date", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    origin: Mapped[str] = mapped_column(String(3), nullable=False)
    destination: Mapped[str] = mapped_column(String(3), nullable=False)
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    return_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    adults: Mapped[int] = mapped_column(Integer, nullable=False)
    price_type: Mapped[str] = mapped_column(String(20), nullable=False)  # ESTIMATED | VERIFIED
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    price_per_adult: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False)
    source_offer_id: Mapped[int | None] = mapped_column(
        ForeignKey("flight_offers.id", ondelete="SET NULL"), nullable=True
    )
    source_cheapest_id: Mapped[int | None] = mapped_column(
        ForeignKey("cheapest_date_results.id", ondelete="SET NULL"), nullable=True
    )
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Recommendation(Base):
    """Recomendaciones determinísticas generadas sobre ofertas verificadas."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    offer_id: Mapped[int | None] = mapped_column(
        ForeignKey("flight_offers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    cheapest_date_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("cheapest_date_results.id", ondelete="CASCADE"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)  # BUY_CHECK | WAIT | MONITOR | IGNORE
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Notification(Base):
    """Registro de alertas enviadas (con dedup_key para evitar duplicados)."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(20), default="TELEGRAM", nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    offer_id: Mapped[int | None] = mapped_column(ForeignKey("flight_offers.id", ondelete="SET NULL"), nullable=True)
    cheapest_date_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("cheapest_date_results.id", ondelete="SET NULL"), nullable=True
    )
    payload_summary: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)  # PENDING | SENT | FAILED
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
