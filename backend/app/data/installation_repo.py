from __future__ import annotations

from datetime import date
import logging

import pandas as pd

from app.data.source_map import INSTALLATION
from app.data.source_repo import ALL, load_raw
from app.data.ttl_cache import cache
from app.domains.installation.excel_service import process_installation_dataframe
from app.shared.engineer_resolver import resolve_engineers

log = logging.getLogger(__name__)


def load_installation_range(
    slug: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> pd.DataFrame | None:
    raw = load_raw(INSTALLATION, slug, date_from=date_from, date_to=date_to)
    if raw.empty:
        return None
    df = process_installation_dataframe(raw)
    try:
        df = resolve_engineers(df)
    except Exception:
        log.exception("resolve_engineers failed for installation")
    return df


def set_installation_data(df: pd.DataFrame | None, company_slug: str | None = None) -> None:
    cache.pin(("installation", company_slug or ALL), df)


def get_installation_data(company_slug: str | None = None) -> pd.DataFrame | None:
    key = company_slug or ALL
    return cache.get_or_load(("installation", key), lambda: load_installation_range(company_slug))
