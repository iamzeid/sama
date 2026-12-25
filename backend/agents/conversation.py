"""Real LLM-powered Speaking Partner using low-latency Gemini Live models."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage

from backend.curriculum import get_lesson
from backend.llm import invoke_text_fast
from backend.state import TutorState


def speaking_partner_node(state: TutorState) -> dict[str, Any]:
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
    visited.append("speaking_partner")
    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "speaking_partner",
            "action": f"Replied ({model_used})",
            "detail": f"Scenario: {lesson['title']}",
        }
    )

    return {
        "conversation_reply": reply,
        "visited_agents": visited,
        "step_count": state.get("step_count", 0) + 1,
        "trace": trace,
        "messages": [AIMessage(content=reply, name="speaking_partner")],
        "final_response": reply,
    }
