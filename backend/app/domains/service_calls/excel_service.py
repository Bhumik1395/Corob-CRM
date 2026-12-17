import pandas as pd
from app.domains.service_calls.schema_contract import COLUMN_MAP

DB_STATUS_HEADER = "Status"
REQUIRED_COLUMNS = ("call_date", "eng_code", "status", "machine_no", "loc_up_rem")


def _norm(name: str) -> str:
    return name.strip().lower().replace(" ", "_").replace(".", "").replace("/", "_")


def _to_dt(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    return pd.to_datetime(series, errors="coerce", format="mixed")


def process_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    status_src = df[DB_STATUS_HEADER] if DB_STATUS_HEADER in df.columns else None

    df = df.rename(columns=COLUMN_MAP)
    df.columns = [_norm(c) for c in df.columns]

    if "status" not in df.columns and status_src is not None:
        df["status"] = status_src.to_numpy()

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            f"Service data is missing required columns {missing}; available columns: {list(df.columns)}"
        )

    df["call_date"] = _to_dt(df["call_date"])

    df["eng_code"] = df["eng_code"].astype(str).str.strip()

    for col in [
        "customer", "state", "region", "status", "employee_name",
        "loc_up_rem", "supervisor", "dealer_code", "dealer_name", "city", "remarks",
    ]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()
            df[col] = df[col].replace({"nan": "", "None": ""})

    if "call_attended_date" in df.columns:
        df["call_attended_date"] = _to_dt(df["call_attended_date"])
        df["visit_type"] = df["call_attended_date"].notna().map({True: "Physical", False: "Online"})
    else:
        df["visit_type"] = "Unknown"

    if "service_type" in df.columns:
        df["service_type"] = df["service_type"].astype(str).str.strip().str.title()
        df["service_type"] = df["service_type"].replace({"Nan": "", "None": ""})
    else:
        df["service_type"] = ""

    df["under_norm"] = df["status"] == "Undernorm"

    df["loc_up_rem"] = df["loc_up_rem"].str.title()

    if "call_attended_date" in df.columns:
        time_to_attend = (df["call_attended_date"] - df["call_date"]).dt.total_seconds() / 3600
        df["time_to_attend_hours"] = time_to_attend.where(time_to_attend >= 0)

    if "call_close_date" in df.columns:
        df["call_close_date"] = _to_dt(df["call_close_date"])
        time_to_resolve = (df["call_close_date"] - df["call_date"]).dt.total_seconds() / 3600
        df["time_to_resolve_hours"] = time_to_resolve.where(time_to_resolve >= 0)

    df = df.dropna(subset=["call_date", "machine_no"])
    return df
