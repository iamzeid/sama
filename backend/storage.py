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


def load_progress() -> dict[str, Any]:
    """Load persisted learner progress safely, returning defaults if missing or corrupt."""
    with _io_lock:
        if not DATA_PATH.exists():
            return default_progress()
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return default_progress()
            base = default_progress()
            base.update(data)
            return base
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
