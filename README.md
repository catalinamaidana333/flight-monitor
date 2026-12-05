# Flight Monitor — Río de Janeiro

Agente de monitoreo de precios de vuelos (Argentina, Paraguay y Brasil -> Río de Janeiro) para 4 adultos, con historial en PostgreSQL, validación exacta mediante Ignav, alertas por Telegram y panel web en Next.js.

## Requisitos locales

- Python 3.14.x
- PostgreSQL 19 (base de datos `flight_monitor`)
- Node.js + npm (para el frontend en Fase 4)
- Git

## Configuración inicial (Fase 0)

1. Copiar `.env.example` a `.env` y completar `IGNAV_API_KEY` y `DATABASE_URL`.
2. Crear y activar el entorno virtual del backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

3. Ejecutar pruebas:

```powershell
pytest
```
