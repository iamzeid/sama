"""Speaking Partner peer agent for the LinguaSpeak Swarm.

Handles natural roleplay replies and hands off directly to `progress_tracker`
(while keeping itself as the thread's sticky `active_agent`).
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import Command

from backend.agents.handoff import build_handoff_command, maybe_auto_handoff
from backend.curriculum import get_lesson
from backend.llm import invoke_text_fast
from backend.state import TutorState


def speaking_partner_node(state: TutorState) -> Command:
    handoff = maybe_auto_handoff(state=state, current_agent="speaking_partner")
    if handoff is not None:
        return handoff

    lesson = get_lesson(state.get("lesson_id"))
    transcript = state.get("user_transcript", "")

    scenario = lesson.get("scenario", "Friendly everyday English conversation.")
    history_snippet = "\n".join(
        f"{m.type}: {m.content}" for m in state.get("messages", [])[-6:]
    )
    system = (
        "You are a warm, natural English speaking partner inside a speaking app. "
        f"Scenario: {scenario} "
        "Respond in 1-2 short, natural spoken sentences and end with one easy follow-up question."
    )
    human = f"Recent dialogue:\n{history_snippet}\n\nLearner just said: {transcript}"

    reply, model_used = invoke_text_fast(
        system_prompt=system,
        user_prompt=human,
        task="chat",
        temperature=0.5,
    )

    visited = list(state.get("visited_agents", []))
    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "speaking_partner",
            "action": f"Replied ({model_used})",
            "detail": f"Scenario: {lesson['title']}",
        }
    )

    updates: dict[str, Any] = {
        "conversation_reply": reply,
        "auto_handoff_pending": False,
        "step_count": int(state.get("step_count", 0)) + 1,
        "trace": trace,
        "messages": [AIMessage(content=reply, name="speaking_partner")],
        "final_response": reply,
    }

    if "progress_tracker" not in visited:
        return build_handoff_command(
            state=state,
            from_agent="speaking_partner",
            target_agent="progress_tracker",
            reason="Save roleplay XP after speaking partner replies.",
            updates=updates,
            persist_active_agent="speaking_partner",
        )

    return build_handoff_command(
        state=state,
        from_agent="speaking_partner",
        target_agent="FINISH",
        reason="Roleplay turn complete.",
        updates=updates,
        persist_active_agent="speaking_partner",
    )
