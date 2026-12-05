"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  apiFetch,
  formatMinutes,
  formatUnknown,
  OfferDetail,
} from "@/lib/api";

export default function OfferDetailPage() {
  const params = useParams<{ id: string }>();
  const [offer, setOffer] = useState<OfferDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchingLinks, setFetchingLinks] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadOffer = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<OfferDetail>(`/api/v1/offers/${params.id}`);
      setOffer(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar detalle");
    } finally {
      setLoading(false);
    }
  }, [params.id]);

  useEffect(() => {
    void loadOffer();
  }, [loadOffer]);

  async function handleFetchLinks() {
    if (!offer) return;
    setFetchingLinks(true);
    setError(null);
    try {
      await apiFetch("/api/v1/search/booking-links", {
        method: "POST",
        body: JSON.stringify({ offer_id: offer.id }),
      });
      await loadOffer();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudieron obtener enlaces");
    } finally {
      setFetchingLinks(false);
    }
  }

  if (loading) return <p className="text-sm text-slate-500">Cargando detalle...</p>;
  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error}
      </div>
    );
  }
  if (!offer) return null;

  const outboundSegments = offer.segments.filter((s) => s.leg_type === "OUTBOUND");
  const inboundSegments = offer.segments.filter((s) => s.leg_type === "INBOUND");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link href="/results" className="text-xs font-medium text-blue-600 hover:underline">
            ← Volver a Resultados
          </Link>
          <h1 className="mt-1 text-2xl font-bold text-slate-900">
            {offer.origin} → {offer.destination} ({offer.departure_date} al {offer.return_date})
          </h1>
          <p className="text-sm text-slate-600">
            Oferta #{offer.id} · ig_id: <code className="text-xs">{offer.ignav_id}</code>
          </p>
        </div>
        <div className="text-right">
          <div className="text-2xl font-bold text-slate-900">
            {offer.total_price} {offer.currency}
          </div>
          <div className="text-xs text-slate-500">
            {offer.adults} adultos · ~{offer.price_per_adult ?? "No informado"} por adulto ·
            Impuestos: {formatUnknown(offer.taxes_status)}
          </div>
          <span
            className={`mt-1 inline-block rounded px-2 py-0.5 text-xs font-medium ${
              offer.verification_status === "VERIFIED"
                ? "bg-emerald-100 text-emerald-800"
                : "bg-amber-100 text-amber-800"
            }`}
          >
            {offer.verification_status}
          </span>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {[
          { title: "Tramo de Ida", segs: outboundSegments, dur: offer.outbound_duration_minutes },
          { title: "Tramo de Vuelta", segs: inboundSegments, dur: offer.inbound_duration_minutes },
        ].map((leg) => (
          <section
            key={leg.title}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-base font-semibold text-slate-900">
              {leg.title} ({formatMinutes(leg.dur)})
            </h2>
            {leg.segs.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">Sin segmentos informados.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {leg.segs.map((seg) => (
                  <li
                    key={`${seg.leg_type}-${seg.segment_order}`}
                    className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-sm"
                  >
                    <div className="flex justify-between font-medium text-slate-900">
                      <span>
                        {seg.departure_airport} → {seg.arrival_airport}
                      </span>
                      <span>
                        {seg.marketing_carrier_code ?? ""} {seg.flight_number ?? ""}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-slate-600">
                      Aerolínea: {seg.operating_carrier_name ?? "No informado"} · Aeronave:{" "}
                      {seg.aircraft ?? "No informado"} · Duración: {formatMinutes(seg.duration_minutes)}
                    </div>
                    <div className="mt-1 text-xs text-slate-500">
                      Salida local: {seg.departure_time_local ?? "No informado"} · Llegada local:{" "}
                      {seg.arrival_time_local ?? "No informado"}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">
          Equipaje (datos sin suposiciones)
        </h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          {offer.baggage_allowances.map((bag) => (
            <div key={bag.bag_type} className="rounded-lg border border-slate-200 p-3 text-sm">
              <div className="font-semibold text-slate-900">{bag.bag_type}</div>
              <div className="mt-1 text-xs text-slate-700">
                Cantidad: {bag.quantity != null ? bag.quantity : "No informado"}
              </div>
              <div className="text-xs text-slate-700">
                Estado: {formatUnknown(bag.inclusion_status)}
              </div>
              <div className="text-xs text-slate-700">
                Peso máx (kg): {formatUnknown(bag.max_weight_kg)}
              </div>
              <div className="text-xs text-slate-700">
                Dimensiones (cm): {formatUnknown(bag.max_dimensions_cm)}
              </div>
              <div className="mt-1 text-[11px] text-slate-400">Fuente: {bag.source}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-base font-semibold text-slate-900">Enlaces de Reserva</h2>
          <button
            onClick={handleFetchLinks}
            disabled={fetchingLinks}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {fetchingLinks ? "Consultando Ignav..." : "Actualizar enlaces"}
          </button>
        </div>
        {offer.booking_links.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">
            No hay enlaces guardados para esta oferta todavía.
          </p>
        ) : (
          <ul className="mt-3 space-y-2">
            {offer.booking_links.map((link) => (
              <li
                key={link.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-sm"
              >
                <div>
                  <span className="font-medium text-slate-900">{link.provider_name}</span>{" "}
                  <span className="text-xs text-slate-500">
                    ({link.provider_type ?? "desconocido"} · {link.fare_name ?? "tarifa estándar"})
                  </span>
                </div>
                <a
                  href={link.url}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                >
                  Continuar reserva ↗
                </a>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
