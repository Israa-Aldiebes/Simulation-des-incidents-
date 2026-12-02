from datetime import datetime, UTC
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from cybertabletop.config import ROOT, settings


def timestamp():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(15))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=timestamp)


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident: Mapped[str] = mapped_column(String(80))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=timestamp)


class Simulation(Base):
    __tablename__ = "simulations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id"), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="en cours")
    checkpoint: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=timestamp)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=timestamp, onupdate=timestamp)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("simulation_id", "position"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_id: Mapped[str] = mapped_column(ForeignKey("simulations.id"))
    position: Mapped[int] = mapped_column(Integer)
    fictional_minute: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)
    shown_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), unique=True)
    text: Mapped[str] = mapped_column(Text)
    consequence: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(32))
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Evaluation(Base):
    __tablename__ = "evaluations"
    simulation_id: Mapped[str] = mapped_column(ForeignKey("simulations.id"), primary_key=True)
    score: Mapped[float] = mapped_column(Float)
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=timestamp)


class Report(Base):
    __tablename__ = "reports"
    simulation_id: Mapped[str] = mapped_column(ForeignKey("simulations.id"), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=timestamp)


def make_engine(url):
    if url.startswith("sqlite:"):
        (ROOT / "runtime").mkdir(exist_ok=True)
    result = create_engine(url, pool_pre_ping=True)
    if result.dialect.name == "sqlite":
        @event.listens_for(result, "connect")
        def foreign_keys(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
    return result


engine = make_engine(settings.database_url)

