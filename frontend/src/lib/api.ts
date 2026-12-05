export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export interface Airport {
  iata_code: string;
  name: string;
  city: string;
  country: string;
  role: "ORIGIN" | "DESTINATION";
  is_active: boolean;
}

export interface SearchConfig {
  budget_total_usd: string | number;
  budget_per_adult_usd: string | number;
  market: string;
  window_start_date: string;
  window_end_date: string;
  preferred_departure_start: string;
  preferred_departure_end: string;
  preferred_return_start: string;
  preferred_return_end: string;
  min_stay_days: number;
  max_stay_days: number;
  max_exact_validations: number;
  scheduler_enabled: boolean;
  schedule_hour: number;
  schedule_minute: number;
  timezone: string;
  telegram_enabled: boolean;
}

export interface PassengerConfig {
  adults: number;
  children: number;
  infants: number;
  cabin_class: string;
  require_personal_item: boolean;
  require_carry_on: boolean;
  require_checked_bag: boolean;
}

export interface FullConfig {
  search_config: SearchConfig;
  passenger_config: PassengerConfig;
  airports: Airport[];
}

export interface SearchRun {
  id: number;
  run_type: string;
  trigger_type: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  summary: Record<string, unknown> | null;
  error_message: string | null;
}

export interface BaggageAllowance {
  bag_type: string;
  quantity: number | null;
  max_weight_kg: string;
  max_dimensions_cm: string;
  inclusion_status: string;
  cost_amount: string | number | null;
  cost_currency: string | null;
  source: string;
  verified_at: string;
}

export interface BookingLink {
  id: number;
  provider_name: string;
  provider_type: string | null;
  fare_name: string | null;
  url: string;
  legs: string[];
  fetched_at: string;
}

export interface FlightSegment {
  leg_type: string;
  segment_order: number;
  marketing_carrier_code: string | null;
  flight_number: string | null;
  operating_carrier_name: string | null;
  departure_airport: string;
  departure_time_local: string | null;
  departure_timezone: string | null;
  arrival_airport: string;
  arrival_time_local: string | null;
  arrival_timezone: string | null;
  duration_minutes: number | null;
  aircraft: string | null;
}

export interface OfferSummary {
  id: number;
  run_id: number;
  ignav_id: string;
  origin: string;
  destination: string;
  departure_date: string;
  return_date: string;
  adults: number;
  total_price: string | number;
  price_per_adult: string | number | null;
  currency: string;
  verification_status: string;
  cabin_class: string | null;
  has_mixed_carriers: boolean | null;
  outbound_carrier: string | null;
  outbound_duration_minutes: number | null;
  outbound_stops: number;
  inbound_carrier: string | null;
  inbound_duration_minutes: number | null;
  inbound_stops: number;
  queried_at: string;
  baggage_allowances: BaggageAllowance[];
  booking_links: BookingLink[];
}

export interface OfferDetail extends OfferSummary {
  segments: FlightSegment[];
  taxes_status: string;
  observed_at: string | null;
}

export interface PriceHistoryItem {
  id: number;
  origin: string;
  destination: string;
  departure_date: string;
  return_date: string | null;
  adults: number;
  price_type: "ESTIMATED" | "VERIFIED";
  total_price: string | number;
  price_per_adult: string | number | null;
  currency: string;
  verification_status: string;
  recorded_at: string;
}

export interface RecommendationItem {
  id: number;
  offer_id: number | null;
  cheapest_date_result_id: number | null;
  code: string;
  title: string;
  message: string;
  action: string;
  created_at: string;
}

export interface DailyReport {
  budget_total_usd: number;
  last_run: SearchRun | null;
  best_estimated_price: number | null;
  best_verified_price: number | null;
  verified_within_budget_count: number;
  total_offers: number;
}

export interface SchedulerStatus {
  running: boolean;
  job_scheduled: boolean;
  next_run_time: string | null;
  scheduler_enabled: boolean;
  schedule_hour: number;
  schedule_minute: number;
  timezone: string;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Error ${res.status}: ${text || res.statusText}`);
  }
  return (await res.json()) as T;
}

export function formatUnknown(value: string | null | undefined): string {
  if (!value || value === "UNKNOWN") {
    return "No informado";
  }
  return value;
}

export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes == null) return "No informado";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return `${h}h ${m}m`;
}
