from __future__ import annotations

from datetime import date
import logging

import pandas as pd

from app.data.source_map import SERVICE_CALLS
from app.data.source_repo import ALL, load_raw
from app.data.ttl_cache import cache
from app.domains.service_calls.excel_service import process_dataframe
from app.shared.employee_mapping_service import learn_from_frame

log = logging.getLogger(__name__)


def load_service_range(
    slug: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> pd.DataFrame | None:
    raw = load_raw(SERVICE_CALLS, slug, date_from=date_from, date_to=date_to)
    if raw.empty:
        return None
    df = process_dataframe(raw)
    try:
        learn_from_frame(df)
    except Exception:
        log.exception("learn_from_frame failed for service calls")
    return df


def set_service_data(df: pd.DataFrame | None, company_slug: str | None = None) -> None:
    cache.pin(("service", company_slug or ALL), df)


def get_service_data(company_slug: str | None = None) -> pd.DataFrame | None:
    return cache.get_or_load(
        ("service", company_slug or ALL),
        lambda: load_service_range(company_slug),
    )
