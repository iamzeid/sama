"""Lightweight local JSON persistence for XP, streaks, hearts, and weak sounds."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

DATA_PATH = Path(os.getenv("PROGRESS_FILE", Path(__file__).resolve().parent.parent / "data" / "progress.json"))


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
    """Load persisted learner progress, creating a fresh file if needed."""
    if not DATA_PATH.exists():
        return default_progress()
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        base = default_progress()
        base.update(data)
        return base
    except (json.JSONDecodeError, OSError):
        return default_progress()


def save_progress(progress: dict[str, Any]) -> dict[str, Any]:
    """Persist learner progress safely to disk."""
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(progress, indent=2, ensure_ascii=False), encoding="utf-8")
    return progress


def reset_progress() -> dict[str, Any]:
    """Reset learner progress back to defaults."""
    return save_progress(default_progress())
