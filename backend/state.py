"""Shared LangGraph Swarm state definitions and Pydantic schemas for LinguaSpeak."""

from __future__ import annotations

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

AgentName = Literal[
    "pronunciation_coach",
    "speaking_partner",
    "curriculum_planner",
    "progress_tracker",
]

HandoffTarget = Literal[
    "pronunciation_coach",
    "speaking_partner",
    "curriculum_planner",
    "progress_tracker",
    "FINISH",
]

SWARM_AGENT_NAMES: tuple[AgentName, ...] = (
    "pronunciation_coach",
    "speaking_partner",
    "curriculum_planner",
    "progress_tracker",
)

DEFAULT_ACTIVE_AGENT: AgentName = "pronunciation_coach"


class HandoffDecision(BaseModel):
    """Structured peer-to-peer handoff decision made by an active swarm agent."""

    target_agent: HandoffTarget = Field(
        description=(
            "Name of the agent that should own this turn: keep your own name to handle "
            "it yourself, pick a peer agent to hand off directly, or FINISH if complete."
        )
    )
    reason: str = Field(description="Short plain-English reason for handling or handing off.")


class WordFeedback(BaseModel):
    target: str
    spoken: str
    status: Literal["correct", "close", "missed", "extra"]
    tip: str = ""


class PronunciationReport(BaseModel):
    target_phrase: str
    transcript: str
    accuracy_score: int = Field(ge=0, le=100)
    stress_focus: str = ""
    ipa: str = ""
    words: list[WordFeedback] = Field(default_factory=list)
    coaching_tip: str = ""
    focus_sounds: list[str] = Field(default_factory=list)


class TraceEvent(TypedDict):
    agent: str
    action: str
    detail: str


class HandoffEvent(TypedDict):
    from_agent: str
    to_agent: str
    reason: str
    mode: str


class TutorState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]
    user_id: str
    intent: Literal["speak_drill", "roleplay", "explain", "next_lesson", "status", "auto"]
    lesson_id: str
    exercise_index: int
    is_last_exercise: bool
    target_phrase: str
    user_transcript: str
    pronunciation_report: dict[str, Any] | None
    conversation_reply: str
    recommended_lesson_id: str
    progress_snapshot: dict[str, Any]
    last_xp_gained: int
    # Swarm coordination fields (no central supervisor / next_agent hub).
    active_agent: AgentName
    auto_handoff_pending: bool
    handoff_history: list[HandoffEvent]
    visited_agents: list[str]
    step_count: int
    max_steps: int
    trace: list[TraceEvent]
    final_response: str
