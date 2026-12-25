"""Progress & Gamification specialist agent.

Updates XP, daily goal progress, streaks, hearts, completed lessons, and weak-sound stats.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from langchain_core.messages import AIMessage

from backend.curriculum import get_lesson
from backend.state import TutorState
from backend.storage import load_progress, save_progress


def update_progress_record(
    progress: dict[str, Any],
    lesson_id: str,
    accuracy_score: int | None,
    focus_sounds: list[str] | None = None,
    xp_bonus: int = 0,
) -> tuple[dict[str, Any], int]:
    """Pure function updating learner stats; returns (updated_progress, xp_gained)."""
    updated = dict(progress)
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    last_date = updated.get("last_active_date")
    if last_date != today:
        updated["daily_xp"] = 0
        if last_date == yesterday:
            updated["streak"] = int(updated.get("streak", 0)) + 1
        elif last_date:
            updated["streak"] = 1
        updated["last_active_date"] = today

    lesson = get_lesson(lesson_id)
    xp_gained = xp_bonus
    weak = dict(updated.get("weak_sounds", {}))
    hearts = int(updated.get("hearts", 5))
    max_hearts = int(updated.get("max_hearts", 5))

    if accuracy_score is not None:
        updated["attempts"] = int(updated.get("attempts", 0)) + 1
        updated["accuracy_sum"] = int(updated.get("accuracy_sum", 0)) + int(accuracy_score)
        updated["average_accuracy"] = int(round(updated["accuracy_sum"] / max(updated["attempts"], 1)))

        if accuracy_score >= 85:
            xp_gained += int(lesson.get("xp_reward", 20))
            if lesson_id not in updated.get("completed_lessons", []):
                updated["completed_lessons"] = [*updated.get("completed_lessons", []), lesson_id]
        elif accuracy_score >= 60:
            xp_gained += max(10, int(lesson.get("xp_reward", 20) * 0.6))
            for sound in focus_sounds or []:
                weak[sound] = int(weak.get(sound, 0)) + 1
        else:
            xp_gained += 5
            hearts = max(0, hearts - 1)
            for sound in focus_sounds or []:
                weak[sound] = int(weak.get(sound, 0)) + 2

        history = list(updated.get("recent_history", []))
        history.append(
            {
                "lesson_id": lesson_id,
                "lesson_title": lesson["title"],
                "accuracy": accuracy_score,
                "xp_gained": xp_gained,
                "date": today,
            }
        )
        updated["recent_history"] = history[-10:]

    updated["hearts"] = min(max_hearts, hearts)
    updated["weak_sounds"] = weak
    updated["xp"] = int(updated.get("xp", 0)) + xp_gained
    updated["daily_xp"] = int(updated.get("daily_xp", 0)) + xp_gained
    return updated, xp_gained


def progress_tracker_node(state: TutorState) -> dict[str, Any]:
    """LangGraph worker node that persists XP, hearts, streak, and weak-sound counts."""
    current = load_progress()
    report = state.get("pronunciation_report")
    lesson_id = state.get("lesson_id") or "u1-l1"

    accuracy = int(report["accuracy_score"]) if report else None
    focus_sounds = list(report.get("focus_sounds", [])) if report else []
    bonus = 10 if (state.get("conversation_reply") and not report) else 0

    updated, xp_gained = update_progress_record(
        progress=current,
        lesson_id=lesson_id,
        accuracy_score=accuracy,
        focus_sounds=focus_sounds,
        xp_bonus=bonus,
    )
    save_progress(updated)

    visited = list(state.get("visited_agents", []))
    visited.append("progress_tracker")
    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "progress_tracker",
            "action": f"Awarded +{xp_gained} XP",
            "detail": f"Total {updated['xp']} XP · {updated['streak']}-day streak · {updated['hearts']} hearts",
        }
    )

    msg = f"Progress saved: +{xp_gained} XP (total {updated['xp']} XP)."
    return {
        "progress_snapshot": updated,
        "last_xp_gained": xp_gained,
        "visited_agents": visited,
        "step_count": state.get("step_count", 0) + 1,
        "trace": trace,
        "messages": [AIMessage(content=msg, name="progress_tracker")],
    }
