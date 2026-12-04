from __future__ import annotations

import io
import logging
from datetime import date
from typing import Iterable

import pandas as pd
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from app.domains._adapters import write_audit
from app.domains._common import norm_code

from .models import MachineOwner, MachineOwnerHistory, OwnershipConflict

log = logging.getLogger(__name__)

SEED_FROM = date(2000, 1, 1)
DEALER_SHEET = "Dealer Data"
DEALER_COLS = {
    "Machine S/N": "machine_no", "Employee Code": "eng_code", "Eng.Name": "eng_name",
    "Dealer Name": "dealer_name", "State": "state", "Center Name": "center",
    "MC Status": "mc_status", "Installation Date": "installation_date", "Created On": "created_on",
}

class OwnershipError(ValueError):
    """User-correctable problem (maps to HTTP 400)."""

def _chunks(items: list, n: int):
    for i in range(0, len(items), n):
        yield items[i:i + n]

def prepare_owner_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    d = df.rename(columns=DEALER_COLS)
    for c in DEALER_COLS.values():
        if c not in d.columns:
            d[c] = None
    d = d[list(DEALER_COLS.values())].copy()
    total = len(d)
    d["machine_no"] = d["machine_no"].map(norm_code)
    d["eng_code"] = d["eng_code"].map(norm_code)
    missing = (d["machine_no"] == "") | (d["eng_code"] == "")
    d = d[~missing].copy()
    for c in ("eng_name", "dealer_name", "state", "center", "mc_status"):
        d[c] = d[c].fillna("").astype(str).str.strip()
    d["_active"] = d["mc_status"].str.lower().eq("active")
    d["installation_date"] = pd.to_datetime(d["installation_date"], errors="coerce")
    d["_created"] = pd.to_datetime(d["created_on"], errors="coerce")
    d = d.sort_values(["_active", "installation_date", "_created"], ascending=False, na_position="last", kind="stable")
    same_dups = int(d.duplicated(["machine_no", "eng_code"]).sum())
    d = d.drop_duplicates(["machine_no", "eng_code"], keep="first")
    owners = d.drop_duplicates("machine_no", keep="first").copy()
    losers = d[d.duplicated("machine_no", keep="first")].copy()
    win = owners.set_index("machine_no")["eng_code"]
    losers["chosen_eng_code"] = losers["machine_no"].map(win)
    stats = {"rows": total, "missing_code": int(missing.sum()), "exact_duplicates": same_dups,
             "machines": len(owners), "conflicts": len(losers)}
    return owners, losers, stats


def import_dealer_frame(db: Session, df: pd.DataFrame, actor: str, replace: bool = False) -> dict:
    existing = db.scalar(select(func.count()).select_from(MachineOwner))
    if existing and not replace:
        raise OwnershipError("Ownership already loaded. Re-run with replace=True to wipe and reload.")
    owners, losers, stats = prepare_owner_frame(df)
    try:
        if existing:
            for m in (OwnershipConflict, MachineOwnerHistory, MachineOwner):
                db.execute(delete(m))
        recs = owners.to_dict("records")
        for ch in _chunks(recs, 5000):
            db.execute(insert(MachineOwner), [dict(
                machine_no=r["machine_no"], eng_code=r["eng_code"], eng_name=r["eng_name"],
                dealer_name=r["dealer_name"][:200], state=r["state"], center=r["center"],
                mc_status=r["mc_status"], source="import", updated_by=actor) for r in ch])
            db.execute(insert(MachineOwnerHistory), [dict(
                machine_no=r["machine_no"], eng_code=r["eng_code"], eng_name=r["eng_name"],
                valid_from=SEED_FROM, valid_to=None, changed_by=actor, reason="initial import") for r in ch])
        for ch in _chunks(losers.to_dict("records"), 5000):
            db.execute(insert(OwnershipConflict), [dict(
                machine_no=r["machine_no"], eng_code=r["eng_code"], eng_name=r["eng_name"],
                mc_status=r["mc_status"],
                installation_date=None if pd.isna(r["installation_date"]) else r["installation_date"].date(),
                chosen_eng_code=r["chosen_eng_code"]) for r in ch])
        write_audit(db, actor, "ownership.import", str(stats))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return stats


def import_dealer_file(db: Session, data: bytes | str, actor: str, replace: bool = False) -> dict:
    src = io.BytesIO(data) if isinstance(data, bytes) else data
    df = pd.read_excel(src, sheet_name=DEALER_SHEET, dtype=object)
    return import_dealer_frame(db, df, actor, replace)


def known_engineers(db: Session) -> dict[str, str]:
    """Every engineer seen as an owner, past owner, or conflict candidate (code -> name)."""
    out: dict[str, str] = {}
    for model in (OwnershipConflict, MachineOwnerHistory, MachineOwner):
        for c, n in db.execute(select(model.eng_code, func.max(model.eng_name)).group_by(model.eng_code)):
            if n or c not in out:
                out[c] = n or ""
    return out


def search(db: Session, text: str = "", state: str = "", owner: str = "", status: str = "",
           page: int = 1, size: int = 50) -> tuple[list[MachineOwner], int]:
    size = max(1, min(size, 200))
    page = max(1, page)
    q = select(MachineOwner)
    if text:
        like = f"%{text.strip()}%"
        q = q.where(MachineOwner.machine_no.like(like.upper()) | MachineOwner.dealer_name.like(like))
    if state:
        q = q.where(MachineOwner.state == state)
    if owner:
        q = q.where(MachineOwner.eng_code == norm_code(owner))
    if status:
        q = q.where(MachineOwner.mc_status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(MachineOwner.machine_no).offset((page - 1) * size).limit(size)).all()
    return list(rows), int(total or 0)


