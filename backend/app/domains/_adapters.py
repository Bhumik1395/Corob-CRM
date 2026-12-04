from __future__ import annotations

import logging
import os

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.core import config
from app.core.auth import require_roles

log = logging.getLogger("audit")


def _build_engine():
    connect_args: dict = {}
    if os.getenv("MYSQL_SSL", "").lower() in ("1", "true", "yes"):
        ca = os.getenv("MYSQL_SSL_CA")
        if not ca:
            raise RuntimeError("MYSQL_SSL is on but MYSQL_SSL_CA is not set")
        connect_args["ssl"] = {"ca": ca}

    url = URL.create(
        "mysql+pymysql",
        username=os.getenv("MYSQL_USER", "corob"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE", "corob_service"),
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_size=int(os.getenv("MYSQL_POOL_SIZE", "10")),
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args=connect_args,
    )


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    """SQLAlchemy session for Point Table / Machine Ownership. Commits on success."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


require_employee = require_roles("corob_employee", "admin")


def actor_name(user) -> str:
    return getattr(user, "username", None) or getattr(user, "email", None) or str(user)


def write_audit(db, actor: str, action: str, detail: str) -> None:
    """Default: log only. Replace with the project's audit-log table writer."""
    log.info("AUDIT actor=%s action=%s detail=%s", actor, action, detail)