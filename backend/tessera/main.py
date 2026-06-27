"""FastAPI application entrypoint.

Run locally:  uvicorn tessera.main:app --reload
Seed a demo:  python -m tessera.seed_demo   (then GET /effects)
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from tessera.api import effects, forecast, ingest
from tessera.db.session import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Tessera",
    summary="Correlate wearable stress/HRV signals with the people, places and activities in your life.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(effects.router)
app.include_router(forecast.router)
app.include_router(ingest.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}
