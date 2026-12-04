import pandas as pd
import pytest

from app.data import pm_repo, source_repo
from app.data.source_map import PM
from app.data.ttl_cache import cache


@pytest.fixture(autouse=True)
def _clear():
    cache.clear()
    yield
    cache.clear()


def test_select_sql_uses_placeholders_not_values():
    sql = source_repo.select_sql(PM, n_company=2)
    assert sql.count("%s") == 2
    assert "WHERE" in sql and "IN (%s, %s)" in sql


def test_select_sql_aliases_to_excel_headers():
    sql = source_repo.select_sql(PM)
    for src, hdr in PM.columns.items():
        assert f"`{src}` AS `{hdr}`" in sql


def test_company_filter_is_pushed_to_sql(monkeypatch):
    seen = {}

    def fake_fetch(sql, params=()):
        seen["sql"], seen["params"] = sql, params
        return pd.DataFrame(columns=list(PM.columns.values()))

    monkeypatch.setattr(source_repo, "fetch_df", fake_fetch)
    monkeypatch.setattr(source_repo, "company_names_for", lambda spec, slug: ["Acme Ltd"])
    pm_repo.get_pm_data("acme-ltd")
    assert seen["params"] == ("Acme Ltd",)
    assert "WHERE" in seen["sql"]


def test_unknown_company_returns_none_and_never_queries_all(monkeypatch):
    calls = []
    monkeypatch.setattr(source_repo, "fetch_df", lambda *a, **k: calls.append(a) or pd.DataFrame())
    monkeypatch.setattr(source_repo, "company_names_for", lambda spec, slug: [])
    assert pm_repo.get_pm_data("nobody") is None
    assert calls == []


def test_cache_returns_copies():
    first = cache.get_or_load("k", lambda: pd.DataFrame({"a": [1]}))
    first["b"] = 2
    second = cache.get_or_load("k", lambda: pd.DataFrame({"a": [9]}))
    assert "b" not in second.columns

