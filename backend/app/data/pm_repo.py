from __future__ import annotations

from datetime import date
import logging

import pandas as pd

from app.data.source_map import PM
from app.data.source_repo import ALL, load_raw
from app.data.ttl_cache import cache
from app.domains.pm.excel_service import dedupe_pm_rows, process_pm_dataframe
from app.shared.employee_mapping_service import learn_from_frame

log = logging.getLogger(__name__)


def load_pm_range(
    slug: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> pd.DataFrame | None:
    raw = load_raw(PM, slug, date_from=date_from, date_to=date_to)
    if raw.empty:
        return None
    df = process_pm_dataframe(raw)
    df = dedupe_pm_rows(df)
    try:
        learn_from_frame(df)
    except Exception:
        log.exception("learn_from_frame failed for PM")
    return df


def set_pm_data(df: pd.DataFrame | None) -> None:
    cache.pin(("pm", ALL), df)
    if df is not None and not df.empty and "company" in df.columns:
        names = [
            str(n).strip()
            for n in df["company"].dropna().unique().tolist()
            if str(n).strip()
        ]
        cache.pin(("company_names", PM.table), names)


def get_pm_data(company_slug: str) -> pd.DataFrame | None:
    all_df = cache.peek(("pm", ALL))
    if all_df is not None:
        from app.domains.pm.cache import _slug

        if "company" not in all_df.columns or all_df.empty:
            return None
        mask = all_df["company"].astype(str).map(_slug) == company_slug
        sub = all_df[mask].copy()
        return sub if not sub.empty else None
    return cache.get_or_load(("pm", company_slug), lambda: load_pm_range(company_slug))


def get_all_pm_data() -> pd.DataFrame | None:
    return cache.get_or_load(("pm", ALL), lambda: load_pm_range(None))
