"""Engine / session factory and schema bootstrap."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from tessera.config import get_settings
from tessera.db.models import DEFAULT_METRICS, Base, MetricDef

_settings = get_settings()
_connect_args = {"check_same_thread": False} if _settings.database_url.startswith("sqlite") else {}
engine = create_engine(_settings.database_url, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def init_db() -> None:
    """Create tables and seed the metric registry (idempotent)."""
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        existing = {m.id for m in s.scalars(select(MetricDef)).all()}
        for spec in DEFAULT_METRICS:
            if spec["id"] not in existing:
                s.add(MetricDef(**spec))
        s.commit()


def get_session() -> Iterator[Session]:
    """FastAPI dependency."""
    with SessionLocal() as session:
        yield session
