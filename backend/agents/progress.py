"""Progress & Gamification peer agent for the LinguaSpeak Swarm.

Updates XP, daily goal progress, streaks, hearts, completed lessons, and weak-sound stats,
reports status when requested, and hands off directly to `curriculum_planner` on the final
exercise of a pronunciation drill.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import Command

from backend.agents.handoff import build_handoff_command, maybe_auto_handoff
from backend.curriculum import get_lesson
from backend.state import TutorState
from backend.storage import normalize_progress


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


def progress_tracker_node(state: TutorState) -> Command:
    """Swarm peer node that saves XP/stats, reports status, or hands off to curriculum_planner."""
    handoff = maybe_auto_handoff(state=state, current_agent="progress_tracker")
    if handoff is not None:
        return handoff

    current = normalize_progress(state.get("progress_snapshot"))
    report = state.get("pronunciation_report")
    reply = state.get("conversation_reply")
    visited = list(state.get("visited_agents", []))
    trace = list(state.get("trace", []))

    # Direct status check without mutating XP or hearts.
    if state.get("intent") == "status" or (report is None and not reply):
        completed_count = len(current.get("completed_lessons", []))
        summary = (
            f"You have {current['xp']} XP, a {current['streak']}-day streak, "
            f"{current['hearts']} hearts, and {completed_count} completed lessons."
        )
        trace.append(
            {
                "agent": "progress_tracker",
                "action": "Reported status",
                "detail": f"{current['xp']} XP · {current['streak']}-day streak · {current['hearts']} hearts",
            }
        )
        return build_handoff_command(
            state=state,
            from_agent="progress_tracker",
            target_agent="FINISH",
            reason="Progress status reported.",
            updates={
                "progress_snapshot": current,
                "last_xp_gained": 0,
                "auto_handoff_pending": False,
                "step_count": int(state.get("step_count", 0)) + 1,
                "trace": trace,
                "messages": [AIMessage(content=summary, name="progress_tracker")],
                "final_response": state.get("final_response") or summary,
            },
            persist_active_agent=state.get("active_agent") or "progress_tracker",
        )

    lesson_id = state.get("lesson_id") or "u1-l1"
    accuracy = int(report["accuracy_score"]) if report else None
    focus_sounds = list(report.get("focus_sounds", [])) if report else []
    bonus = 10 if (reply and not report) else 0

    updated, xp_gained = update_progress_record(
        progress=current,
        lesson_id=lesson_id,
        accuracy_score=accuracy,
        focus_sounds=focus_sounds,
        xp_bonus=bonus,
    )

    trace.append(
        {
            "agent": "progress_tracker",
            "action": f"Awarded +{xp_gained} XP",
            "detail": f"Total {updated['xp']} XP · {updated['streak']}-day streak · {updated['hearts']} hearts",
        }
    )

    msg = f"Progress saved: +{xp_gained} XP (total {updated['xp']} XP)."
    updates: dict[str, Any] = {
        "progress_snapshot": updated,
        "last_xp_gained": xp_gained,
        "auto_handoff_pending": False,
        "step_count": int(state.get("step_count", 0)) + 1,
        "trace": trace,
        "messages": [AIMessage(content=msg, name="progress_tracker")],
        "final_response": state.get("final_response") or msg,
    }

    # On the final card of a pronunciation drill, hand off directly to curriculum_planner.
    if (
        report is not None
        and state.get("is_last_exercise")
        and "curriculum_planner" not in visited
    ):
        return build_handoff_command(
            state=state,
            from_agent="progress_tracker",
            target_agent="curriculum_planner",
            reason="Final drill exercise saved; recommend next lesson.",
            updates=updates,
            persist_active_agent="curriculum_planner",
        )

    # Preserve the conversational peer (`pronunciation_coach` or `speaking_partner`) as sticky active_agent.
    return build_handoff_command(
        state=state,
        from_agent="progress_tracker",
        target_agent="FINISH",
        reason="Progress saved; turn complete.",
        updates=updates,
        persist_active_agent=state.get("active_agent") or "pronunciation_coach",
    )
