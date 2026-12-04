from datetime import date
import pandas as pd
import pytest

from app.core import config
from app.data import startup_loader
from app.data.ttl_cache import cache


@pytest.fixture(autouse=True)
def _reset_cache():
    cache.clear()
    yield
    cache.clear()


def test_startup_sequence_runs_current_year_then_history_in_order(monkeypatch):
    events: list[tuple] = []

    def fake_svc(slug=None, date_from=None, date_to=None):
        phase = "cy" if date_from is not None else "hist"
        events.append(("service", phase, date_from, date_to))
        return pd.DataFrame({"call_date": [pd.Timestamp("2026-01-10")], "machine_no": ["M1"]})

    def fake_pm(slug=None, date_from=None, date_to=None):
        phase = "cy" if date_from is not None else "hist"
        events.append(("pm", phase, date_from, date_to))
        return pd.DataFrame({
            "ticket_no": [f"T-{phase}"],
            "company": ["Other Corp" if phase == "hist" else "Acme Corp"],
            "call_date": [pd.Timestamp("2026-01-10")],
            "remarks": ["PM done"],
            "is_closed": [True],
        })

    def fake_inst(slug=None, date_from=None, date_to=None):
        phase = "cy" if date_from is not None else "hist"
        events.append(("installation", phase, date_from, date_to))
        return pd.DataFrame({"install_date": [pd.Timestamp("2026-01-10")], "machine_no": ["M1"]})

    def fake_imgs(tickets):
        events.append(("pm_images", list(tickets)))
        return {"configured": True, "tickets_requested": len(tickets), "tickets_cached": len(tickets), "images_cached": len(tickets)}

    monkeypatch.setattr(startup_loader, "load_service_range", fake_svc)
    monkeypatch.setattr(startup_loader, "load_pm_range", fake_pm)
    monkeypatch.setattr(startup_loader, "load_installation_range", fake_inst)
    monkeypatch.setattr(startup_loader, "preload_ticket_images", fake_imgs)
    monkeypatch.setattr(startup_loader, "get_learned_rules", lambda: [])
    monkeypatch.setattr(startup_loader, "apply_outcomes", lambda df, rules: df)
    monkeypatch.setattr(startup_loader, "dedupe_pm_rows", lambda df: df)
    monkeypatch.setattr(startup_loader, "resolve_engineers", lambda df: df)

    startup_loader.start_startup_load(background_history=False)

    y = date.today().year
    assert events == [
        ("service", "cy", date(y, 1, 1), date(y + 1, 1, 1)),
        ("pm", "cy", date(y, 1, 1), date(y + 1, 1, 1)),
        ("installation", "cy", date(y, 1, 1), date(y + 1, 1, 1)),
        ("pm_images", ["T-cy"]),
        ("service", "hist", None, date(y, 1, 1)),
        ("pm", "hist", None, date(y, 1, 1)),
        ("installation", "hist", None, date(y, 1, 1)),
    ]
    st = startup_loader.get_status()
    assert st["current_year_ready"] is True
    assert st["history_ready"] is True
    assert st["phase"] == "ready"


def test_list_companies_returns_all_pm_companies_in_mysql_mode(monkeypatch):
    from app.api import companies

    monkeypatch.setattr(config, "DATA_SOURCE", "mysql")
    cache.pin(("pm", "__all__"), pd.DataFrame({
        "company": ["Asian Paints Ltd", "Kansai Nerolac", "Berger Paints", "AKZO Nobel Paints"],
    }))

    assert companies.list_companies() == [
        "AKZO Nobel Paints",
        "Asian Paints Ltd",
        "Berger Paints",
        "Kansai Nerolac",
    ]

