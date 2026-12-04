from __future__ import annotations

import re
from datetime import date

import pandas as pd


def norm_code(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if v != v:
            return ""
        if v.is_integer():
            v = int(v)
    s = str(v).strip().upper()
    if s in ("NAN", "NONE", "NAT"):
        return ""
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s


def month_bounds(year: int, month: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(year=year, month=month, day=1)
    return start, start + pd.offsets.MonthBegin(1)


def month_end_date(year: int, month: int) -> date:
    return (month_bounds(year, month)[1] - pd.Timedelta(days=1)).date()