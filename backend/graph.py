"""Compile the decentralized LangGraph Swarm StateGraph with MemorySaver checkpointer.

No central supervisor node exists in this graph:
- `route_to_active_agent` is a stateless conditional edge from `START` that dispatches
  explicit UI intents to their owning specialist and routes `intent="auto"` turns directly
  to the thread's sticky `active_agent` (persisted by `MemorySaver`).
- Every specialist node returns a LangGraph `Command` that transfers control directly to
  an allowed peer specialist or `END` via explicit `destinations`.
"""

from __future__ import annotations

from langgraph.graph import START, StateGraph

from backend.agents.conversation import speaking_partner_node
from backend.agents.curriculum_agent import curriculum_planner_node
from backend.agents.handoff import get_swarm_destinations
from backend.agents.progress import progress_tracker_node
from backend.agents.pronunciation import pronunciation_coach_node
from backend.curriculum import get_lesson
from backend.state import DEFAULT_ACTIVE_AGENT, SWARM_AGENT_NAMES, AgentName, TutorState


def route_to_active_agent(state: TutorState) -> AgentName:
    """Stateless swarm entry router (NOT a supervisor node, zero LLM calls)."""
    intent = state.get("intent", "auto")

    if intent in ("speak_drill", "explain"):
        return "pronunciation_coach"
    if intent == "roleplay":
        return "speaking_partner"
    if intent == "next_lesson":
        return "curriculum_planner"
    if intent == "status":
        return "progress_tracker"

    # For `intent="auto"`, resume at the thread's sticky active_agent if present.
    active = state.get("active_agent")
    if active in SWARM_AGENT_NAMES:
        return active  # type: ignore[return-value]

    lesson = get_lesson(state.get("lesson_id"))
    if lesson.get("mode") == "roleplay":
        return "speaking_partner"
    return DEFAULT_ACTIVE_AGENT


def build_tutor_graph():
    builder = StateGraph(TutorState)

    builder.add_node(
        "pronunciation_coach",
        pronunciation_coach_node,
        destinations=get_swarm_destinations("pronunciation_coach"),
    )
    builder.add_node(
        "speaking_partner",
        speaking_partner_node,
        destinations=get_swarm_destinations("speaking_partner"),
    )
    builder.add_node(
        "curriculum_planner",
        curriculum_planner_node,
        destinations=get_swarm_destinations("curriculum_planner"),
    )
    builder.add_node(
        "progress_tracker",
        progress_tracker_node,
        destinations=get_swarm_destinations("progress_tracker"),
    )

    builder.add_conditional_edges(
        START,
        route_to_active_agent,
        {
            "pronunciation_coach": "pronunciation_coach",
            "speaking_partner": "speaking_partner",
            "curriculum_planner": "curriculum_planner",
            "progress_tracker": "progress_tracker",
        },
    )

    try:
        from langgraph.checkpoint.memory import MemorySaver

        return builder.compile(checkpointer=MemorySaver())
    except Exception:
        return builder.compile()


tutor_graph = build_tutor_graph()
