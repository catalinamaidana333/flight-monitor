"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiFetch, formatMinutes, formatUnknown, OfferSummary } from "@/lib/api";

export default function ResultsPage() {
  const [offers, setOffers] = useState<OfferSummary[]>([]);
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [departureDate, setDepartureDate] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [airline, setAirline] = useState("");
  const [status, setStatus] = useState("");
  const [diversifyDates, setDiversifyDates] = useState(true);
  const [respectWindow, setRespectWindow] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOffers = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (origin) params.set("origin", origin);
    if (destination) params.set("destination", destination);
    if (departureDate) params.set("departure_date", departureDate);
    if (maxPrice) params.set("max_price", maxPrice);
    if (airline) params.set("airline", airline);
    if (status) params.set("verification_status", status);
    params.set("diversify_dates", String(diversifyDates));
    params.set("max_per_date", "3");
    params.set("respect_config_window", String(respectWindow));
    try {
      const data = await apiFetch<OfferSummary[]>(`/api/v1/offers?${params.toString()}`);
      setOffers(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar ofertas");
    } finally {
      setLoading(false);
    }
  }, [origin, destination, departureDate, maxPrice, airline, status, diversifyDates, respectWindow]);

  useEffect(() => {
    void loadOffers();
  }, [loadOffers]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Resultados de Ofertas</h1>
        <p className="text-sm text-slate-600">
          Precios totales para el grupo de pasajeros configurado. Los campos faltantes de equipaje se
          muestran como No informado.
        </p>
      </div>

      <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-5">
        <select
          value={origin}
          onChange={(e) => setOrigin(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Todos los orígenes</option>
          {["CNQ", "RES", "AEP", "EZE", "ASU", "AGT", "IGU"].map((code) => (
            <option key={code} value={code}>
              {code}
            </option>
          ))}
        </select>

        <select
          value={destination}
          onChange={(e) => setDestination(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Todos los destinos</option>
          <option value="GIG">GIG (Galeão)</option>
          <option value="SDU">SDU (Santos Dumont)</option>
        </select>

        <input
          type="number"
          placeholder="Precio máx (USD)"
          value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />

        <input
          type="text"
          placeholder="Aerolínea (ej. LATAM)"
          value={airline}
          onChange={(e) => setAirline(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />

        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Todos los estados</option>
          <option value="VERIFIED">VERIFIED</option>
          <option value="ESTIMATED">ESTIMATED</option>
        </select>

        <input
          type="date"
          value={departureDate}
          onChange={(e) => setDepartureDate(e.target.value)}
          aria-label="Fecha de salida"
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      <div className="flex flex-wrap gap-4 text-sm text-slate-700">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={diversifyDates}
            onChange={(e) => setDiversifyDates(e.target.checked)}
          />
          Mostrar variedad de fechas (máx. 3 ofertas por combinación)
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={respectWindow}
            onChange={(e) => setRespectWindow(e.target.checked)}
          />
          Solo ofertas dentro de la ventana y estadía configurada
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-600">
            <tr>
              <th className="px-4 py-3">Ruta / Fechas</th>
              <th className="px-4 py-3">Estado</th>
              <th className="px-4 py-3">Precio Total (4 ad.)</th>
              <th className="px-4 py-3">Aerolíneas / Escalas</th>
              <th className="px-4 py-3">Equipaje</th>
              <th className="px-4 py-3">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  Cargando ofertas...
                </td>
              </tr>
            ) : offers.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No se encontraron ofertas con los filtros actuales.
                </td>
              </tr>
            ) : (
              offers.map((offer) => {
                const carryOn = offer.baggage_allowances.find(
                  (b) => b.bag_type === "CARRY_ON"
                );
                const firstLink = offer.booking_links[0];
                return (
                  <tr key={offer.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">
                        {offer.origin} → {offer.destination}
                      </div>
                      <div className="text-xs text-slate-500">
                        {offer.departure_date} al {offer.return_date} (
                        {Math.round(
                          (new Date(offer.return_date).getTime() -
                            new Date(offer.departure_date).getTime()) /
                            86400000
                        )}{" "}
                        días)
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${
                          offer.verification_status === "VERIFIED"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {offer.verification_status}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-bold text-slate-900">
                        {offer.total_price} {offer.currency}
                      </div>
                      <div className="text-xs text-slate-500">
                        ~{offer.price_per_adult ?? "No informado"} / adulto
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      <div>
                        Ida: {offer.outbound_carrier ?? "No informado"} ({offer.outbound_stops}{" "}
                        esc., {formatMinutes(offer.outbound_duration_minutes)})
                      </div>
                      <div>
                        Vuelta: {offer.inbound_carrier ?? "No informado"} ({offer.inbound_stops}{" "}
                        esc., {formatMinutes(offer.inbound_duration_minutes)})
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      <div>
                        Cabina: {carryOn?.quantity != null ? `${carryOn.quantity} pieza(s)` : "No informado"}
                      </div>
                      <div className="text-slate-500">
                        Peso/Med.: {formatUnknown(carryOn?.max_weight_kg)}
                      </div>
                    </td>
                    <td className="px-4 py-3 space-y-1">
                      <div>
                        <Link
                          href={`/offers/${offer.id}`}
                          className="text-xs font-medium text-blue-600 hover:underline"
                        >
                          Ver detalle
                        </Link>
                      </div>
                      {firstLink && (
                        <div>
                          <a
                            href={firstLink.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-xs font-medium text-emerald-700 hover:underline"
                          >
                            Ir a {firstLink.provider_name} ↗
                          </a>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
