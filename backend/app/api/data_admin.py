import logging

from fastapi import APIRouter, Depends

from app.core import config
from app.core.audit import audit
from app.core.auth import CurrentUser, require_roles
from app.data.startup_loader import get_status, start_startup_load
from app.data.ttl_cache import cache
from app.domains.pm.pm_images import clear_image_cache

router = APIRouter(prefix="/api/admin/source", tags=["admin"])
log = logging.getLogger(__name__)


@router.post("/refresh")
def refresh_source(user: CurrentUser = Depends(require_roles("admin"))):
    cache.clear()
    clear_image_cache()
    if config.DATA_SOURCE == "mysql":
        start_startup_load(background_history=True)
    audit(user.username, "source_refresh")
    log.info("source cache refreshed by %s", user.username)
    return {"status": "refreshed", "loader": get_status()}
