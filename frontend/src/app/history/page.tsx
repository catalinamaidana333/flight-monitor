"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, PriceHistoryItem } from "@/lib/api";

export default function HistoryPage() {
  const [items, setItems] = useState<PriceHistoryItem[]>([]);
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (origin) params.set("origin", origin);
    if (destination) params.set("destination", destination);
    try {
      const data = await apiFetch<PriceHistoryItem[]>(
        `/api/v1/prices/history?${params.toString()}`
      );
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar historial");
    } finally {
      setLoading(false);
    }
  }, [origin, destination]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const chartData = useMemo(() => {
    return items.map((item) => ({
      label: `${new Date(item.recorded_at).toLocaleDateString("es-AR")} (${item.origin}->${item.destination})`,
      estimated: item.price_type === "ESTIMATED" ? Number(item.total_price) : null,
      verified: item.price_type === "VERIFIED" ? Number(item.total_price) : null,
    }));
  }, [items]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Historial de Precios</h1>
        <p className="text-sm text-slate-600">
          Comparación entre estimaciones diarias (ESTIMATED) y tarifas exactas verificadas
          (VERIFIED).
        </p>
      </div>

      <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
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
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Evolución de precios (USD)</h2>
        {loading ? (
          <p className="mt-4 text-sm text-slate-500">Cargando gráfico...</p>
        ) : chartData.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">
            No hay observaciones históricas registradas todavía.
          </p>
        ) : (
          <div className="mt-4 h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="estimated"
                  name="Estimado (Cheapest Dates)"
                  stroke="#d97706"
                  strokeDasharray="5 5"
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="verified"
                  name="Verificado (Round Trip)"
                  stroke="#059669"
                  strokeWidth={2}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-600">
            <tr>
              <th className="px-4 py-3">Fecha registro</th>
              <th className="px-4 py-3">Ruta</th>
              <th className="px-4 py-3">Fechas viaje</th>
              <th className="px-4 py-3">Tipo</th>
              <th className="px-4 py-3">Total (4 ad.)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((item) => (
              <tr key={item.id}>
                <td className="px-4 py-2 text-xs text-slate-600">
                  {new Date(item.recorded_at).toLocaleString("es-AR")}
                </td>
                <td className="px-4 py-2 font-medium text-slate-900">
                  {item.origin} → {item.destination}
                </td>
                <td className="px-4 py-2 text-xs text-slate-600">
                  {item.departure_date} → {item.return_date ?? "N/A"}
                </td>
                <td className="px-4 py-2">
                  <span
                    className={`rounded px-2 py-0.5 text-xs font-medium ${
                      item.price_type === "VERIFIED"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {item.price_type}
                  </span>
                </td>
                <td className="px-4 py-2 font-semibold text-slate-900">
                  {item.total_price} {item.currency}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
