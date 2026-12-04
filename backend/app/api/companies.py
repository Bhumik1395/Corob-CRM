from fastapi import APIRouter, Depends

from app.core import config
from app.core.auth import CurrentUser, require_roles
from app.core.db import get_connection
from app.core.domain_directory import list_companies as directory_companies
from app.data.source_map import PM
from app.data.source_repo import ALL, fetch_distinct_companies
from app.data.ttl_cache import cache

router = APIRouter()


def _dedupe_sort(names: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for raw in names:
        cleaned = str(raw or "").strip()
        if cleaned and cleaned.lower() not in ("nan", "none"):
            seen.setdefault(cleaned.casefold(), cleaned)
    return sorted(seen.values(), key=str.casefold)


def list_companies() -> list[str]:
    if config.DATA_SOURCE == "mysql":
        df = cache.peek(("pm", ALL))
        if df is not None and not df.empty and "company" in df.columns:
            companies = _dedupe_sort(df["company"].dropna().tolist())
            if companies:
                return companies
        companies = fetch_distinct_companies(PM)
        return companies or directory_companies()

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT DISTINCT company_name FROM pm_data WHERE company_name <> ''")
        rows = [r["company_name"] for r in cur.fetchall()]
    companies = _dedupe_sort(rows)
    return companies or directory_companies()


@router.get("/api/companies")
def get_companies(user: CurrentUser = Depends(require_roles("corob_employee", "admin"))):
    return {"companies": list_companies()}
