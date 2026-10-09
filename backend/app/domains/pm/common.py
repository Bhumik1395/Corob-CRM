from fastapi import HTTPException
from app.core.auth import CurrentUser
from app.domains.pm.cache import get_pm_data, get_all_pm_data

ALL_COMPANIES = "__all__"


def resolve_company(user: CurrentUser, company_param: str | None) -> str:
    """Customers are always scoped to their own company, regardless of
    what's in the query string. Corob employees must explicitly pass
    ?company= since they can act on any company."""
    if user.is_customer:
        return user.company
    if not company_param:
        raise HTTPException(400, {"error": "company_required", "message": "Pass ?company= to target a company."})
    return company_param


def load_pm_df(user: CurrentUser, company_param: str | None):
    """One company's PM data, or - for Corob employees only - ?company=__all__ for every company combined."""
    if user.is_corob_employee and company_param == ALL_COMPANIES:
        return get_all_pm_data()
    return get_pm_data(resolve_company(user, company_param))