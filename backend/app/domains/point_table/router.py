from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains._adapters import actor_name, get_db, require_employee, write_audit
from app.domains._common import norm_code

from . import storage
from .analytics import compute_point_table
from .models import PointManual
from .schemas import ManualReq, PointTableReq

router = APIRouter(prefix="/api/point-table", tags=["point-table"])
SHORT_STAFF_SCOPE = "calls"
EDITABLE = ("dealer_rating", "rapl", "effective_pm_pct", "installation_open", "remark")


@router.post("/filters")
def filters(db: Session = Depends(get_db), user=Depends(require_employee)):
    return storage.get_filters(db)


@router.post("")
def point_table(body: PointTableReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    rows, diag = compute_point_table(
        storage.get_service_frame(db, body.year, body.month), storage.get_pm_frame(db, body.year, body.month),
        storage.get_open_installation(db, body.year, body.month), storage.get_owner_frame(db),
        storage.get_manual(db, body.year, body.month), body.year, body.month, body.state, SHORT_STAFF_SCOPE)
    return {"year": body.year, "month": body.month, "state": body.state, "rows": rows, "diagnostics": diag}


@router.post("/manual")
def save_manual(body: ManualReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    code = norm_code(body.eng_code)
    row = db.scalar(select(PointManual).where(PointManual.eng_code == code, PointManual.year == body.year,
                                              PointManual.month == body.month))
    if row is None:
        row = PointManual(eng_code=code, year=body.year, month=body.month)
        db.add(row)
    sent = body.model_dump(exclude_unset=True)
    changes = {}
    for f in EDITABLE:
        if f in body.clear:
            changes[f] = None if f != "remark" else ""
        elif f in sent:
            changes[f] = sent[f]
    for f, v in changes.items():
        setattr(row, f, v)
    row.updated_by = actor_name(user)
    write_audit(db, row.updated_by, "point_table.manual", f"{code} {body.year}-{body.month:02d} {changes}")
    db.commit()
    return {"ok": True}


@router.post("/open-installation")
async def upload_open_installation(file: UploadFile = File(...), as_of: date = Form(...),
                                   db: Session = Depends(get_db), user=Depends(require_employee)):
    try:
        n = storage.save_open_installation(db, await file.read(), as_of)
    except ValueError as e:
        raise HTTPException(400, str(e))
    write_audit(db, actor_name(user), "point_table.open_installation", f"as_of={as_of} rows={n}")
    db.commit()
    return {"rows": n, "as_of": as_of.isoformat()}