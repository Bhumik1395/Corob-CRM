from __future__ import annotations

import io
from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.domains._adapters import actor_name, get_db, require_employee
from app.domains.point_table import storage

from . import service
from .schemas import (AssignFilterReq, AssignReq, MachineReq, PageReq, ResolveReq, SearchReq,
                      TransferReq, UnassignedReq)

router = APIRouter(prefix="/api/machine-ownership", tags=["machine-ownership"])


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except service.OwnershipError as e:
        raise HTTPException(400, str(e))


def _row(o) -> dict:
    return {"machine_no": o.machine_no, "eng_code": o.eng_code, "eng_name": o.eng_name, "dealer_name": o.dealer_name,
            "state": o.state, "center": o.center, "mc_status": o.mc_status, "source": o.source,
            "updated_by": o.updated_by, "updated_at": o.updated_at.isoformat() if o.updated_at else None}


@router.post("/filters")
def filters(db: Session = Depends(get_db), user=Depends(require_employee)):
    return service.filter_values(db)


@router.post("/search")
def search(body: SearchReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    rows, total = service.search(db, body.search, body.state, body.owner, body.status, body.page, body.size)
    return {"total": total, "page": body.page, "size": body.size, "rows": [_row(r) for r in rows]}


@router.put("/assign")
def assign(body: AssignReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    return _run(service.assign, db, body.machine_nos, body.eng_code, body.effective_from or date.today(),
                body.reason, actor_name(user))


@router.post("/bulk")
def bulk(body: AssignFilterReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    f = body.filter
    machines: list[str] = []
    page = 1
    while True:
        rows, total = service.search(db, f.search, f.state, f.owner, f.status, page, 200)
        machines += [r.machine_no for r in rows]
        if len(machines) >= total or not rows:
            break
        page += 1
    return _run(service.assign, db, machines, body.eng_code, body.effective_from or date.today(),
                body.reason or "bulk assign", actor_name(user))


@router.post("/transfer")
def transfer(body: TransferReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    if body.preview_only:
        return {"machines": service.transfer_preview(db, body.from_eng)}
    return _run(service.transfer, db, body.from_eng, body.to_eng, body.effective_from or date.today(),
                body.reason, actor_name(user))


@router.post("/history")
def history(body: MachineReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    return [{"eng_code": h.eng_code, "eng_name": h.eng_name, "valid_from": h.valid_from.isoformat(),
             "valid_to": h.valid_to.isoformat() if h.valid_to else None, "changed_by": h.changed_by,
             "reason": h.reason} for h in service.history(db, body.machine_no)]


@router.post("/conflicts")
def conflicts(body: PageReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    rows, total = service.conflicts(db, body.page, body.size)
    return {"total": total, "rows": [{"machine_no": c.machine_no, "eng_code": c.eng_code, "eng_name": c.eng_name,
                                      "mc_status": c.mc_status, "chosen_eng_code": c.chosen_eng_code} for c in rows]}


@router.post("/conflicts/resolve")
def resolve(body: ResolveReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    return _run(service.resolve_conflict, db, body.machine_no, body.eng_code, body.effective_from or date.today(),
                actor_name(user))


@router.post("/unassigned")
def unassigned(body: UnassignedReq, db: Session = Depends(get_db), user=Depends(require_employee)):
    seen = storage.service_machine_numbers(db, body.year, body.month)
    return {"machines": service.unassigned(db, seen)}


@router.post("/import")
async def import_file(file: UploadFile = File(...), mode: str = Form("reassign"), effective_from: date | None = Form(None),
                      replace: bool = Form(False), db: Session = Depends(get_db), user=Depends(require_employee)):
    """mode=seed: load the dealer Excel (sheet 'Dealer Data'). mode=reassign: Machine No / Eng Code [/ Effective Date]."""
    data = await file.read()
    actor = actor_name(user)
    if mode == "seed":
        return _run(service.import_dealer_file, db, data, actor, replace)
    name = (file.filename or "").lower()
    df = pd.read_csv(io.BytesIO(data), dtype=object) if name.endswith(".csv") else pd.read_excel(io.BytesIO(data), dtype=object)
    return _run(service.apply_reassign_frame, db, df, effective_from or date.today(), actor)