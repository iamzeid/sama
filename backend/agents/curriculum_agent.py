"""Curriculum Planner peer agent for the LinguaSpeak Swarm.

Recommends the best next unlocked lesson tailored to learner progress and weak sounds,
then completes the turn cleanly via LangGraph `Command`.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from backend.agents.handoff import build_handoff_command, maybe_auto_handoff
from backend.curriculum import get_lesson, iter_lessons
from backend.llm import invoke_structured_fast
from backend.state import TutorState


class LessonRecommendation(BaseModel):
    lesson_id: str = Field(description="Exact ID of one lesson from the curriculum list.")
    reason: str = Field(description="One short encouraging sentence explaining why this lesson is next.")


def curriculum_planner_node(state: TutorState) -> Command:
    handoff = maybe_auto_handoff(state=state, current_agent="curriculum_planner")
    if handoff is not None:
        return handoff

    progress = state.get("progress_snapshot") or {}
    completed = progress.get("completed_lessons", [])
    weak_sounds = progress.get("weak_sounds", {})
    avg_accuracy = int(progress.get("average_accuracy", 0))

    lessons = iter_lessons()
    valid_ids = {l["id"] for l in lessons}
    catalog_summary = "; ".join(
        f"{l['id']} ({l['title']}, mode={l['mode']}, sounds={l.get('focus_sounds', [])}, done={l['id'] in completed})"
        for l in lessons
    )

    rec, model_used = invoke_structured_fast(
        schema=LessonRecommendation,
        system_prompt=(
            "You are the Curriculum Planner for an English speaking app. "
            "Pick ONE incomplete lesson (or the next review lesson if all are done) "
            "that best fits the learner's weak sounds and progress."
        ),
        user_prompt=(
            f"Lessons: {catalog_summary}\n"
            f"Average accuracy: {avg_accuracy}%\n"
            f"Weak sounds: {weak_sounds or 'none yet'}"
        ),
        task="background",
        temperature=0.2,
    )

    rec_id = rec.lesson_id if rec.lesson_id in valid_ids else lessons[0]["id"]
    lesson = get_lesson(rec_id)
    reason = rec.reason.strip()

    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "curriculum_planner",
            "action": f"Next: {lesson['title']} ({model_used})",
            "detail": reason,
        }
    )

    msg = f"Up next: {lesson['title']}. {reason}"
    updates: dict[str, Any] = {
        "recommended_lesson_id": rec_id,
        "auto_handoff_pending": False,
        "step_count": int(state.get("step_count", 0)) + 1,
        "trace": trace,
        "messages": [AIMessage(content=msg, name="curriculum_planner")],
        "final_response": state.get("final_response") or msg,
    }

    return build_handoff_command(
        state=state,
        from_agent="curriculum_planner",
        target_agent="FINISH",
        reason="Lesson recommendation complete.",
        updates=updates,
        persist_active_agent="curriculum_planner",
    )
