from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("client_id", name="uq_notifications_client_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    app_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    package: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    received_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (UniqueConstraint("client_id", name="uq_locations_client_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=True)
    longitude: Mapped[float] = mapped_column(Float, nullable=True)
    accuracy: Mapped[float] = mapped_column(Float, nullable=True)
    battery: Mapped[float] = mapped_column(Float, nullable=True)
    address: Mapped[str] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)


class Call(Base):
    __tablename__ = "calls"
    __table_args__ = (UniqueConstraint("client_id", name="uq_calls_client_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    direction: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    number: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    contact_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=True)
    occurred_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)


class ScreenEvent(Base):
    __tablename__ = "screen_events"
    __table_args__ = (UniqueConstraint("client_id", name="uq_screen_events_client_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), default="ping", nullable=False)
    interactive: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    occurred_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)


class GeocodeCache(Base):
    __tablename__ = "geocode_cache"
    __table_args__ = (UniqueConstraint("lat_key", "lng_key", name="uq_geocode_bucket"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lat_key: Mapped[str] = mapped_column(String(16), nullable=False)
    lng_key: Mapped[str] = mapped_column(String(16), nullable=False)
    address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    fetched_at: Mapped[object] = mapped_column(DateTime, index=True, nullable=False)
