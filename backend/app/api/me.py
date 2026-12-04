from fastapi import APIRouter, Depends
from app.core import config
from app.core.auth import CurrentUser, get_current_user

router = APIRouter()


@router.get("/api/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return {
        "username": user.username,
        "roles": user.roles,
        "company": user.company,
        "features": {
            "excel_upload": config.DATA_SOURCE == "excel" and config.ENABLE_EXCEL_UPLOAD,
            "data_source": config.DATA_SOURCE,
        },
    }
