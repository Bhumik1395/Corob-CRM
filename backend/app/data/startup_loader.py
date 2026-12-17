from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import logging
import threading

import pandas as pd

from app.data.installation_repo import load_installation_range, set_installation_data
from app.data.pm_repo import load_pm_range, set_pm_data
from app.data.service_calls_repo import load_service_range, set_service_data
from app.domains.pm.excel_service import dedupe_pm_rows
from app.domains.pm.outcome import apply_outcomes
from app.domains.pm.pm_images import preload_ticket_images
from app.domains.pm.rules_store import get_learned_rules
from app.shared.engineer_resolver import resolve_engineers

log = logging.getLogger("app.startup_loader")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _current_year_bounds(today: date | None = None) -> tuple[date, date]:
    d = today or date.today()
    return date(d.year, 1, 1), date(d.year + 1, 1, 1)


def _concat_frames(
    current_df: pd.DataFrame | None,
    history_df: pd.DataFrame | None,
) -> pd.DataFrame | None:
    frames = [f for f in (history_df, current_df) if f is not None and not f.empty]
    if not frames:
        return None
    if len(frames) == 1:
        return frames[0].copy()
    return pd.concat(frames, ignore_index=True)


@dataclass
class LoaderState:
    phase: str = "idle"
    current_year: int = field(default_factory=lambda: date.today().year)
    current_year_ready: bool = False
    history_ready: bool = False
    steps_completed: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    last_error: str | None = None
    started_at: str | None = None
    current_year_completed_at: str | None = None
    history_completed_at: str | None = None


_lock = threading.Lock()
_run_lock = threading.Lock()
_stop_event = threading.Event()
_history_thread: threading.Thread | None = None
_state = LoaderState()
_generation = 0


def get_status() -> dict:
    with _lock:
        return {
            "phase": _state.phase,
            "current_year": _state.current_year,
            "current_year_ready": _state.current_year_ready,
            "history_ready": _state.history_ready,
            "steps_completed": list(_state.steps_completed),
            "counts": dict(_state.counts),
            "last_error": _state.last_error,
            "started_at": _state.started_at,
            "current_year_completed_at": _state.current_year_completed_at,
            "history_completed_at": _state.history_completed_at,
        }


def _record_step(name: str, count: int | None = None) -> None:
    with _lock:
        _state.steps_completed.append(name)
        if count is not None:
            _state.counts[name] = count


def run_phase_1_current_year() -> tuple[pd.DataFrame | None, pd.DataFrame | None, pd.DataFrame | None]:
    year_start, year_end = _current_year_bounds()
    with _lock:
        _state.phase = "loading_current_year"
        _state.current_year = year_start.year
        _state.current_year_ready = False
        _state.history_ready = False
        _state.steps_completed = []
        _state.counts = {}
        _state.last_error = None
        _state.started_at = _now_iso()
        _state.current_year_completed_at = None
        _state.history_completed_at = None

    log.info("Phase 1 starting for year %s (%s to %s)", year_start.year, year_start, year_end)

    svc_cy = load_service_range(None, date_from=year_start, date_to=year_end)
    set_service_data(svc_cy)
    _record_step("current_year_service", 0 if svc_cy is None else len(svc_cy))
    log.info("Phase 1 [1/4] Current-year Service loaded: %s rows", 0 if svc_cy is None else len(svc_cy))

    pm_cy = load_pm_range(None, date_from=year_start, date_to=year_end)
    set_pm_data(pm_cy)
    _record_step("current_year_pm", 0 if pm_cy is None else len(pm_cy))
    log.info("Phase 1 [2/4] Current-year PM loaded: %s rows", 0 if pm_cy is None else len(pm_cy))

    inst_cy = load_installation_range(None, date_from=year_start, date_to=year_end)
    set_installation_data(inst_cy)
    _record_step("current_year_installation", 0 if inst_cy is None else len(inst_cy))
    log.info("Phase 1 [3/4] Current-year Installation loaded: %s rows", 0 if inst_cy is None else len(inst_cy))

    tickets: list[str] = []
    if pm_cy is not None and not pm_cy.empty and "ticket_no" in pm_cy.columns:
        tickets = [str(t).strip() for t in pm_cy["ticket_no"].dropna().unique().tolist() if str(t).strip()]
    img_stats = preload_ticket_images(tickets)
    _record_step("current_year_pm_images", img_stats.get("images_cached", 0))
    log.info("Phase 1 [4/4] Current-year PM Images preloaded: %s", img_stats)

    with _lock:
        _state.phase = "current_year_ready"
        _state.current_year_ready = True
        _state.current_year_completed_at = _now_iso()

    return svc_cy, pm_cy, inst_cy


