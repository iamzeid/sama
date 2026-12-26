"""Thread-safe atomic local JSON persistence for XP, streaks, hearts, and weak sounds."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import date
from pathlib import Path
from typing import Any

DATA_PATH = Path(os.getenv("PROGRESS_FILE", Path(__file__).resolve().parent.parent / "data" / "progress.json"))
_io_lock = threading.Lock()


def default_progress() -> dict[str, Any]:
    """Return initial learner profile state."""
    return {
        "xp": 0,
        "streak": 1,
        "last_active_date": date.today().isoformat(),
        "hearts": 5,
        "max_hearts": 5,
        "daily_goal_xp": 60,
        "daily_xp": 0,
        "completed_lessons": [],
        "attempts": 0,
        "average_accuracy": 0,
        "accuracy_sum": 0,
        "weak_sounds": {},
        "recent_history": [],
    }


def normalize_progress(data: dict[str, Any] | None) -> dict[str, Any]:
    """Merge untrusted or partial progress payloads safely onto defaults."""
    base = default_progress()
    if not isinstance(data, dict):
        return base

    for key in ("xp", "streak", "hearts", "max_hearts", "daily_goal_xp", "daily_xp", "attempts", "average_accuracy", "accuracy_sum"):
        val = data.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            base[key] = max(0, int(val))

    if isinstance(data.get("last_active_date"), str) and data["last_active_date"].strip():
        base["last_active_date"] = data["last_active_date"].strip()[:10]

    completed = data.get("completed_lessons")
    if isinstance(completed, list):
        base["completed_lessons"] = [str(item) for item in completed if isinstance(item, str)]

    weak = data.get("weak_sounds")
    if isinstance(weak, dict):
        base["weak_sounds"] = {
            str(k): max(0, int(v))
            for k, v in weak.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        }

    history = data.get("recent_history")
    if isinstance(history, list):
        base["recent_history"] = [item for item in history[-10:] if isinstance(item, dict)]

    base["max_hearts"] = max(1, base["max_hearts"])
    base["hearts"] = min(base["max_hearts"], base["hearts"])
    return base


def load_progress() -> dict[str, Any]:
    """Load persisted learner progress safely, returning defaults if missing or corrupt."""
    with _io_lock:
        if not DATA_PATH.exists():
            return default_progress()
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            return normalize_progress(data)
        except (json.JSONDecodeError, OSError):
            return default_progress()


def save_progress(progress: dict[str, Any]) -> dict[str, Any]:
    """Persist learner progress atomically to disk to prevent truncation under concurrency."""
    with _io_lock:
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(progress, indent=2, ensure_ascii=False)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(DATA_PATH.parent),
            prefix=".progress.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(payload)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_name, DATA_PATH)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return progress


def reset_progress() -> dict[str, Any]:
    """Reset learner progress back to defaults."""
    return save_progress(default_progress())
