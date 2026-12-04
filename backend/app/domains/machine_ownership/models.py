from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class MachineOwner(Base):
    __tablename__ = "machine_owner"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_no: Mapped[str] = mapped_column(String(40), unique=True)
    eng_code: Mapped[str] = mapped_column(String(30), index=True)
    eng_name: Mapped[str] = mapped_column(String(120), default="")
    dealer_name: Mapped[str] = mapped_column(String(200), default="")
    state: Mapped[str] = mapped_column(String(60), default="", index=True)
    center: Mapped[str] = mapped_column(String(80), default="")
    mc_status: Mapped[str] = mapped_column(String(20), default="")
    source: Mapped[str] = mapped_column(String(10), default="import")
    updated_by: Mapped[str] = mapped_column(String(80), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class MachineOwnerHistory(Base):
    __tablename__ = "machine_owner_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_no: Mapped[str] = mapped_column(String(40), index=True)
    eng_code: Mapped[str] = mapped_column(String(30))
    eng_name: Mapped[str] = mapped_column(String(120), default="")
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    changed_by: Mapped[str] = mapped_column(String(80), default="")
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    reason: Mapped[str] = mapped_column(String(300), default="")
    __table_args__ = (Index("ix_hist_machine_open", "machine_no", "valid_to"),)


class OwnershipConflict(Base):
    __tablename__ = "machine_owner_conflict"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_no: Mapped[str] = mapped_column(String(40), index=True)
    eng_code: Mapped[str] = mapped_column(String(30))
    eng_name: Mapped[str] = mapped_column(String(120), default="")
    mc_status: Mapped[str] = mapped_column(String(20), default="")
    installation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    chosen_eng_code: Mapped[str] = mapped_column(String(30), default="")
    __table_args__ = (UniqueConstraint("machine_no", "eng_code", name="uq_conflict"),)