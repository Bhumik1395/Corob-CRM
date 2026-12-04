from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.domains.machine_ownership.models import Base


class PointManual(Base):
    __tablename__ = "point_manual"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    eng_code: Mapped[str] = mapped_column(String(30))
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    dealer_rating: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    rapl: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    effective_pm_pct: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    installation_open: Mapped[int | None] = mapped_column(Integer, nullable=True)
    remark: Mapped[str] = mapped_column(String(500), default="")
    updated_by: Mapped[str] = mapped_column(String(80), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("eng_code", "year", "month", name="uq_point_manual"),)


class OpenInstallationRow(Base):
    __tablename__ = "open_installation"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    as_of: Mapped[date] = mapped_column(Date, index=True)
    eng_code: Mapped[str] = mapped_column(String(30), index=True)
    machine_no: Mapped[str] = mapped_column(String(40), default="")