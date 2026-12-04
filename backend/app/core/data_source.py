from fastapi import HTTPException

from app.core import config


def is_mysql() -> bool:
    return config.DATA_SOURCE == "mysql"


def require_excel_mode() -> None:
    if config.DATA_SOURCE != "excel":
        raise HTTPException(
            status_code=409,
            detail={
                "error": "uploads_disabled",
                "message": "Uploads are disabled: the backend reads from MySQL (DATA_SOURCE=mysql).",
            },
        )
