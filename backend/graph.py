"""Compile the LangGraph Supervisor StateGraph with optional MemorySaver checkpointer."""

from __future__ import annotations

from typing import Literal

from langgraph.graph import END, START, StateGraph

from backend.agents.conversation import speaking_partner_node
from backend.agents.curriculum_agent import curriculum_planner_node
from backend.agents.progress import progress_tracker_node
from backend.agents.pronunciation import pronunciation_coach_node
from backend.agents.supervisor import supervisor_node
from backend.state import TutorState


def route_from_supervisor(
    state: TutorState,
) -> Literal[
    "pronunciation_coach",
    "speaking_partner",
    "curriculum_planner",
    "progress_tracker",
    "__end__",
]:
    target = state.get("next_agent", "FINISH")
    if target == "FINISH":
        return END
    return target  # type: ignore[return-value]


def build_tutor_graph():
    builder = StateGraph(TutorState)

    builder.add_node("supervisor", supervisor_node)
    builder.add_node("pronunciation_coach", pronunciation_coach_node)
    builder.add_node("speaking_partner", speaking_partner_node)
    builder.add_node("curriculum_planner", curriculum_planner_node)
    builder.add_node("progress_tracker", progress_tracker_node)

    builder.add_edge(START, "supervisor")

    builder.add_conditional_edges(
        "supervisor",
        route_from_supervisor,
        {
            "pronunciation_coach": "pronunciation_coach",
            "speaking_partner": "speaking_partner",
            "curriculum_planner": "curriculum_planner",
            "progress_tracker": "progress_tracker",
            END: END,
        },
    )

    for worker in (
        "pronunciation_coach",
        "speaking_partner",
        "curriculum_planner",
        "progress_tracker",
    ):
        builder.add_edge(worker, "supervisor")

    try:
        from langgraph.checkpoint.memory import MemorySaver

        return builder.compile(checkpointer=MemorySaver())
    except Exception:
        return builder.compile()


tutor_graph = build_tutor_graph()
