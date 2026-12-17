from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import threading

import pandas as pd

from app.core import config
from app.data.installation_repo import load_installation_range, set_installation_data
from app.data.pm_repo import load_pm_range, set_pm_data
from app.data.service_calls_repo import load_service_range, set_service_data
from app.data.source_map import INSTALLATION, PM, SERVICE_CALLS
from app.data.source_repo import recent_window_starts
from app.domains.pm.excel_service import dedupe_pm_rows
from app.domains.pm.outcome import apply_outcomes
from app.domains.pm.pm_images import preload_ticket_images
from app.domains.pm.rules_store import get_learned_rules
from app.shared.engineer_resolver import resolve_engineers

log = logging.getLogger("app.startup_loader")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _len(df: pd.DataFrame | None) -> int:
    return 0 if df is None else len(df)


def _concat_frames(
    recent_df: pd.DataFrame | None,
    history_df: pd.DataFrame | None,
) -> pd.DataFrame | None:
    frames = [f for f in (history_df, recent_df) if f is not None and not f.empty]
    if not frames:
        return None
    if len(frames) == 1:
        return frames[0].copy()
    return pd.concat(frames, ignore_index=True)


@dataclass
class LoaderState:
    phase: str = "idle"
    recent_months: int = 0
    window_starts: dict[str, str | None] = field(default_factory=dict)
    recent_ready: bool = False
    history_ready: bool = False
    steps_completed: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    last_error: str | None = None
    started_at: str | None = None
    recent_completed_at: str | None = None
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
            "recent_months": _state.recent_months,
            "window_starts": dict(_state.window_starts),
            "recent_ready": _state.recent_ready,
            "history_ready": _state.history_ready,
            "steps_completed": list(_state.steps_completed),
            "counts": dict(_state.counts),
            "last_error": _state.last_error,
            "started_at": _state.started_at,
            "recent_completed_at": _state.recent_completed_at,
            "history_completed_at": _state.history_completed_at,
        }


def _record_step(name: str, count: int | None = None) -> None:
    with _lock:
        _state.steps_completed.append(name)
        if count is not None:
            _state.counts[name] = count


def _safe_starts(specs) -> dict:
    starts: dict = {}
    for spec in specs:
        try:
            starts.update(recent_window_starts((spec,), config.STARTUP_RECENT_MONTHS))
        except Exception as exc:
            log.exception("Phase 1: could not find the latest date for %s", spec.table)
            starts[spec.table] = None
            with _lock:
                _state.last_error = f"window_{spec.table}: {exc}"
    return starts


def _load_recent(name: str, spec, loader, setter, starts: dict, failed: list[str]) -> pd.DataFrame | None:
    start = starts.get(spec.table)
    df = None
    if start is None:
        log.warning("Phase 1 %s: %s has no usable dated rows, skipping", name, spec.table)
    else:
        try:
            df = loader(None, date_from=start)
        except Exception as exc:
            log.exception("Phase 1 %s failed", name)
            failed.append(f"recent_{name}")
            with _lock:
                _state.last_error = f"recent_{name}: {exc}"
    setter(df)
    _record_step(f"recent_{name}", _len(df))
    log.info("Phase 1 %s loaded: %s rows (from %s)", name, _len(df), start)
    return df


def run_phase_1_recent() -> tuple[pd.DataFrame | None, pd.DataFrame | None, pd.DataFrame | None, dict]:
    with _lock:
        _state.phase = "loading_recent"
        _state.recent_months = config.STARTUP_RECENT_MONTHS
        _state.window_starts = {}
        _state.recent_ready = False
        _state.history_ready = False
        _state.steps_completed = []
        _state.counts = {}
        _state.last_error = None
        _state.started_at = _now_iso()
        _state.recent_completed_at = None
        _state.history_completed_at = None

    failed: list[str] = []
    starts = _safe_starts((SERVICE_CALLS, PM, INSTALLATION))
    with _lock:
        _state.window_starts = {t: (s.isoformat() if s else None) for t, s in starts.items()}
    log.info("Phase 1 starting, window starts: %s", _state.window_starts)

    svc = _load_recent("service", SERVICE_CALLS, load_service_range, set_service_data, starts, failed)
    pm = _load_recent("pm", PM, load_pm_range, set_pm_data, starts, failed)
    inst = _load_recent("installation", INSTALLATION, load_installation_range, set_installation_data, starts, failed)

    tickets: list[str] = []
    if pm is not None and not pm.empty and "ticket_no" in pm.columns:
        tickets = [str(t).strip() for t in pm["ticket_no"].dropna().unique().tolist() if str(t).strip()]
    try:
        img_stats = preload_ticket_images(tickets)
    except Exception as exc:
        log.exception("Phase 1 PM images preload failed")
        failed.append("recent_pm_images")
        img_stats = {}
        with _lock:
            _state.last_error = f"recent_pm_images: {exc}"
    _record_step("recent_pm_images", img_stats.get("images_cached", 0))
    log.info("Phase 1 PM images preloaded: %s", img_stats)

    with _lock:
        _state.phase = "recent_partial" if failed else "recent_ready"
        _state.recent_ready = not failed
        _state.recent_completed_at = _now_iso()

    return svc, pm, inst, starts


