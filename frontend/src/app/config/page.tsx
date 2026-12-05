"use client";

import { useEffect, useState } from "react";
import { apiFetch, FullConfig } from "@/lib/api";

export default function ConfigPage() {
  const [config, setConfig] = useState<FullConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<FullConfig>("/api/v1/config")
      .then(setConfig)
      .catch((err) => setError(err instanceof Error ? err.message : "Error al cargar"))
      .finally(() => setLoading(false));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!config) return;
    if (config.search_config.window_start_date > config.search_config.window_end_date) {
      setError("La fecha de inicio de ventana debe ser menor o igual a la fecha de fin.");
      return;
    }
    if (config.search_config.min_stay_days > config.search_config.max_stay_days) {
      setError("La estadía mínima no puede superar a la estadía máxima.");
      return;
    }
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<FullConfig>("/api/v1/config", {
        method: "PUT",
        body: JSON.stringify({
          search_config: config.search_config,
          passenger_config: config.passenger_config,
          airports: config.airports.map((a) => ({
            iata_code: a.iata_code,
            is_active: a.is_active,
          })),
        }),
      });
      setConfig(updated);
      setMessage("Configuración guardada correctamente.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al guardar");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-sm text-slate-500">Cargando configuración...</p>;
  if (!config) return null;

  return (
    <form onSubmit={handleSave} className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Configuración del Agente</h1>
          <p className="text-sm text-slate-600">
            Ajustá presupuesto, pasajeros, aeropuertos activos, ventana de fechas y scheduler.
          </p>
        </div>
        <button
          type="submit"
          disabled={saving}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {saving ? "Guardando..." : "Guardar cambios"}
        </button>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Presupuesto y Scheduler</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-700">
              Presupuesto total (USD)
              <input
                type="number"
                value={config.search_config.budget_total_usd}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      budget_total_usd: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Máx. validaciones exactas
              <input
                type="number"
                min={1}
                max={50}
                value={config.search_config.max_exact_validations}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      max_exact_validations: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Inicio ventana
              <input
                type="date"
                value={config.search_config.window_start_date}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      window_start_date: e.target.value,
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Fin ventana
              <input
                type="date"
                value={config.search_config.window_end_date}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      window_end_date: e.target.value,
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Estadía mínima (días)
              <input
                type="number"
                min={1}
                max={365}
                value={config.search_config.min_stay_days}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      min_stay_days: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Estadía máxima (días)
              <input
                type="number"
                min={1}
                max={365}
                value={config.search_config.max_stay_days}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      max_stay_days: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Hora scheduler (0-23)
              <input
                type="number"
                min={0}
                max={23}
                value={config.search_config.schedule_hour}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      schedule_hour: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Minuto scheduler (0-59)
              <input
                type="number"
                min={0}
                max={59}
                value={config.search_config.schedule_minute}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      schedule_minute: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
          </div>
          <div className="flex flex-wrap gap-4 pt-2 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.search_config.scheduler_enabled}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      scheduler_enabled: e.target.checked,
                    },
                  })
                }
              />
              Scheduler automático activo
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.search_config.telegram_enabled}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    search_config: {
                      ...config.search_config,
                      telegram_enabled: e.target.checked,
                    },
                  })
                }
              />
              Alertas Telegram activas
            </label>
          </div>
        </section>

        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Pasajeros y Equipaje</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-700">
              Adultos
              <input
                type="number"
                min={1}
                max={9}
                value={config.passenger_config.adults}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    passenger_config: {
                      ...config.passenger_config,
                      adults: Number(e.target.value),
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Cabina
              <input
                type="text"
                value={config.passenger_config.cabin_class}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    passenger_config: {
                      ...config.passenger_config,
                      cabin_class: e.target.value,
                    },
                  })
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
          </div>
          <div className="flex flex-col gap-2 pt-2 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.passenger_config.require_personal_item}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    passenger_config: {
                      ...config.passenger_config,
                      require_personal_item: e.target.checked,
                    },
                  })
                }
              />
              Requiere artículo personal
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.passenger_config.require_carry_on}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    passenger_config: {
                      ...config.passenger_config,
                      require_carry_on: e.target.checked,
                    },
                  })
                }
              />
              Requiere equipaje de cabina (carry-on)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.passenger_config.require_checked_bag}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    passenger_config: {
                      ...config.passenger_config,
                      require_checked_bag: e.target.checked,
                    },
                  })
                }
              />
              Requiere equipaje despachado
            </label>
          </div>
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Aeropuertos de Origen y Destino</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {config.airports.map((airport) => (
            <label
              key={airport.iata_code}
              className="flex items-start gap-2 rounded-lg border border-slate-200 p-3 text-sm"
            >
              <input
                type="checkbox"
                checked={airport.is_active}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    airports: config.airports.map((a) =>
                      a.iata_code === airport.iata_code
                        ? { ...a, is_active: e.target.checked }
                        : a
                    ),
                  })
                }
                className="mt-1"
              />
              <div>
                <div className="font-semibold text-slate-900">
                  {airport.iata_code} · {airport.city}
                </div>
                <div className="text-xs text-slate-500">
                  {airport.country} ({airport.role})
                </div>
              </div>
            </label>
          ))}
        </div>
      </section>
    </form>
  );
}
