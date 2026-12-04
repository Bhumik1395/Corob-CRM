import os

import pandas as pd
import pytest

PM_XLSX = os.getenv("PARITY_PM_XLSX")
pytestmark = pytest.mark.skipif(
    not PM_XLSX or not os.getenv("SOURCE_DB_HOST"),
    reason="set PARITY_PM_XLSX and SOURCE_DB_* to run",
)


def _norm(df, key):
    return (
        df.sort_values(key).reset_index(drop=True)
        .reindex(sorted(df.columns), axis=1)
    )


def test_pm_excel_vs_mysql(monkeypatch):
    from app.core import config
    monkeypatch.setattr(config, "DATA_SOURCE", "mysql")
    from app.data.pm_repo import get_all_pm_data
    from app.domains.pm.excel_service import dedupe_pm_rows, process_pm_dataframe

    excel = dedupe_pm_rows(process_pm_dataframe(pd.read_excel(PM_XLSX, sheet_name="PM Data")))
    mysql = get_all_pm_data()
    key = ["ticket_no"]
    pd.testing.assert_frame_equal(
        _norm(excel, key), _norm(mysql, key), check_dtype=False, check_like=True
    )

