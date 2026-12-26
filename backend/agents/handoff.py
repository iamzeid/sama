"""Decentralized LangGraph Swarm handoff protocol, topology registry, and guards.

In a Swarm architecture there is NO central supervisor node:
- Each specialist agent owns its own work and returns a LangGraph `Command`
  that transfers control directly to a peer agent (or `END`).
- `active_agent` is persisted per `thread_id` by the checkpointer so follow-up
  `intent="auto"` turns route straight back to the owning specialist.
- Explicit handoff tools/descriptions and destination guards prevent cycles and
  invalid transfers without adding sequential supervisor LLM hops.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from langgraph.graph import END
from langgraph.types import Command

from backend.llm import invoke_structured_fast
from backend.state import (
    SWARM_AGENT_NAMES,
    AgentName,
    HandoffDecision,
    HandoffEvent,
    TraceEvent,
    TutorState,
)


@dataclass(frozen=True)
class SwarmAgentSpec:
    """Declarative metadata for a peer specialist in the LinguaSpeak swarm."""

    name: AgentName
    role: str
    description: str
    handoff_targets: tuple[AgentName, ...]

    @property
    def handoff_tool_name(self) -> str:
        return f"transfer_to_{self.name}"


SWARM_REGISTRY: dict[AgentName, SwarmAgentSpec] = {
    "pronunciation_coach": SwarmAgentSpec(
        name="pronunciation_coach",
        role="Pronunciation Coach",
        description=(
            "Scores spoken English accuracy, performs word/IPA alignment, delivers phonetic "
            "coaching tips, and gives Duolingo Max-style explanations."
        ),
        handoff_targets=("progress_tracker", "speaking_partner", "curriculum_planner"),
    ),
    "speaking_partner": SwarmAgentSpec(
        name="speaking_partner",
        role="Speaking Partner",
        description=(
            "Runs natural, friendly English roleplay conversations with scenario-aware "
            "follow-up questions."
        ),
        handoff_targets=("progress_tracker", "pronunciation_coach", "curriculum_planner"),
    ),
    "progress_tracker": SwarmAgentSpec(
        name="progress_tracker",
        role="Progress Tracker",
        description=(
            "Persists XP, daily goals, streaks, hearts, completed lessons, and weak-sound stats, "
            "and reports learner progress status."
        ),
        handoff_targets=("curriculum_planner", "pronunciation_coach", "speaking_partner"),
    ),
    "curriculum_planner": SwarmAgentSpec(
        name="curriculum_planner",
        role="Curriculum Planner",
        description=(
            "Recommends the best next unlocked lesson tailored to completed lessons, accuracy, "
            "and weak sounds."
        ),
        handoff_targets=("pronunciation_coach", "speaking_partner", "progress_tracker"),
    ),
}


def get_swarm_destinations(agent_name: AgentName) -> tuple[str, ...]:
    """Return LangGraph node `destinations` tuple (allowed peer nodes + END)."""
    spec = SWARM_REGISTRY[agent_name]
    return (*spec.handoff_targets, END)


def get_swarm_topology() -> dict[str, Any]:
    """Return a JSON-serializable snapshot of the decentralized swarm mesh."""
    return {
        "pattern": "decentralized_peer_handoff",
        "supervisor_node": False,
        "entry_router": "route_to_active_agent (stateless conditional edge from START)",
        "agents": {
            name: {
                "role": spec.role,
                "handoff_tool": spec.handoff_tool_name,
                "handoff_targets": list(spec.handoff_targets),
            }
            for name, spec in SWARM_REGISTRY.items()
        },
    }


def _append_handoff(
    state: TutorState,
    from_agent: AgentName,
    to_agent: str,
    reason: str,
    mode: str,
) -> list[HandoffEvent]:
    history = list(state.get("handoff_history", []))
    history.append(
        {
            "from_agent": from_agent,
            "to_agent": to_agent,
            "reason": reason,
            "mode": mode,
        }
    )
    return history


def _append_trace(
    trace: list[TraceEvent],
    agent: str,
    action: str,
    detail: str,
) -> list[TraceEvent]:
    updated = list(trace)
    updated.append({"agent": agent, "action": action, "detail": detail})
    return updated


def build_handoff_command(
    *,
    state: TutorState,
    from_agent: AgentName,
    target_agent: AgentName | Literal["FINISH"],
    reason: str,
    mode: str = "protocol",
    updates: dict[str, Any] | None = None,
    persist_active_agent: AgentName | None = None,
    mark_visited: bool = True,
    record_trace: bool = False,
) -> Command:
    """Create a validated LangGraph `Command` transferring control to a peer or `END`.

    Enforces:
    1. Allowed peer-to-peer edges from `SWARM_REGISTRY`.
    2. Cycle protection (`visited_agents`) and `max_steps` cap.
    3. Sticky `active_agent` persistence without accidentally overwriting conversational
       ownership during utility `progress_tracker` saves.
    """
    payload = dict(updates or {})
    visited = list(payload.get("visited_agents", state.get("visited_agents", [])))
    if mark_visited and from_agent not in visited:
        visited.append(from_agent)
    payload["visited_agents"] = visited

    step_count = int(payload.get("step_count", state.get("step_count", 0)))
    max_steps = int(state.get("max_steps", 8))

    allowed_targets = set(SWARM_REGISTRY[from_agent].handoff_targets)
    visited_set = set(visited)

    resolved_target: str
    resolved_reason = reason
    resolved_mode = mode

    if target_agent == "FINISH":
        resolved_target = END
    elif step_count >= max_steps:
        resolved_target = END
        resolved_reason = f"Reached safe swarm step cap ({max_steps})."
        resolved_mode = "guard"
    elif target_agent not in allowed_targets:
        resolved_target = END
        resolved_reason = f"Blocked disallowed handoff '{from_agent}' -> '{target_agent}'."
        resolved_mode = "guard"
    elif target_agent in visited_set:
        resolved_target = END
        resolved_reason = f"Prevented cycle back to already-visited '{target_agent}'."
        resolved_mode = "guard"
    else:
        resolved_target = target_agent

    if persist_active_agent is not None:
        payload["active_agent"] = persist_active_agent
    elif resolved_target in SWARM_AGENT_NAMES and resolved_target != "progress_tracker":
        payload["active_agent"] = resolved_target
    elif "active_agent" not in payload and state.get("active_agent") in SWARM_AGENT_NAMES:
        payload["active_agent"] = state["active_agent"]

    label = "FINISH" if resolved_target == END else resolved_target
    payload["handoff_history"] = _append_handoff(
        state,
        from_agent=from_agent,
        to_agent=label,
        reason=resolved_reason,
        mode=resolved_mode,
    )

    if record_trace:
        base_trace = list(payload.get("trace", state.get("trace", [])))
        payload["trace"] = _append_trace(
            base_trace,
            agent=from_agent,
            action=f"handoff → {label} ({resolved_mode})",
            detail=resolved_reason,
        )

    return Command(goto=resolved_target, update=payload)


def maybe_auto_handoff(
    *,
    state: TutorState,
    current_agent: AgentName,
) -> Command | None:
    """Allow an active peer agent to hand off an `intent='auto'` turn directly via LLM.

    Returns a `Command` to jump to the chosen peer (without running wasted work on the
    current agent), or `None` if this agent should own and execute the turn itself.
    """
    if state.get("intent") != "auto" or not state.get("auto_handoff_pending", False):
        return None

    spec = SWARM_REGISTRY[current_agent]
    visited = set(state.get("visited_agents", []))
    available_peers = [
        peer for peer in spec.handoff_targets if peer not in visited
    ]
    if not available_peers:
        return None

    peer_lines = "\n".join(
        f"- {peer} (tool: {SWARM_REGISTRY[peer].handoff_tool_name}): {SWARM_REGISTRY[peer].description}"
        for peer in available_peers
    )
    system_prompt = (
        f"You are {spec.role} (`{current_agent}`) inside a decentralized English tutor swarm.\n"
        f"Your specialty: {spec.description}\n\n"
        "There is NO central supervisor. Decide whether you should handle the learner's message "
        "yourself OR hand it off directly to one peer specialist:\n"
        f"- {current_agent}: Keep ownership and handle this turn yourself.\n"
        f"{peer_lines}\n"
        "- FINISH: Only if no action is needed.\n\n"
        "Rules:\n"
        "- Choose pronunciation_coach for pronunciation drills, scoring, phonics, or Max explanations.\n"
        "- Choose speaking_partner for open conversation, roleplay, or everyday chat.\n"
        "- Choose curriculum_planner for choosing what lesson to study next.\n"
        "- Choose progress_tracker ONLY when the learner specifically asks about XP, streak, hearts, or stats."
    )

    report = state.get("pronunciation_report") or {}
    user_prompt = (
        f"lesson_id={state.get('lesson_id', '')}\n"
        f"is_last_exercise={bool(state.get('is_last_exercise', False))}\n"
        f"target_phrase={state.get('target_phrase', '')}\n"
        f"user_transcript={state.get('user_transcript', '')}\n"
        f"last_score={report.get('accuracy_score', 'none')}\n"
        f"visited_agents={sorted(visited)}"
    )

    decision, model_used = invoke_structured_fast(
        schema=HandoffDecision,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        task="router",
        temperature=0.0,
    )

    if decision.target_agent == current_agent:
        return None

    if decision.target_agent == "FINISH":
        step_count = int(state.get("step_count", 0)) + 1
        trace = _append_trace(
            list(state.get("trace", [])),
            agent=current_agent,
            action=f"finish ({model_used})",
            detail=decision.reason,
        )
        return build_handoff_command(
            state=state,
            from_agent=current_agent,
            target_agent="FINISH",
            reason=decision.reason,
            mode=f"llm:{model_used}",
            updates={
                "auto_handoff_pending": False,
                "step_count": step_count,
                "trace": trace,
            },
            persist_active_agent=current_agent,
        )

    if decision.target_agent not in available_peers:
        # Invalid or already-visited peer choice: stay and handle locally.
        return None

    step_count = int(state.get("step_count", 0)) + 1
    trace = _append_trace(
        list(state.get("trace", [])),
        agent=current_agent,
        action=f"handoff → {decision.target_agent} ({model_used})",
        detail=decision.reason,
    )
    return build_handoff_command(
        state=state,
        from_agent=current_agent,
        target_agent=decision.target_agent,
        reason=decision.reason,
        mode=f"llm:{model_used}",
        updates={
            "auto_handoff_pending": False,
            "step_count": step_count,
            "trace": trace,
        },
        persist_active_agent=decision.target_agent,
    )
