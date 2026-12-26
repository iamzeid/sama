"""Pronunciation Coach peer agent for the LinguaSpeak Swarm.

Scores spoken English accuracy, provides phonetic coaching or Max explanations,
and hands off directly to `progress_tracker` (or `END` for explain mode) via
LangGraph `Command`.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from backend.agents.handoff import build_handoff_command, maybe_auto_handoff
from backend.curriculum import get_lesson
from backend.llm import invoke_structured_fast
from backend.state import PronunciationReport, TutorState, WordFeedback


class CoachingOutput(BaseModel):
    coaching_tip: str = Field(
        description="Warm, specific English pronunciation tip (1-2 sentences, or 2-3 for explain mode)."
    )
    focus_sounds: list[str] = Field(
        default_factory=list,
        description="Up to 2 IPA target sounds to practice next.",
    )


def _normalize_words(text: str) -> list[str]:
    return [w for w in re.sub(r"[^a-zA-Z'\s]", " ", text.lower()).split() if w]


def align_words(
    target_phrase: str,
    transcript: str,
    exercise: dict[str, Any] | None = None,
) -> dict[str, Any]:
    target_words = _normalize_words(target_phrase)
    spoken_words = _normalize_words(transcript)

    matcher = difflib.SequenceMatcher(None, target_words, spoken_words)
    word_feedback: list[WordFeedback] = []
    matched_score = 0.0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for tw, sw in zip(target_words[i1:i2], spoken_words[j1:j2]):
                word_feedback.append(WordFeedback(target=tw, spoken=sw, status="correct"))
                matched_score += 1.0
        elif tag == "replace":
            t_slice, s_slice = target_words[i1:i2], spoken_words[j1:j2]
            for k in range(max(len(t_slice), len(s_slice))):
                tw = t_slice[k] if k < len(t_slice) else ""
                sw = s_slice[k] if k < len(s_slice) else ""
                if tw and sw:
                    ratio = difflib.SequenceMatcher(None, tw, sw).ratio()
                    status = "close" if ratio >= 0.55 else "missed"
                    matched_score += ratio * 0.85
                    word_feedback.append(WordFeedback(target=tw, spoken=sw, status=status))
                elif tw:
                    word_feedback.append(WordFeedback(target=tw, spoken="", status="missed"))
                else:
                    word_feedback.append(WordFeedback(target="", spoken=sw, status="extra"))
        elif tag == "delete":
            for tw in target_words[i1:i2]:
                word_feedback.append(WordFeedback(target=tw, spoken="", status="missed"))
        elif tag == "insert":
            for sw in spoken_words[j1:j2]:
                word_feedback.append(WordFeedback(target="", spoken=sw, status="extra"))

    accuracy = int(round(max(0.0, min(1.0, matched_score / max(len(target_words), 1))) * 100))

    report = PronunciationReport(
        target_phrase=target_phrase,
        transcript=transcript,
        accuracy_score=accuracy,
        stress_focus=(exercise or {}).get("stress", ""),
        ipa=(exercise or {}).get("ipa", ""),
        words=word_feedback,
        coaching_tip="",
        focus_sounds=(exercise or {}).get("focus_sounds", []),
    )
    return report.model_dump()


def pronunciation_coach_node(state: TutorState) -> Command:
    handoff = maybe_auto_handoff(state=state, current_agent="pronunciation_coach")
    if handoff is not None:
        return handoff

    lesson = get_lesson(state.get("lesson_id"))
    exercises = lesson.get("exercises", [])
    idx = min(max(state.get("exercise_index", 0), 0), max(len(exercises) - 1, 0))
    exercise = exercises[idx] if exercises else {}

    target = state.get("target_phrase") or exercise.get("target", "")
    transcript = state.get("user_transcript", "")

    report = align_words(target, transcript, exercise)
    if not report.get("focus_sounds") and lesson.get("focus_sounds"):
        report["focus_sounds"] = list(lesson["focus_sounds"])
    explain_mode = state.get("intent") == "explain"

    issues = [
        f"{w['target'] or '(extra)'} -> {w['spoken'] or '(skipped)'} [{w['status']}]"
        for w in report.get("words", [])
        if w["status"] != "correct"
    ]
    issue_text = "; ".join(issues[:6]) if issues else "All words matched cleanly."

    system_text = (
        "You are an expert, encouraging English pronunciation coach. "
        + (
            "Give a clear Duolingo Max-style explanation in 2-3 short sentences covering "
            "why the sound felt off and exact tongue/lip placement."
            if explain_mode
            else "Give one actionable, natural coaching tip in 1-2 short sentences focusing on "
            "the single highest-impact pronunciation or stress fix."
        )
    )
    human_text = (
        f"Target: {report['target_phrase']}\n"
        f"Learner said: {report['transcript']}\n"
        f"Accuracy: {report['accuracy_score']}%\n"
        f"Stress guide: {report.get('stress_focus', '')}\n"
        f"Word diffs: {issue_text}"
    )

    coaching, model_used = invoke_structured_fast(
        schema=CoachingOutput,
        system_prompt=system_text,
        user_prompt=human_text,
        task="explain" if explain_mode else "coach",
        temperature=0.35,
    )
    report["coaching_tip"] = coaching.coaching_tip.strip()
    report["focus_sounds"] = (coaching.focus_sounds or report["focus_sounds"])[:3]

    visited = list(state.get("visited_agents", []))
    trace = list(state.get("trace", []))
    trace.append(
        {
            "agent": "pronunciation_coach",
            "action": f"{report['accuracy_score']}% ({model_used})",
            "detail": ", ".join(report["focus_sounds"]) or "clarity",
        }
    )

    msg = report["coaching_tip"]
    updates: dict[str, Any] = {
        "pronunciation_report": report,
        "auto_handoff_pending": False,
        "step_count": int(state.get("step_count", 0)) + 1,
        "trace": trace,
        "messages": [AIMessage(content=msg, name="pronunciation_coach")],
        "final_response": msg,
    }

    if explain_mode:
        return build_handoff_command(
            state=state,
            from_agent="pronunciation_coach",
            target_agent="FINISH",
            reason="Max explanation complete.",
            updates=updates,
            persist_active_agent="pronunciation_coach",
        )

    if "progress_tracker" not in visited and (
        bool(transcript.strip()) or state.get("intent") == "speak_drill"
    ):
        return build_handoff_command(
            state=state,
            from_agent="pronunciation_coach",
            target_agent="progress_tracker",
            reason="Persist drill score, XP, streak, and weak sounds.",
            updates=updates,
            persist_active_agent="pronunciation_coach",
        )

    if state.get("is_last_exercise") and "curriculum_planner" not in visited:
        return build_handoff_command(
            state=state,
            from_agent="pronunciation_coach",
            target_agent="curriculum_planner",
            reason="Final exercise completed; recommend next lesson.",
            updates=updates,
            persist_active_agent="curriculum_planner",
        )

    return build_handoff_command(
        state=state,
        from_agent="pronunciation_coach",
        target_agent="FINISH",
        reason="Pronunciation feedback complete.",
        updates=updates,
        persist_active_agent="pronunciation_coach",
    )
