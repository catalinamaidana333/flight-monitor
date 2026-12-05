from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # En Fase 3 se integrará aquí el ciclo de vida del scheduler.
    yield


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
