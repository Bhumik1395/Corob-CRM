from __future__ import annotations

import pandas as pd

from app.domains._common import month_bounds, norm_code

from . import rules


def _lower(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().str.lower()


def _prep_service(df: pd.DataFrame, start, end) -> pd.DataFrame:
    s = df.copy()
    for c in ("eng_name", "state"):
        if c not in s:
            s[c] = ""
    s["eng_code"] = s["eng_code"].map(norm_code)
    s["machine_no"] = s["machine_no"].map(norm_code)
    s["call_date"] = pd.to_datetime(s["call_date"], errors="coerce")
    s = s[(s["eng_code"] != "") & (s["call_date"] >= start) & (s["call_date"] < end)].copy()
    s["st"], s["vv"], s["stat"] = _lower(s["service_type"]), _lower(s["visit_verification"]), _lower(s["status"])
    s["fv"] = s["first_visit"].astype(str).str.strip().str.upper().eq("TRUE")
    return s


def _prep_pm(df: pd.DataFrame, start, end) -> pd.DataFrame:
    p = df.copy()
    for c in ("eng_name", "state"):
        if c not in p:
            p[c] = ""
    p["eng_code"] = p["eng_code"].map(norm_code)
    p["close_date"] = pd.to_datetime(p["close_date"], errors="coerce")
    return p[(p["eng_code"] != "") & (p["close_date"] >= start) & (p["close_date"] < end)].copy()


def short_staff_by_engineer(base: pd.DataFrame, owners: pd.DataFrame) -> tuple[pd.Series, int]:
    if base.empty:
        return pd.Series(dtype="int64"), 0
    b = base[["eng_code", "machine_no", "call_date"]].reset_index(drop=True)
    o = owners.rename(columns={"eng_code": "owner"}).copy()
    o["machine_no"] = o["machine_no"].map(norm_code)
    o["owner"] = o["owner"].map(norm_code)
    o["valid_from"] = pd.to_datetime(o["valid_from"])
    o["valid_to"] = pd.to_datetime(o["valid_to"])
    known = set(o["machine_no"])
    unowned = int((~b["machine_no"].isin(known)).sum())
    m = b.reset_index().merge(o[["machine_no", "owner", "valid_from", "valid_to"]], on="machine_no", how="inner")
    d = m["call_date"].dt.normalize()
    m = m[(m["valid_from"] <= d) & (m["valid_to"].isna() | (d < m["valid_to"]))]
    m = m.drop_duplicates("index", keep="last")
    return m[m["owner"] != m["eng_code"]].groupby("eng_code").size(), unowned


def compute_point_table(service: pd.DataFrame, pm: pd.DataFrame, open_installation: pd.Series | None,
                        owners: pd.DataFrame, manual: dict, year: int, month: int, state: str = "",
                        short_staff_scope: str = "calls", names: dict | None = None) -> tuple[list[dict], dict]:
    """short_staff_scope: 'calls' = same rows as 'Calls' (Service + Physical);
    'all' = every non-GData service row. (Open question Q11, default 'calls'.)"""
    start, end = month_bounds(year, month)
    s, p = _prep_service(service, start, end), _prep_pm(pm, start, end)

    calls = s[(s["st"] == "service") & (s["vv"] == "physical")]
    thd = s[s["st"] != "gdata"]
    n = lambda df: df.groupby("eng_code").size()
    per_machine = calls.groupby(["eng_code", "machine_no"]).size()
    repeated = per_machine[per_machine > 1].groupby("eng_code").sum()
    base = calls if short_staff_scope == "calls" else thd
    short, unowned = short_staff_by_engineer(base, owners)

    metrics = pd.DataFrame({
        "calls": n(calls), "undernorm": n(calls[calls["stat"] == "undernorm"]), "first_visit": n(calls[calls["fv"]]),
        "thd_total": n(thd), "thd_online": n(thd[thd["vv"] == "online"]),
        "repeated": repeated, "short_staff": short, "pm_done": n(p) if len(p) else pd.Series(dtype="int64"),
    })
    roster = set(s["eng_code"]) | set(p["eng_code"])
    metrics = metrics.reindex(sorted(roster)).fillna(0).astype(int)

    both = pd.concat([s[["eng_code", "eng_name", "state"]], p[["eng_code", "eng_name", "state"]]])
    def first_nonblank(col):
        x = both[both[col].fillna("").astype(str).str.strip() != ""]
        return x.groupby("eng_code")[col].agg(lambda v: v.value_counts().idxmax())
    name_of, state_of = first_nonblank("eng_name"), first_nonblank("state")

    rows = []
    for code, r in metrics.iterrows():
        st = state_of.get(code, "")
        if state and st != state:
            continue
        man = manual.get(code, {})
        inst = man.get("installation_open")
        if inst is None and open_installation is not None:
            inst = int(open_installation.get(code, 0))
        m = {**r.to_dict(), "install_open": inst,
             "eff_pm_pct": man.get("effective_pm_pct") if man.get("effective_pm_pct") is not None else rules.DEFAULT_EFF_PM,
             "dealer_rating": man.get("dealer_rating") if man.get("dealer_rating") is not None else rules.DEFAULT_DEALER,
             "rapl": man.get("rapl") if man.get("rapl") is not None else rules.DEFAULT_RAPL}
        rows.append({
            "emp_code": code, "name": name_of.get(code) or (names or {}).get(code, ""), "state": st,
            "calls": m["calls"], "undernorm": m["undernorm"], "first_visit": m["first_visit"],
            "thd_total": m["thd_total"], "thd_online": m["thd_online"], "pm_done": m["pm_done"],
            "repeated": m["repeated"], "short_staff": m["short_staff"], "install_open": inst,
            "no_calls": m["calls"] == 0, "install_missing": inst is None,
            "eff_pm_pct": m["eff_pm_pct"], "dealer_rating": m["dealer_rating"], "rapl": m["rapl"],
            "remark": man.get("remark", ""), **rules.score(m),
        })
    rows.sort(key=lambda x: (x["name"] or x["emp_code"]).lower())
    return rows, {"calls_on_unowned_machines": unowned, "engineers": len(rows)}