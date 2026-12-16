from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceTable:
    table: str
    company_col: str
    date_col: str | None = None
    columns: dict = field(default_factory=dict)
    order_by: str | None = None


PM = SourceTable(
    table="table_pm",
    company_col="m_plant_cd",
    date_col="call_date",
    order_by="Ticket_no",
    columns={
        "m_plant_cd": "Master Customer",
        "Ticket_no": "Ticket No",
    },
)

INSTALLATION = SourceTable(
    table="table_installation",
    company_col="com_name",
    date_col="install_date",
    columns={
        "com_name": "Customer Name",
    },
)

SERVICE_CALLS = SourceTable(
    table="table_service_calls",
    company_col="com_name",
    date_col="call_date",
    columns={
        "com_name": "Company",
    },
)

ALL_TABLES = (PM, INSTALLATION, SERVICE_CALLS)