def filter_values(db: Session) -> dict:
    states = [s for s in db.scalars(select(MachineOwner.state).distinct().order_by(MachineOwner.state)) if s]
    return {"states": states, "engineers": [{"eng_code": c, "eng_name": n} for c, n in sorted(known_engineers(db).items(), key=lambda x: x[1])]}


def history(db: Session, machine_no: str) -> list[MachineOwnerHistory]:
    return list(db.scalars(select(MachineOwnerHistory).where(MachineOwnerHistory.machine_no == norm_code(machine_no))
                           .order_by(MachineOwnerHistory.valid_from.desc(), MachineOwnerHistory.id.desc())))


def conflicts(db: Session, page: int = 1, size: int = 50) -> tuple[list[OwnershipConflict], int]:
    size = max(1, min(size, 200))
    total = db.scalar(select(func.count()).select_from(OwnershipConflict))
    rows = db.scalars(select(OwnershipConflict).order_by(OwnershipConflict.machine_no)
                      .offset((max(page, 1) - 1) * size).limit(size)).all()
    return list(rows), int(total or 0)


def unassigned(db: Session, machine_nos: Iterable[str]) -> list[str]:
    wanted = sorted({norm_code(m) for m in machine_nos} - {""})
    have: set[str] = set()
    for ch in _chunks(wanted, 2000):
        have.update(db.scalars(select(MachineOwner.machine_no).where(MachineOwner.machine_no.in_(ch))))
    return [m for m in wanted if m not in have]


def assign(db: Session, machine_nos: Iterable[str], eng_code: str, effective_from: date,
           reason: str, actor: str, eng_name: str = "") -> dict:
    eng_code = norm_code(eng_code)
    name = known_engineers(db).get(eng_code) or eng_name.strip()
    if not eng_code or not name:
        raise OwnershipError(f"Unknown engineer code '{eng_code}'. Pick an engineer from the list.")
    machines = sorted({norm_code(m) for m in machine_nos} - {""})
    if not machines:
        raise OwnershipError("No machines given.")
    changed = skipped = 0
    try:
        for ch in _chunks(machines, 500):
            cur = {o.machine_no: o for o in db.scalars(select(MachineOwner).where(MachineOwner.machine_no.in_(ch)))}
            opened = {h.machine_no: h for h in db.scalars(
                select(MachineOwnerHistory).where(MachineOwnerHistory.machine_no.in_(ch), MachineOwnerHistory.valid_to.is_(None)))}
            for m in ch:
                o, h = cur.get(m), opened.get(m)
                if o and o.eng_code == eng_code:
                    skipped += 1
                    continue
                if h and effective_from < h.valid_from:
                    raise OwnershipError(f"{m}: effective date {effective_from} is before the current owner's start {h.valid_from}.")
                if h and effective_from == h.valid_from:
                    h.eng_code, h.eng_name, h.changed_by, h.reason = eng_code, name, actor, reason
                else:
                    if h:
                        h.valid_to = effective_from
                    db.add(MachineOwnerHistory(machine_no=m, eng_code=eng_code, eng_name=name,
                                               valid_from=effective_from, changed_by=actor, reason=reason))
                if o:
                    o.eng_code, o.eng_name, o.source, o.updated_by = eng_code, name, "manual", actor
                else:
                    db.add(MachineOwner(machine_no=m, eng_code=eng_code, eng_name=name, source="manual", updated_by=actor))
                changed += 1
            db.flush()
        write_audit(db, actor, "ownership.assign",
                    f"{changed} machine(s) -> {eng_code} from {effective_from}; skipped {skipped}; reason={reason!r}")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"changed": changed, "skipped": skipped}


def transfer_preview(db: Session, from_eng: str) -> int:
    return int(db.scalar(select(func.count()).select_from(MachineOwner).where(MachineOwner.eng_code == norm_code(from_eng))) or 0)


def transfer(db: Session, from_eng: str, to_eng: str, effective_from: date, reason: str, actor: str) -> dict:
    from_eng, to_eng = norm_code(from_eng), norm_code(to_eng)
    if from_eng == to_eng:
        raise OwnershipError("From and to engineer are the same.")
    machines = list(db.scalars(select(MachineOwner.machine_no).where(MachineOwner.eng_code == from_eng)))
    if not machines:
        raise OwnershipError(f"Engineer {from_eng} owns no machines.")
    return assign(db, machines, to_eng, effective_from, reason or "transfer", actor)


def resolve_conflict(db: Session, machine_no: str, eng_code: str, effective_from: date, actor: str) -> dict:
    m = norm_code(machine_no)
    res = assign(db, [m], eng_code, effective_from, "conflict resolved", actor)
    db.execute(delete(OwnershipConflict).where(OwnershipConflict.machine_no == m))
    db.commit()
    return res


def apply_reassign_frame(db: Session, df: pd.DataFrame, default_effective: date, actor: str) -> dict:
    cols = {c.strip().lower(): c for c in df.columns}
    try:
        mc, ec = cols["machine no"], cols["eng code"]
    except KeyError:
        raise OwnershipError("File needs columns 'Machine No' and 'Eng Code' (optional 'Effective Date').")
    ed = cols.get("effective date")
    d = pd.DataFrame({"m": df[mc].map(norm_code), "e": df[ec].map(norm_code)})
    d["d"] = pd.to_datetime(df[ed], errors="coerce").dt.date if ed else default_effective
    d["d"] = d["d"].map(lambda x: default_effective if pd.isna(x) else x)
    d = d[(d.m != "") & (d.e != "")]
    changed = skipped = 0
    for (e, eff), g in d.groupby(["e", "d"]):
        r = assign(db, g["m"].tolist(), e, eff, "file import", actor)
        changed += r["changed"]
        skipped += r["skipped"]
    return {"changed": changed, "skipped": skipped, "rows": len(d)}