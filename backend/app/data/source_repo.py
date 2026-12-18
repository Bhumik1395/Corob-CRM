from __future__ import annotations

import logging
import os
from datetime import date, datetime, time as dt_time

import pandas as pd
from dateutil.relativedelta import relativedelta

from app.core.config import SOURCE_FETCH_CHUNK, SOURCE_MAX_ROWS, SOURCE_QUERY_TIMEOUT_MS
from app.core.db import get_source_connection
from app.data.source_map import SourceTable
from app.data.ttl_cache import cache

log = logging.getLogger(__name__)

ALL = "__all__"


class QueryLimitExceeded(RuntimeError):
    pass


def _q(identifier: str) -> str:
    return "`" + identifier.replace("`", "``") + "`"


def _as_dt(d: date) -> datetime:
    return datetime.combine(d, dt_time.min) if not isinstance(d, datetime) else d


def _date_expr(spec: SourceTable) -> str:
    col = _q(spec.date_col)
    if spec.date_format:
        fmt = spec.date_format.replace("'", "''").replace("%", "%%")
        return f"STR_TO_DATE({col}, '{fmt}')"
    return col


def _with_timeout(sql: str) -> str:
    return sql.replace("SELECT ", f"SELECT /*+ MAX_EXECUTION_TIME({SOURCE_QUERY_TIMEOUT_MS}) */ ", 1)


def select_sql(
    spec: SourceTable,
    n_company: int = 0,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int | None = None,
) -> str:
    cols = ", ".join(f"{_q(src)} AS {_q(hdr)}" for src, hdr in spec.columns.items())
    sql = f"SELECT {cols} FROM {_q(spec.table)}"
    clauses: list[str] = []
    if n_company:
        marks = ", ".join(["%s"] * n_company)
        clauses.append(f"{_q(spec.company_col)} IN ({marks})")
    if date_from is not None:
        if not spec.date_col:
            raise ValueError(f"{spec.table} has no date_col configured for date_from filter")
        clauses.append(f"{_date_expr(spec)} >= %s")
    if date_to is not None:
        if not spec.date_col:
            raise ValueError(f"{spec.table} has no date_col configured for date_to filter")
        clauses.append(f"{_date_expr(spec)} < %s")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if spec.order_by:
        sql += f" ORDER BY {_q(spec.order_by)}"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return sql


def fetch_df(sql: str, params: tuple = (), max_rows: int | None = None) -> pd.DataFrame:
    cap = max_rows or SOURCE_MAX_ROWS
    rows: list = []
    with get_source_connection() as conn, conn.cursor() as cur:
        cur.execute(_with_timeout(sql), params)
        cols = [d[0] for d in cur.description]
        while True:
            chunk = cur.fetchmany(SOURCE_FETCH_CHUNK)
            if not chunk:
                break
            rows.extend(chunk)
            if len(rows) > cap:
                raise QueryLimitExceeded(f"Query returned more than {cap} rows; narrow the date range")
    return pd.DataFrame.from_records(rows, columns=cols, coerce_float=True)


def fetch_distinct_companies(spec: SourceTable) -> list[str]:
    sql = (
        f"SELECT DISTINCT {_q(spec.company_col)} AS name FROM {_q(spec.table)} "
        f"WHERE {_q(spec.company_col)} IS NOT NULL"
    )
    df = fetch_df(sql)
    if df.empty or "name" not in df.columns:
        return []
    seen: dict[str, str] = {}
    for raw in df["name"].tolist():
        cleaned = str(raw).strip()
        if cleaned and cleaned.lower() not in ("nan", "none"):
            seen.setdefault(cleaned.casefold(), cleaned)
    return sorted(seen.values(), key=str.casefold)


def company_names_for(spec: SourceTable, slug: str) -> list[str]:
    from app.domains.pm.cache import _slug

    def load() -> list[str]:
        sql = (
            f"SELECT DISTINCT {_q(spec.company_col)} AS name FROM {_q(spec.table)} "
            f"WHERE {_q(spec.company_col)} IS NOT NULL"
        )
        return [n for n in fetch_df(sql)["name"].tolist() if str(n).strip()]

    names = cache.get_or_load(("company_names", spec.table), load)
    return [n for n in names if _slug(n) == slug]


def load_raw(
    spec: SourceTable,
    company_slug: str | None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int | None = None,
) -> pd.DataFrame:
    params: list = []
    n_company = 0
    if company_slug not in (None, ALL):
        names = company_names_for(spec, company_slug)
        if not names:
            return pd.DataFrame(columns=list(spec.columns.values()))
        n_company = len(names)
        params.extend(names)
    if date_from is not None:
        params.append(_as_dt(date_from))
    if date_to is not None:
        params.append(_as_dt(date_to))
    sql = select_sql(spec, n_company=n_company, date_from=date_from, date_to=date_to, limit=limit)
    return fetch_df(sql, tuple(params))


def latest_date(spec: SourceTable) -> datetime | None:
    if not spec.date_col:
        return None
    df = fetch_df(f"SELECT MAX({_date_expr(spec)}) AS d FROM {_q(spec.table)}")
    value = df["d"].iloc[0] if not df.empty else None
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).to_pydatetime()


def recent_window_start(spec: SourceTable, months: int) -> datetime | None:
    if os.getenv("STARTUP_ANCHOR", "now").strip().lower() == "data":
        latest = latest_date(spec)
        if latest is None:
            return None
        latest = min(latest, datetime.now())
    else:
        latest = datetime.now()
    first_of_month = latest.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first_of_month - relativedelta(months=months - 1)


def recent_window_starts(specs, months: int) -> dict[str, datetime | None]:
    starts: dict[str, datetime | None] = {}
    for spec in specs:
        start = recent_window_start(spec, months)
        if start is None:
            log.warning("%s: no dated rows found, skipping its recent window", spec.table)
        starts[spec.table] = start
    return starts


def verify_tables(specs) -> list[str]:
    problems: list[str] = []
    for spec in specs:
        try:
            with get_source_connection() as conn, conn.cursor() as cur:
                cols = list(spec.columns)
                if spec.date_col and spec.date_col not in cols:
                    cols.append(spec.date_col)
                col_sql = ", ".join(_q(c) for c in cols)
                cur.execute(f"SELECT {col_sql} FROM {_q(spec.table)} LIMIT 1")
        except Exception as exc:
            problems.append(f"{spec.table}: {exc}")
    return problems