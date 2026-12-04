from fastapi import Depends, HTTPException, Request
import pandas as pd

from app.core import config
from app.core.auth import CurrentUser, require_roles
from app.domains.service_calls.session_cache import get_session_data


def get_authorized_session_df(
    request: Request,
    user: CurrentUser = Depends(require_roles("corob_employee", "admin")),
) -> pd.DataFrame:
    if config.DATA_SOURCE == "mysql":
        from app.data.service_calls_repo import get_service_data

        df = get_service_data(None)
        if df is None:
            raise HTTPException(404, {
                "error": "no_data",
                "message": "No Service Calls data found in the source database.",
            })
        return df

    session_id = request.cookies.get("session_id")
    if not session_id:
        raise HTTPException(401, {"error": "session_expired"})
    try:
        return get_session_data(session_id, user.sub)
    except KeyError:
        raise HTTPException(401, {"error": "session_expired"})
