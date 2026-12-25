"""Real LLM-powered LangGraph Supervisor using low-latency Gemini Live routing.

Avoids running `curriculum_planner` on mid-lesson drill cards (saves 2 sequential
hops while keeping every agent real and live).
"""

from __future__ import annotations

from typing import Any

from backend.llm import invoke_structured_fast
from backend.state import RouteDecision, TutorState

SUPERVISOR_SYSTEM_PROMPT = (
    "You are the Supervisor agent orchestrating an English pronunciation and speaking tutor.\n"
    "Specialists:\n"
    "- pronunciation_coach: Scores spoken English accuracy and gives phonetic coaching or Max-style explanations.\n"
    "- speaking_partner: Continues natural roleplay conversation with a friendly follow-up question.\n"
    "- progress_tracker: Saves XP, streak, hearts, and weak-sound stats.\n"
    "- curriculum_planner: Chooses the best next unlocked lesson (ONLY when intent='next_lesson' OR is_last_exercise=True).\n"
    "- FINISH: Ends the turn once the learner has received complete feedback.\n\n"
    "Rules:\n"
    "1. Never route to an agent already listed in visited_agents.\n"
    "2. For 'explain' intent: run pronunciation_coach, then FINISH.\n"
    "3. For 'next_lesson' intent: run curriculum_planner, then FINISH.\n"
    "4. For 'roleplay' intent: run speaking_partner, then progress_tracker, then FINISH.\n"
    "5. For 'speak_drill' / 'auto' intent: run pronunciation_coach, then progress_tracker; "
    "run curriculum_planner ONLY if is_last_exercise=True; then FINISH."
)


def _compact_state_summary(state: TutorState) -> str:
    report = state.get("pronunciation_report") or {}
    return (
        f"intent={state.get('intent', 'auto')}\n"
        f"lesson_id={state.get('lesson_id', '')}\n"
        f"is_last_exercise={bool(state.get('is_last_exercise', False))}\n"
        f"has_transcript={bool((state.get('user_transcript') or '').strip())}\n"
        f"last_score={report.get('accuracy_score', 'none')}\n"
        f"has_reply={bool(state.get('conversation_reply'))}\n"
        f"visited_agents={sorted(set(state.get('visited_agents', [])))}"
    )


def _fast_route_for_explicit_intent(
    state: TutorState,
    visited: set[str],
) -> RouteDecision | None:
    """Route unambiguous UI intents directly to avoid 3-5 redundant supervisor LLM round-trips."""
    intent = state.get("intent", "auto")
    if intent == "auto":
        return None

    if intent == "explain":
        if "pronunciation_coach" not in visited:
            return RouteDecision(
                next_agent="pronunciation_coach",
                reasoning="Explain mode routes directly to pronunciation coach.",
            )
        return RouteDecision(next_agent="FINISH", reasoning="Explanation complete.")

    if intent == "next_lesson":
        if "curriculum_planner" not in visited:
            return RouteDecision(
                next_agent="curriculum_planner",
                reasoning="Next-lesson request routes to curriculum planner.",
            )
        return RouteDecision(next_agent="FINISH", reasoning="Recommendation complete.")

    if intent == "status":
        return RouteDecision(next_agent="FINISH", reasoning="Status turn complete.")

    if intent == "roleplay":
        if "speaking_partner" not in visited:
            return RouteDecision(
                next_agent="speaking_partner",
                reasoning="Roleplay turn routes to speaking partner.",
            )
        if "progress_tracker" not in visited:
            return RouteDecision(
                next_agent="progress_tracker",
                reasoning="Save roleplay XP after speaking partner replies.",
            )
        return RouteDecision(next_agent="FINISH", reasoning="Roleplay turn complete.")

    if intent == "speak_drill":
        if "pronunciation_coach" not in visited:
            return RouteDecision(
                next_agent="pronunciation_coach",
                reasoning="Drill turn routes to pronunciation coach.",
            )
        if "progress_tracker" not in visited:
            return RouteDecision(
                next_agent="progress_tracker",
                reasoning="Persist drill score, XP, streak, and weak sounds.",
            )
        if state.get("is_last_exercise") and "curriculum_planner" not in visited:
            return RouteDecision(
                next_agent="curriculum_planner",
                reasoning="Final exercise completed; recommend next lesson.",
            )
        return RouteDecision(next_agent="FINISH", reasoning="Drill feedback complete.")

    return None


def supervisor_node(state: TutorState) -> dict[str, Any]:
    """Supervisor LangGraph node: fast-path for explicit intents, live LLM for 'auto'."""
    step_count = int(state.get("step_count", 0))
    max_steps = int(state.get("max_steps", 8))
    visited = set(state.get("visited_agents", []))
    model_used = "cap"

    if step_count >= max_steps:
        decision = RouteDecision(next_agent="FINISH", reasoning="Reached safe step cap.")
    else:
        fast = _fast_route_for_explicit_intent(state, visited)
        if fast is not None:
            decision = fast
            model_used = "fast-route"
        else:
            decision, model_used = invoke_structured_fast(
                schema=RouteDecision,
                system_prompt=SUPERVISOR_SYSTEM_PROMPT,
                user_prompt=_compact_state_summary(state),
                task="router",
                temperature=0.0,
            )
            if decision.next_agent != "FINISH" and decision.next_agent in visited:
                decision = RouteDecision(
                    next_agent="FINISH",
                    reasoning=f"Stopped to avoid repeating '{decision.next_agent}'.",
                )

    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "supervisor",
            "action": f"→ {decision.next_agent} ({model_used})",
            "detail": decision.reasoning,
        }
    )

    return {
        "next_agent": decision.next_agent,
        "step_count": step_count + 1,
        "trace": trace,
    }
