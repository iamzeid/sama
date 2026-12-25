"""Real LLM-powered Curriculum Planner specialist agent (background / non-hot-path)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field

from backend.curriculum import get_lesson, iter_lessons
from backend.llm import invoke_structured_fast
from backend.state import TutorState


class LessonRecommendation(BaseModel):
    lesson_id: str = Field(description="Exact ID of one lesson from the curriculum list.")
    reason: str = Field(description="One short encouraging sentence explaining why this lesson is next.")


def curriculum_planner_node(state: TutorState) -> dict[str, Any]:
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

    visited = list(state.get("visited_agents", []))
    visited.append("curriculum_planner")
    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "curriculum_planner",
            "action": f"Next: {lesson['title']} ({model_used})",
            "detail": reason,
        }
    )

    msg = f"Up next: {lesson['title']}. {reason}"
    return {
        "recommended_lesson_id": rec_id,
        "visited_agents": visited,
        "step_count": state.get("step_count", 0) + 1,
        "trace": trace,
        "messages": [AIMessage(content=msg, name="curriculum_planner")],
        "final_response": state.get("final_response") or msg,
    }
