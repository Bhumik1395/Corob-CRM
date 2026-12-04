import importlib

import pytest
from fastapi import HTTPException

from app.core import config, data_source


def test_invalid_data_source_refuses_to_start(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "oracle")
    with pytest.raises(RuntimeError):
        importlib.reload(config)
    monkeypatch.setenv("DATA_SOURCE", "excel")
    importlib.reload(config)


def test_uploads_blocked_in_mysql_mode(monkeypatch):
    monkeypatch.setattr(config, "DATA_SOURCE", "mysql")
    with pytest.raises(HTTPException) as exc:
        data_source.require_excel_mode()
    assert exc.value.status_code == 409
    assert exc.value.detail["error"] == "uploads_disabled"


def test_uploads_allowed_in_excel_mode(monkeypatch):
    monkeypatch.setattr(config, "DATA_SOURCE", "excel")
    data_source.require_excel_mode()


def test_pm_loader_passes_a_slug_to_the_repo(monkeypatch):
    from app.data import pm_repo
    from app.domains.pm import cache as pm_cache

    monkeypatch.setattr(config, "DATA_SOURCE", "mysql")
    seen = []
    monkeypatch.setattr(pm_repo, "get_pm_data", lambda slug: seen.append(slug))
    pm_cache.get_pm_data("Asian Paints Ltd")
    assert seen == ["asian-paints-ltd"]

