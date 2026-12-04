from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class PointTableReq(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    state: str = ""


class ManualReq(BaseModel):
    eng_code: str
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    dealer_rating: Optional[float] = Field(default=None, ge=0, le=100)
    rapl: Optional[float] = Field(default=None, ge=0, le=100)
    effective_pm_pct: Optional[float] = Field(default=None, ge=0, le=100)
    installation_open: Optional[int] = Field(default=None, ge=0)
    remark: Optional[str] = Field(default=None, max_length=500)
    clear: list[str] = []