def _safe(step: str, failed: list[str], fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        log.exception("Phase 2 step failed: %s", step)
        failed.append(step)
        with _lock:
            _state.last_error = f"{step}: {exc}"
        return None


def _load_history(name: str, spec, loader, starts: dict, failed: list[str]) -> pd.DataFrame | None:
    start = starts.get(spec.table)
    if start is None:
        return None
    return _safe(f"history_{name}", failed, loader, None, date_to=start)


def run_phase_2_history(
    svc_recent: pd.DataFrame | None,
    pm_recent: pd.DataFrame | None,
    inst_recent: pd.DataFrame | None,
    starts: dict,
    generation: int | None = None,
) -> None:
    gen = _generation if generation is None else generation
    failed: list[str] = []

    def cancelled() -> bool:
        return _stop_event.is_set() or gen != _generation

    with _lock:
        _state.phase = "loading_history"

    try:
        if cancelled():
            return

        log.info("Phase 2 [1/4] Pulling & processing historical Service Calls (< %s)", starts.get(SERVICE_CALLS.table))
        svc_hist = _load_history("service", SERVICE_CALLS, load_service_range, starts, failed)
        if cancelled():
            return
        set_service_data(_concat_frames(svc_recent, svc_hist))
        _record_step("history_service", _len(svc_hist))

        log.info("Phase 2 [2/4] Pulling & analysing historical PM (< %s)", starts.get(PM.table))
        pm_hist = _load_history("pm", PM, load_pm_range, starts, failed)
        pm_merged = _concat_frames(pm_recent, pm_hist)
        if pm_merged is not None and not pm_merged.empty:
            pm_merged = dedupe_pm_rows(pm_merged)
            try:
                apply_outcomes(pm_merged, get_learned_rules())
            except Exception:
                log.exception("Warming PM outcome analysis failed during Phase 2")
        if cancelled():
            return
        set_pm_data(pm_merged)
        _record_step("history_pm", _len(pm_hist))

        log.info("Phase 2 [3/4] Pulling & processing historical Installation (< %s)", starts.get(INSTALLATION.table))
        inst_hist = _load_history("installation", INSTALLATION, load_installation_range, starts, failed)
        inst_merged = _concat_frames(inst_recent, inst_hist)

        log.info("Phase 2 [4/4] Running cross-domain engineer analysis on merged datasets")
        if inst_merged is not None and not inst_merged.empty:
            try:
                inst_merged = resolve_engineers(inst_merged)
            except Exception:
                log.exception("Cross-domain resolve_engineers failed in Phase 2")
        if cancelled():
            return
        set_installation_data(inst_merged)
        _record_step("history_installation", _len(inst_hist))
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
            svc, pm, inst, starts = run_phase_1_recent()
        except Exception as exc:
            log.exception("Phase 1 recent startup load failed")
            with _lock:
                _state.phase = "failed"
                _state.last_error = str(exc)
            return

        if background_history:
            _history_thread = threading.Thread(
                target=run_phase_2_history,
                args=(svc, pm, inst, starts, gen),
                name="startup-history-loader",
                daemon=True,
            )
            _history_thread.start()
        else:
            run_phase_2_history(svc, pm, inst, starts, gen)


def stop() -> None:
    _stop_event.set()
    if _history_thread is not None and _history_thread.is_alive():
        _history_thread.join(timeout=5)
