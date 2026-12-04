import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core import config
from app.core.db import get_connection
from app.core.security_middleware import CsrfOriginCheckMiddleware, SecurityHeadersMiddleware
from app.data.source_map import ALL_TABLES
from app.data.source_repo import verify_tables
from app.api import me, companies, combined_upload, login, engineer, data_admin
from app.domains.pm import (
    upload_router as pm_upload_router,
    dashboard_router as pm_dashboard_router,
    review_router as pm_review_router,
    print_router as pm_print_router,
    ticket_router as pm_ticket_router
)
from app.domains.installation.router import router as installation_router
from app.domains.service_calls import (
    router as service_calls_router,
    employees_router,
    utilization_router,
    filters_router,
    reports_router,
    session_router,
)
from app.domains.machine_ownership.router import router as ownership_router
from app.domains.point_table.router import router as point_table_router

log = logging.getLogger("app.main")

ALLOWED_ORIGIN = os.getenv("ALLOWED_ORIGIN", "http://localhost:5173")

_origin_host = ALLOWED_ORIGIN.split("://", 1)[-1].split("/", 1)[0].split(":")[0]
_extra_hosts = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()]

if "*" in _extra_hosts:
    ALLOWED_HOSTS = ["*"]
else:
    ALLOWED_HOSTS = list({_origin_host, "localhost", "127.0.0.1", *_extra_hosts})


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.DATA_SOURCE == "mysql":
        problems = verify_tables(ALL_TABLES)
        if problems:
            raise RuntimeError("Source DB check failed: " + "; ".join(problems))
        log.info("DATA_SOURCE=mysql: source DB verified")
        if config.ENABLE_EXCEL_UPLOAD:
            log.warning("ENABLE_EXCEL_UPLOAD=true has no effect while DATA_SOURCE=mysql")
        from app.data.startup_loader import start_startup_load, stop

        await asyncio.to_thread(start_startup_load, True)
        try:
            yield
        finally:
            stop()
    else:
        log.warning("DATA_SOURCE=excel: running on the uploaded-Excel backup path")
        yield


_docs = os.getenv("ENABLE_DOCS") == "1"
app = FastAPI(
    title="Corob Service Analytics API",
    docs_url="/docs" if _docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if _docs else None,
    lifespan=lifespan,
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CsrfOriginCheckMiddleware, allowed_origin=ALLOWED_ORIGIN)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[ALLOWED_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)

app.include_router(login.router)
app.include_router(service_calls_router.router)
app.include_router(employees_router.router)
app.include_router(utilization_router.router)
app.include_router(filters_router.router)
app.include_router(reports_router.router)
app.include_router(session_router.router)
app.include_router(pm_dashboard_router.router)
app.include_router(pm_review_router.router)
app.include_router(engineer.router)
app.include_router(me.router)
app.include_router(companies.router)
app.include_router(pm_print_router.router)
app.include_router(pm_ticket_router.router)
app.include_router(installation_router)
app.include_router(data_admin.router)
app.include_router(ownership_router)
app.include_router(point_table_router)

if config.DATA_SOURCE == "excel" and config.ENABLE_EXCEL_UPLOAD:
    app.include_router(pm_upload_router.router)
    app.include_router(combined_upload.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        return cur.fetchone()


@app.get("/health/source")
def health_source():
    if config.DATA_SOURCE != "mysql":
        return {"status": "skipped", "data_source": config.DATA_SOURCE}
    problems = verify_tables(ALL_TABLES)
    if problems:
        raise HTTPException(status_code=503, detail={"status": "down", "problems": problems})
    from app.data.startup_loader import get_status

    return {"status": "ok", "data_source": "mysql", "loader": get_status()}

if _name_ == "_main_":
    import uvicorn

    uvicorn.run("app.main:app", host="localhost", port=3026, reload=True)