"""Shared fixtures: an isolated in-memory database session."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from tessera.db.models import DEFAULT_METRICS, Base, MetricDef, MetricObservation


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Local = sessionmaker(bind=engine, expire_on_commit=False)
    with Local() as s:
        for spec in DEFAULT_METRICS:
            s.add(MetricDef(**spec))
        s.commit()
        yield s
