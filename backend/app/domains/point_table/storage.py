from __future__ import annotations

import io
import re
from datetime import date

import pandas as pd
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.db import get_source_connection
from app.domains._common import month_bounds, month_end_date, norm_code
from app.domains.machine_ownership.models import MachineOwnerHistory

from .models import OpenInstallationRow, PointManual

SERVICE_TABLE = "table_service_calls"
SERVICE_MAP = {
    "eng_code": "eng_code", "eng_name": "eng_name", "state": "state", "call_date": "call_date",
    "service_type": "service_type", "visit_verification": "visit_verification",
    "status": "status", "first_visit": "true_or_false", "machine_no": "machine_no",
}
PM_TABLE = "table_pm"
PM_MAP = {"eng_code": "eng_code", "eng_name": "eng_name", "state": "state", "close_date": "call_close_date"}

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_ ]*$")


def _q(ident: str) -> str:
    if not _IDENT.match(ident):
        raise ValueError(f"bad identifier {ident!r}")
    return "`" + ident + "`"


def _sel(table: str, cmap: dict) -> str:
    _q(table)
    return ", ".join(f"{_q(v)} AS {_q(k)}" for k, v in cmap.items())


def _src_rows(sql: str, params: dict | None = None) -> tuple[list[str], list[dict]]:
    """Run a read-only query on the source database."""
    with get_source_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
    return cols, rows


def _src_df(sql: str, params: dict | None = None) -> pd.DataFrame:
    cols, rows = _src_rows(sql, params)
    return pd.DataFrame.from_records(rows, columns=cols, coerce_float=True)


def _bounds(year: int, month: int) -> dict:
    start, end = month_bounds(year, month)
    return {"s": start.to_pydatetime(), "e": end.to_pydatetime()}


def get_service_frame(db: Session, year: int, month: int) -> pd.DataFrame:
    c = _q(SERVICE_MAP["call_date"])
    q = f"SELECT {_sel(SERVICE_TABLE, SERVICE_MAP)} FROM {_q(SERVICE_TABLE)} WHERE {c} >= %(s)s AND {c} < %(e)s"
    return _src_df(q, _bounds(year, month))


def get_pm_frame(db: Session, year: int, month: int) -> pd.DataFrame:
    c = _q(PM_MAP["close_date"])
    q = f"SELECT {_sel(PM_TABLE, PM_MAP)} FROM {_q(PM_TABLE)} WHERE {c} >= %(s)s AND {c} < %(e)s"
    return _src_df(q, _bounds(year, month))


def service_machine_numbers(db: Session, year: int, month: int) -> list[str]:
    c, m = _q(SERVICE_MAP["call_date"]), _q(SERVICE_MAP["machine_no"])
    q = f"SELECT DISTINCT {m} AS m FROM {_q(SERVICE_TABLE)} WHERE {c} >= %(s)s AND {c} < %(e)s"
    _, rows = _src_rows(q, _bounds(year, month))
    return [r["m"] for r in rows]


def get_filters(db: Session) -> dict:
    c, st = _q(SERVICE_MAP["call_date"]), _q(SERVICE_MAP["state"])
    t = _q(SERVICE_TABLE)
    _, rows = _src_rows(f"SELECT DISTINCT {st} AS s FROM {t} WHERE {st} IS NOT NULL ORDER BY {st}")
    states = [r["s"] for r in rows if r["s"]]
    _, mx = _src_rows(f"SELECT MAX({c}) AS m FROM {t}")
    latest = mx[0]["m"] if mx else None
    latest = pd.Timestamp(latest) if latest is not None else pd.Timestamp.today()
    return {"states": states, "latest": {"year": latest.year, "month": latest.month}}



def get_owner_frame(db: Session) -> pd.DataFrame:
    rows = db.execute(select(MachineOwnerHistory.machine_no, MachineOwnerHistory.eng_code,
                             MachineOwnerHistory.valid_from, MachineOwnerHistory.valid_to)).all()
    return pd.DataFrame(rows, columns=["machine_no", "eng_code", "valid_from", "valid_to"])


def get_open_installation(db: Session, year: int, month: int) -> pd.Series | None:
    """Latest snapshot on or before the end of the month; None if there is none."""
    cutoff = month_end_date(year, month)
    as_of = db.scalar(select(OpenInstallationRow.as_of).where(OpenInstallationRow.as_of <= cutoff)
                      .order_by(OpenInstallationRow.as_of.desc()).limit(1))
    if as_of is None:
        return None
    rows = db.execute(select(OpenInstallationRow.eng_code).where(OpenInstallationRow.as_of == as_of)).all()
    return pd.Series([r[0] for r in rows], dtype="object").value_counts()


def save_open_installation(db: Session, data: bytes, as_of: date) -> int:
    """Excel sheet 'Installation Data' with column 'Employee Code' (one row per open installation)."""
    df = pd.read_excel(io.BytesIO(data), sheet_name="Installation Data", dtype=object)
    cols = {c.strip().lower(): c for c in df.columns}
    if "employee code" not in cols:
        raise ValueError("Sheet 'Installation Data' needs an 'Employee Code' column.")
    mc = cols.get("machine no") or cols.get("machine s/n")
    codes = df[cols["employee code"]].map(norm_code)
    mach = df[mc].map(norm_code) if mc else [""] * len(df)
    recs = [dict(as_of=as_of, eng_code=c, machine_no=m) for c, m in zip(codes, mach) if c]
    db.execute(delete(OpenInstallationRow).where(OpenInstallationRow.as_of == as_of))
    for i in range(0, len(recs), 5000):
        db.bulk_insert_mappings(OpenInstallationRow, recs[i:i + 5000])
    db.commit()
    return len(recs)


def get_manual(db: Session, year: int, month: int) -> dict:
    out = {}
    for r in db.scalars(select(PointManual).where(PointManual.year == year, PointManual.month == month)):
        out[r.eng_code] = {"dealer_rating": None if r.dealer_rating is None else float(r.dealer_rating),
                           "rapl": None if r.rapl is None else float(r.rapl),
                           "effective_pm_pct": None if r.effective_pm_pct is None else float(r.effective_pm_pct),
                           "installation_open": r.installation_open, "remark": r.remark or ""}
    return out