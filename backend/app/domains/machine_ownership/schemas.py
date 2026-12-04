from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class SearchReq(BaseModel):
    search: str = ""
    state: str = ""
    owner: str = ""
    status: str = ""
    page: int = 1
    size: int = 50


class AssignReq(BaseModel):
    machine_nos: list[str] = Field(min_length=1, max_length=20000)
    eng_code: str
    effective_from: Optional[date] = None
    reason: str = ""


class AssignFilterReq(BaseModel):
    filter: SearchReq
    eng_code: str
    effective_from: Optional[date] = None
    reason: str = ""


class TransferReq(BaseModel):
    from_eng: str
    to_eng: str
    effective_from: Optional[date] = None
    reason: str = ""
    preview_only: bool = False


class PageReq(BaseModel):
    page: int = 1
    size: int = 50


class MachineReq(BaseModel):
    machine_no: str


class ResolveReq(BaseModel):
    machine_no: str
    eng_code: str
    effective_from: Optional[date] = None


class UnassignedReq(BaseModel):
    year: int
    month: int