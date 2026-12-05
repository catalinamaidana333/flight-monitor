from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router
from app.scheduler.runner import shutdown_scheduler, start_scheduler

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("DISABLE_SCHEDULER") != "1":
        try:
            start_scheduler()
        except Exception as exc:
            logger.warning("No se pudo iniciar el scheduler al arrancar: %s", exc)
    yield
    shutdown_scheduler()


app = FastAPI(
    title="Flight Monitor API",
    version="0.1.0",
    description="API de monitoreo de vuelos a Río de Janeiro para 4 adultos",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router)
