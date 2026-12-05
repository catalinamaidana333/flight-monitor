"""initial_schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "airports",
        sa.Column("iata_code", sa.String(length=3), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("country", sa.String(length=80), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.PrimaryKeyConstraint("iata_code"),
    )
    op.create_index("ix_airports_role", "airports", ["role"])

    op.create_table(
        "passenger_configurations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("adults", sa.Integer(), nullable=False),
        sa.Column("children", sa.Integer(), nullable=False),
        sa.Column("infants", sa.Integer(), nullable=False),
        sa.Column("cabin_class", sa.String(length=20), nullable=False),
        sa.Column("require_personal_item", sa.Boolean(), nullable=False),
        sa.Column("require_carry_on", sa.Boolean(), nullable=False),
        sa.Column("require_checked_bag", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "search_configs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("budget_total_usd", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("budget_per_adult_usd", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("market", sa.String(length=2), nullable=False),
        sa.Column("window_start_date", sa.Date(), nullable=False),
        sa.Column("window_end_date", sa.Date(), nullable=False),
        sa.Column("preferred_departure_start", sa.Date(), nullable=False),
        sa.Column("preferred_departure_end", sa.Date(), nullable=False),
        sa.Column("preferred_return_start", sa.Date(), nullable=False),
        sa.Column("preferred_return_end", sa.Date(), nullable=False),
        sa.Column("min_stay_days", sa.Integer(), nullable=False),
        sa.Column("max_stay_days", sa.Integer(), nullable=False),
        sa.Column("max_exact_validations", sa.Integer(), nullable=False),
        sa.Column("scheduler_enabled", sa.Boolean(), nullable=False),
        sa.Column("schedule_hour", sa.Integer(), nullable=False),
        sa.Column("schedule_minute", sa.Integer(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("telegram_enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "airlines",
        sa.Column("iata_code", sa.String(length=3), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.PrimaryKeyConstraint("iata_code"),
    )

    op.create_table(
        "search_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_type", sa.String(length=20), nullable=False),
        sa.Column("trigger_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_search_runs_status", "search_runs", ["status"])

    op.create_table(
        "cheapest_date_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("origin", sa.String(length=3), nullable=False),
        sa.Column("destination", sa.String(length=3), nullable=False),
        sa.Column("departure_date", sa.Date(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=True),
        sa.Column("adults", sa.Integer(), nullable=False),
        sa.Column("availability_status", sa.String(length=20), nullable=False),
        sa.Column("total_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("provider_price_status", sa.String(length=30), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("queried_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["search_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cheapest_date_results_run_id", "cheapest_date_results", ["run_id"])
    op.create_index(
        "ix_cheapest_route_dates",
        "cheapest_date_results",
        ["origin", "destination", "departure_date", "return_date"],
    )

    op.create_table(
        "flight_offers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("cheapest_date_result_id", sa.Integer(), nullable=True),
        sa.Column("ignav_id", sa.String(length=128), nullable=False),
        sa.Column("origin", sa.String(length=3), nullable=False),
        sa.Column("destination", sa.String(length=3), nullable=False),
        sa.Column("departure_date", sa.Date(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("adults", sa.Integer(), nullable=False),
        sa.Column("total_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("price_per_adult", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("is_total_group_price", sa.Boolean(), nullable=False),
        sa.Column("taxes_status", sa.String(length=20), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("provider_price_status", sa.String(length=30), nullable=True),
        sa.Column("cabin_class", sa.String(length=30), nullable=True),
        sa.Column("has_mixed_carriers", sa.Boolean(), nullable=True),
        sa.Column("outbound_carrier", sa.String(length=120), nullable=True),
        sa.Column("outbound_duration_minutes", sa.Integer(), nullable=True),
        sa.Column("outbound_stops", sa.Integer(), nullable=False),
        sa.Column("inbound_carrier", sa.String(length=120), nullable=True),
        sa.Column("inbound_duration_minutes", sa.Integer(), nullable=True),
        sa.Column("inbound_stops", sa.Integer(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("queried_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["cheapest_date_result_id"], ["cheapest_date_results.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["search_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_flight_offers_run_id", "flight_offers", ["run_id"])
    op.create_index("ix_flight_offers_cheapest_date_result_id", "flight_offers", ["cheapest_date_result_id"])
    op.create_index("ix_flight_offers_verification_status", "flight_offers", ["verification_status"])
    op.create_index("ix_offers_route_dates", "flight_offers", ["origin", "destination", "departure_date", "return_date"])
    op.create_index("ix_offers_ignav_id", "flight_offers", ["ignav_id"])

    op.create_table(
        "flight_segments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("offer_id", sa.Integer(), nullable=False),
        sa.Column("leg_type", sa.String(length=10), nullable=False),
        sa.Column("segment_order", sa.Integer(), nullable=False),
        sa.Column("airline_code", sa.String(length=3), nullable=True),
        sa.Column("marketing_carrier_code", sa.String(length=10), nullable=True),
        sa.Column("flight_number", sa.String(length=20), nullable=True),
        sa.Column("operating_carrier_name", sa.String(length=120), nullable=True),
        sa.Column("departure_airport", sa.String(length=3), nullable=False),
        sa.Column("departure_time_local", sa.String(length=40), nullable=True),
        sa.Column("departure_timezone", sa.String(length=64), nullable=True),
        sa.Column("departure_time_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arrival_airport", sa.String(length=3), nullable=False),
        sa.Column("arrival_time_local", sa.String(length=40), nullable=True),
        sa.Column("arrival_timezone", sa.String(length=64), nullable=True),
        sa.Column("arrival_time_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("aircraft", sa.String(length=80), nullable=True),
        sa.ForeignKeyConstraint(["airline_code"], ["airlines.iata_code"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["offer_id"], ["flight_offers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_flight_segments_offer_id", "flight_segments", ["offer_id"])

    op.create_table(
        "baggage_allowances",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("offer_id", sa.Integer(), nullable=False),
        sa.Column("segment_id", sa.Integer(), nullable=True),
        sa.Column("passenger_type", sa.String(length=20), nullable=False),
        sa.Column("bag_type", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("max_weight_kg", sa.String(length=20), nullable=False),
        sa.Column("max_dimensions_cm", sa.String(length=40), nullable=False),
        sa.Column("inclusion_status", sa.String(length=20), nullable=False),
        sa.Column("cost_amount", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("cost_currency", sa.String(length=3), nullable=True),
        sa.Column("source", sa.String(length=60), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["offer_id"], ["flight_offers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["segment_id"], ["flight_segments.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_baggage_allowances_offer_id", "baggage_allowances", ["offer_id"])

    op.create_table(
        "booking_links",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("offer_id", sa.Integer(), nullable=False),
        sa.Column("provider_name", sa.String(length=120), nullable=False),
        sa.Column("provider_type", sa.String(length=30), nullable=True),
        sa.Column("fare_name", sa.String(length=80), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("legs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("leg_indexes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["offer_id"], ["flight_offers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_booking_links_offer_id", "booking_links", ["offer_id"])

    op.create_table(
        "price_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("origin", sa.String(length=3), nullable=False),
        sa.Column("destination", sa.String(length=3), nullable=False),
        sa.Column("departure_date", sa.Date(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=True),
        sa.Column("adults", sa.Integer(), nullable=False),
        sa.Column("price_type", sa.String(length=20), nullable=False),
        sa.Column("total_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("price_per_adult", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("source_offer_id", sa.Integer(), nullable=True),
        sa.Column("source_cheapest_id", sa.Integer(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_cheapest_id"], ["cheapest_date_results.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_offer_id"], ["flight_offers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_price_history_route_date",
        "price_history",
        ["origin", "destination", "departure_date", "recorded_at"],
    )

    op.create_table(
        "recommendations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("offer_id", sa.Integer(), nullable=True),
        sa.Column("cheapest_date_result_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["cheapest_date_result_id"], ["cheapest_date_results.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["offer_id"], ["flight_offers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recommendations_offer_id", "recommendations", ["offer_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("dedup_key", sa.String(length=160), nullable=False),
        sa.Column("offer_id", sa.Integer(), nullable=True),
        sa.Column("cheapest_date_result_id", sa.Integer(), nullable=True),
        sa.Column("payload_summary", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["cheapest_date_result_id"], ["cheapest_date_results.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["offer_id"], ["flight_offers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedup_key"),
    )
    op.create_index("ix_notifications_dedup_key", "notifications", ["dedup_key"])


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("recommendations")
    op.drop_table("price_history")
    op.drop_table("booking_links")
    op.drop_table("baggage_allowances")
    op.drop_table("flight_segments")
    op.drop_table("flight_offers")
    op.drop_table("cheapest_date_results")
    op.drop_table("search_runs")
    op.drop_table("airlines")
    op.drop_table("search_configs")
    op.drop_table("passenger_configurations")
    op.drop_table("airports")
