import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceTable:
    table: str
    company_col: str
    date_col: str | None = None
    columns: dict = field(default_factory=dict)
    order_by: str | None = None


PM = SourceTable(
    table=os.getenv("SRC_TABLE_PM", "table_pm"),
    company_col="m_plant_cd",
    date_col="call_date",
    order_by="Ticket_no",
    columns={
        "Ticket_no": "Ticket No",
        "m_plant_cd": "Master Customer",
        "com_name": "Customer Name",
        "deal_region": "Region",
        "state_nm": "ZM/State",
        "m_equip_serial_no": "Machine No.",
        "m_equip_model": "Machine Make/Model",
        "call_date": "Call Date",
        "call_attended_date": "Call Attended date",
        "call_resolved_date": "Call Close Date",
        "call_st": "Call Status",
        "cat": "LOC/UP/REM",
        "se_code": "Eng Code",
        "owned_by": "Owned By",
        "tl_name": "Call Forwarded to",
        "status_otp": "Customer Satisfaction Status",
        "Feedback": "Feedback",
        "m_sap_cd": "Dealer Code",
        "deal_name": "Dealer Name",
        "location_nm": "City/Location",
        "call_closure_address": "Call Closure Address",
        "m_remark": "Remarks/Solution Provided",
    },
)

INSTALLATION = SourceTable(
    table=os.getenv("SRC_TABLE_INSTALLATION", "table_installation"),
    company_col="com_name",
    date_col="install_date",
    columns={
        "com_name": "Customer Name",
        "m_sap_cd": "Dealer Code",
        "deal_name": "Dealer Name",
        "m_equip_model": "m_equip_model",
        "m_equip_serial_no": "Machine No.",
        "install_date": "Installation Date",
        "actv_status": "MC Status",
        "cat": "LOC/UP/REM",
        "deal_region": "deal_region",
        "state_nm": "ZM/State",
        "location_nm": "City/Location",
        "se_code": "Eng Code",
        "se_name": "Eng Name",
        "tl_name": "Supervisor",
    },
)

SERVICE_CALLS = SourceTable(
    table=os.getenv("SRC_TABLE_SERVICE", "table_service_calls"),
    company_col="com_name",
    date_col="call_date",
    columns={
        "com_name": "Customer Name",
        "state_nm": "ZM/State",
        "deal_region": "Region",
        "m_equip_serial_no": "Machine No.",
        "call_st": "Status",
        "call_date": "Call Date",
        "service_type": "Service Type",
        "se_code": "Eng Code",
        "owned_by": "Owned By",
        "call_attended_date": "Call Attended date",
        "call_resolved_date": "Call Close Date",
        "cat": "LOC/UP/REM",
        "tl_name": "Call Forwarded to",
        "m_sap_cd": "Dealer Code",
        "deal_name": "Dealer Name",
        "location_nm": "City/Location",
        "m_remark": "Remarks/Solution Provided",
    },
)

ALL_TABLES = (PM, INSTALLATION, SERVICE_CALLS)