"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  apiFetch,
  DailyReport,
  RecommendationItem,
  SchedulerStatus,
} from "@/lib/api";

export default function DashboardPage() {
  const [report, setReport] = useState<DailyReport | null>(null);
  const [scheduler, setScheduler] = useState<SchedulerStatus | null>(null);
  const [recs, setRecs] = useState<RecommendationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [rep, sched, recList] = await Promise.all([
        apiFetch<DailyReport>("/api/v1/reports/daily"),
        apiFetch<SchedulerStatus>("/api/v1/scheduler/status"),
        apiFetch<RecommendationItem[]>("/api/v1/recommendations?limit=8"),
      ]);
      setReport(rep);
      setScheduler(sched);
      setRecs(recList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar el dashboard");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleRunFull() {
    setRunning(true);
    setError(null);
    try {
      await apiFetch("/api/v1/search/run-full", { method: "POST" });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al ejecutar monitoreo");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard de Monitoreo</h1>
          <p className="text-sm text-slate-600">
            Objetivo: 4 adultos en económica · Presupuesto total USD{" "}
            {report?.budget_total_usd ?? 800}
          </p>
        </div>
        <button
          onClick={handleRunFull}
          disabled={running}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {running ? "Ejecutando monitoreo..." : "Ejecutar monitoreo ahora"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Cargando estado...</p>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium uppercase text-slate-500">
                Mejor estimado (Cheapest Dates)
              </p>
              <p className="mt-2 text-2xl font-bold text-amber-700">
                {report?.best_estimated_price != null
                  ? `USD ${report.best_estimated_price}`
                  : "Sin datos"}
              </p>
              <span className="mt-1 inline-block rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                ESTIMATED (no confirmado)
              </span>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium uppercase text-slate-500">
                Mejor tarifa verificada
              </p>
              <p className="mt-2 text-2xl font-bold text-emerald-700">
                {report?.best_verified_price != null
                  ? `USD ${report.best_verified_price}`
                  : "Sin datos"}
              </p>
              <span className="mt-1 inline-block rounded bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
                VERIFIED (al consultar)
              </span>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium uppercase text-slate-500">
                Ofertas dentro del presupuesto
              </p>
              <p className="mt-2 text-2xl font-bold text-slate-900">
                {report?.verified_within_budget_count ?? 0}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Total ofertas guardadas: {report?.total_offers ?? 0}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium uppercase text-slate-500">
                Próxima ejecución programada
              </p>
              <p className="mt-2 text-sm font-semibold text-slate-900">
                {scheduler?.scheduler_enabled
                  ? scheduler.next_run_time
                    ? new Date(scheduler.next_run_time).toLocaleString("es-AR")
                    : `${String(scheduler.schedule_hour).padStart(2, "0")}:${String(
                        scheduler.schedule_minute
                      ).padStart(2, "0")}`
                  : "Desactivado"}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {scheduler?.timezone ?? "America/Argentina/Cordoba"}
              </p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">Última ejecución</h2>
              {report?.last_run ? (
                <div className="mt-3 space-y-2 text-sm text-slate-700">
                  <p>
                    <span className="font-medium">ID:</span> #{report.last_run.id} ·{" "}
                    <span className="font-medium">Tipo:</span> {report.last_run.run_type} (
                    {report.last_run.trigger_type})
                  </p>
                  <p>
                    <span className="font-medium">Estado:</span> {report.last_run.status}
                  </p>
                  <p>
                    <span className="font-medium">Inicio:</span>{" "}
                    {new Date(report.last_run.started_at).toLocaleString("es-AR")}
                  </p>
                  {report.last_run.summary && (
                    <pre className="overflow-x-auto rounded bg-slate-50 p-2 text-xs text-slate-700">
                      {JSON.stringify(report.last_run.summary, null, 2)}
                    </pre>
                  )}
                </div>
              ) : (
                <p className="mt-3 text-sm text-slate-500">
                  Todavía no hay ejecuciones registradas.
                </p>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  Últimas recomendaciones
                </h2>
                <Link href="/results" className="text-xs font-medium text-blue-600 hover:underline">
                  Ver ofertas →
                </Link>
              </div>
              {recs.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">
                  No hay recomendaciones generadas todavía.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {recs.map((rec) => (
                    <li
                      key={rec.id}
                      className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-sm"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-900">{rec.title}</span>
                        <span className="rounded bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-700">
                          {rec.action}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-600">{rec.message}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
