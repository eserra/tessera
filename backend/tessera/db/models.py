"""Canonical data model.

Everything reduces to a **day grain**: ``(entity, day)`` exposures joined to
``(metric, day)`` outcomes. ``raw_event`` is append-only (audit + re-derivation);
``exposure_day`` / ``metric_baseline`` are projections you rebuild as logic improves.

Column types are kept portable (SQLite for zero-infra local runs, Postgres in
docker-compose): ``JSON`` instead of JSONB, and JSON arrays instead of ``text[]``.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


# --------------------------------------------------------------------------- #
# Entities: the people / places / activities we correlate against.
# --------------------------------------------------------------------------- #
class Entity(Base):
    __tablename__ = "entity"
    __table_args__ = (UniqueConstraint("kind", "canonical_key", name="uq_entity_kind_key"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(String, index=True)  # person | place | activity
    display_name: Mapped[str] = mapped_column(String)
    canonical_key: Mapped[str] = mapped_column(String, index=True)
    # Soft-merge: when set, this entity is an alias of another (dedup without data loss).
    merged_into: Mapped[str | None] = mapped_column(ForeignKey("entity.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)

    aliases: Mapped[list["EntityAlias"]] = relationship(back_populates="entity")


class EntityAlias(Base):
    """Maps a source-specific identity to one canonical entity.

    The heart of the "Tatiana" problem: calendar attendee ``tatiana@x`` and
    face-cluster ``cluster_42`` both alias to one :class:`Entity`.
    """

    __tablename__ = "entity_alias"
    __table_args__ = (UniqueConstraint("source", "source_ref", name="uq_alias_source_ref"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entity.id"), index=True)
    source: Mapped[str] = mapped_column(String)  # calendar_attendee|face_cluster|place|manual
    source_ref: Mapped[str] = mapped_column(String)  # email | cluster_id | place_id

    entity: Mapped[Entity] = relationship(back_populates="aliases")


# --------------------------------------------------------------------------- #
# Raw events: append-only source of truth, never analyzed directly.
# --------------------------------------------------------------------------- #
class RawEvent(Base):
    __tablename__ = "raw_event"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    entity_id: Mapped[str | None] = mapped_column(ForeignKey("entity.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String)  # calendar | face_presence | place_visit | activity
    source: Mapped[str] = mapped_column(String)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime, index=True)
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    tz: Mapped[str] = mapped_column(String)  # IANA tz at the user that day (DST-safe)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    ingested_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)


# --------------------------------------------------------------------------- #
# Exposures: derived daily grain — the analysis unit.
# --------------------------------------------------------------------------- #
class ExposureDay(Base):
    __tablename__ = "exposure_day"
    __table_args__ = (UniqueConstraint("entity_id", "day", name="uq_exposure_entity_day"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entity.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)  # user-local calendar day
    dose: Mapped[float] = mapped_column(Float, default=1.0)  # minutes / count of contact
    present: Mapped[bool] = mapped_column(Boolean, default=True)
    earliest_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    source_kinds: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)


# --------------------------------------------------------------------------- #
# Outcomes: wearable metrics at daily grain.
# --------------------------------------------------------------------------- #
class MetricDef(Base):
    __tablename__ = "metric_def"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # e.g. hrv_rmssd, rhr
    direction: Mapped[int] = mapped_column(Integer)  # +1 higher-better, -1 higher-worse
    source: Mapped[str] = mapped_column(String)
    unit: Mapped[str] = mapped_column(String)


class MetricObservation(Base):
    __tablename__ = "metric_observation"
    __table_args__ = (
        UniqueConstraint("metric_id", "day", "source", "segment", name="uq_metric_obs"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    metric_id: Mapped[str] = mapped_column(ForeignKey("metric_def.id"), index=True)
    # The user-local day the sleep/recovery window STARTED in (lag-alignment invariant).
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    value: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String)
    observed_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    segment: Mapped[str] = mapped_column(String, default="daily")


class MetricBaseline(Base):
    """Materialized per-metric, per-day personal baseline & z-score."""

    __tablename__ = "metric_baseline"
    __table_args__ = (UniqueConstraint("metric_id", "day", name="uq_baseline_metric_day"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    metric_id: Mapped[str] = mapped_column(ForeignKey("metric_def.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    mu: Mapped[float] = mapped_column(Float)
    sigma: Mapped[float] = mapped_column(Float)
    n_window: Mapped[int] = mapped_column(Integer)
    z: Mapped[float] = mapped_column(Float)


# --------------------------------------------------------------------------- #
# Versioned correlation output.
# --------------------------------------------------------------------------- #
class EffectResult(Base):
    __tablename__ = "effect_result"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entity.id"), index=True)
    metric_id: Mapped[str] = mapped_column(ForeignKey("metric_def.id"), index=True)
    estimator_version: Mapped[str] = mapped_column(String)
    run_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    effect: Mapped[float] = mapped_column(Float)  # shrunken, sigma units
    effect_raw: Mapped[float] = mapped_column(Float)
    ci_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    n_exp: Mapped[int] = mapped_column(Integer)
    n_eff: Mapped[float] = mapped_column(Float)
    p: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[str] = mapped_column(String)  # low | medium | high
    notable: Mapped[bool] = mapped_column(Boolean, default=False)
    caveats: Mapped[list] = mapped_column(JSON, default=list)


# Default metric registry — orientation is what makes +z always mean "a good day".
DEFAULT_METRICS = [
    {"id": "hrv_rmssd", "direction": +1, "source": "multi", "unit": "ms"},
    {"id": "hrv_sdnn", "direction": +1, "source": "healthkit", "unit": "ms"},
    {"id": "resting_hr", "direction": -1, "source": "multi", "unit": "bpm"},
    {"id": "sleep_score", "direction": +1, "source": "multi", "unit": "score"},
    {"id": "oura_readiness", "direction": +1, "source": "oura", "unit": "score"},
    {"id": "oura_stress", "direction": -1, "source": "oura", "unit": "score"},
    {"id": "whoop_recovery", "direction": +1, "source": "whoop", "unit": "pct"},
]
