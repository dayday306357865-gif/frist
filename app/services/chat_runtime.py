from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

_LOCK = threading.Lock()
_RUNS: dict[str, dict[str, Any]] = {}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_run(run_id: str, payload: dict[str, Any]) -> None:
    with _LOCK:
        _RUNS[run_id] = {
            "run_id": run_id,
            "status": "queued",
            "payload": payload,
            "events": [],
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }


def add_event(run_id: str, event: dict[str, Any]) -> None:
    with _LOCK:
        run = _RUNS.get(run_id)
        if not run:
            return
        run["events"].append(
            {
                "ts": _utc_now(),
                **event,
            }
        )
        run["updated_at"] = _utc_now()


def set_status(run_id: str, status: str) -> None:
    with _LOCK:
        run = _RUNS.get(run_id)
        if not run:
            return
        run["status"] = status
        run["updated_at"] = _utc_now()


def get_run(run_id: str) -> dict[str, Any] | None:
    with _LOCK:
        run = _RUNS.get(run_id)
        if not run:
            return None
        return {
            "run_id": run["run_id"],
            "status": run["status"],
            "payload": dict(run["payload"]),
            "events": list(run["events"]),
            "created_at": run["created_at"],
            "updated_at": run["updated_at"],
        }