def _safe(step: str, failed: list[str], fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        log.exception("Phase 2 step failed: %s", step)
        failed.append(step)
        with _lock:
            _state.last_error = f"{step}: {exc}"
        return None


def run_phase_2_history(
    svc_cy: pd.DataFrame | None,
    pm_cy: pd.DataFrame | None,
    inst_cy: pd.DataFrame | None,
    generation: int | None = None,
) -> None:
    gen = _generation if generation is None else generation
    year_start, _ = _current_year_bounds()
    failed: list[str] = []

    def cancelled() -> bool:
        return _stop_event.is_set() or gen != _generation

    with _lock:
        _state.phase = "loading_history"

    try:
        if cancelled():
            return

        log.info("Phase 2 [1/4] Pulling & processing historical Service Calls (< %s)", year_start)
        svc_hist = _safe("history_service", failed, load_service_range, None, date_to=year_start)
        if cancelled():
            return
        set_service_data(_concat_frames(svc_cy, svc_hist))
        _record_step("history_service", 0 if svc_hist is None else len(svc_hist))

        log.info("Phase 2 [2/4] Pulling & analysing historical PM (< %s)", year_start)
        pm_hist = _safe("history_pm", failed, load_pm_range, None, date_to=year_start)
        pm_merged = _concat_frames(pm_cy, pm_hist)
        if pm_merged is not None and not pm_merged.empty:
            pm_merged = dedupe_pm_rows(pm_merged)
            try:
                apply_outcomes(pm_merged, get_learned_rules())
            except Exception:
                log.exception("Warming PM outcome analysis failed during Phase 2")
        if cancelled():
            return
        set_pm_data(pm_merged)
        _record_step("history_pm", 0 if pm_hist is None else len(pm_hist))

        log.info("Phase 2 [3/4] Pulling & processing historical Installation (< %s)", year_start)
        inst_hist = _safe("history_installation", failed, load_installation_range, None, date_to=year_start)
        inst_merged = _concat_frames(inst_cy, inst_hist)

        log.info("Phase 2 [4/4] Running cross-domain engineer analysis on merged datasets")
        if inst_merged is not None and not inst_merged.empty:
            try:
                inst_merged = resolve_engineers(inst_merged)
            except Exception:
                log.exception("Cross-domain resolve_engineers failed in Phase 2")
        if cancelled():
            return
        set_installation_data(inst_merged)
        _record_step("history_installation", 0 if inst_hist is None else len(inst_hist))
        _record_step("history_analysis_complete")

        with _lock:
            _state.phase = "history_partial" if failed else "ready"
            _state.history_ready = not failed
            _state.history_completed_at = _now_iso()
        log.info("Phase 2 finished, failed steps: %s", failed or "none")
    except Exception as exc:
        log.exception("Phase 2 history pull/analysis failed")
        with _lock:
            _state.phase = "history_failed"
            _state.last_error = str(exc)

def start_startup_load(background_history: bool = True) -> None:
    global _history_thread, _generation
    with _run_lock:
        _stop_event.set()
        old = _history_thread
        if old is not None and old.is_alive():
            old.join(timeout=5)
        _generation += 1
        gen = _generation
        _stop_event.clear()

        try:
            svc_cy, pm_cy, inst_cy = run_phase_1_current_year()
        except Exception as exc:
            log.exception("Phase 1 current-year startup load failed")
            with _lock:
                _state.phase = "failed"
                _state.last_error = str(exc)
            raise

        if background_history:
            _history_thread = threading.Thread(
                target=run_phase_2_history,
                args=(svc_cy, pm_cy, inst_cy, gen),
                name="startup-history-loader",
                daemon=True,
            )
            _history_thread.start()
        else:
            run_phase_2_history(svc_cy, pm_cy, inst_cy, gen)


def stop() -> None:
    _stop_event.set()
    if _history_thread is not None and _history_thread.is_alive():
        _history_thread.join(timeout=5)

