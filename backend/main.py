"""FastAPI server for LinguaSpeak Swarm (decentralized peer-handoff agents + Gemini Live S2S)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

load_dotenv()

from backend.agents.handoff import get_swarm_topology
from backend.agents.progress import update_progress_record
from backend.curriculum import UNITS, get_lesson, get_next_lesson_id
from backend.graph import tutor_graph
from backend.llm import get_provider_status
from backend.s2s import get_s2s_model_chain, run_s2s_bridge
from backend.storage import default_progress, normalize_progress

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="LinguaSpeak Swarm", version="4.0.0")
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.middleware("http")
async def disable_frontend_cache(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


class TurnRequest(BaseModel):
    intent: Literal["speak_drill", "roleplay", "explain", "next_lesson", "status", "auto"] = "speak_drill"
    lesson_id: str = "u1-l1"
    exercise_index: int = Field(default=0, ge=0)
    target_phrase: str = ""
    user_transcript: str = ""
    thread_id: str = "default-learner"
    progress: dict[str, Any] | None = None


class S2sCompleteRequest(BaseModel):
    lesson_id: str = "u2-l1"
    turns: int = Field(default=1, ge=1)
    progress: dict[str, Any] | None = None


def _map_agent_error(exc: Exception) -> HTTPException:
    detail = str(exc).strip() or exc.__class__.__name__
    lower = detail.lower()
    if "not configured" in lower or "is required" in lower or "not set" in lower:
        return HTTPException(status_code=503, detail=detail)
    if "authentication failed" in lower or "api_key_invalid" in lower or "invalid api key" in lower:
        return HTTPException(status_code=401, detail=detail)
    if "429" in lower or "rate limit" in lower or "resource_exhausted" in lower:
        return HTTPException(status_code=429, detail=detail)
    if "timeout" in lower or "timed out" in lower or "deadline" in lower:
        return HTTPException(status_code=504, detail=detail)
    return HTTPException(status_code=502, detail=f"Agent execution failed: {detail}")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "architecture": "swarm",
        "swarm": get_swarm_topology(),
        "llm": get_provider_status(),
        "s2s_models": get_s2s_model_chain(),
    }


@app.get("/api/curriculum")
def get_curriculum() -> dict:
    return {
        "units": UNITS,
        "recommended_lesson_id": get_next_lesson_id([]),
    }


@app.get("/api/state")
def get_state() -> dict:
    # Learner progress is stored client-side in browser localStorage for now.
    progress = default_progress()
    status = get_provider_status()
    return {
        "progress": progress,
        "storage_mode": "local",
        "recommended_lesson_id": get_next_lesson_id([]),
        "s2s_enabled": status.get("s2s_configured", False),
        "llm_ready": status.get("ready", False),
        "llm_error": status.get("error"),
    }


@app.post("/api/turn")
def run_turn(payload: TurnRequest) -> dict:
    transcript = payload.user_transcript.strip()
    if payload.intent in ("speak_drill", "roleplay") and not transcript:
        raise HTTPException(status_code=400, detail="Please speak or type your answer first.")

    lesson = get_lesson(payload.lesson_id)
    exercises = lesson.get("exercises", [])
    idx = min(payload.exercise_index, max(len(exercises) - 1, 0))
    is_last = idx >= max(len(exercises) - 1, 0)
    target = payload.target_phrase or (exercises[idx]["target"] if exercises else "")
    current_progress = normalize_progress(payload.progress)

    # Intentionally omit `active_agent` so MemorySaver preserves the sticky swarm owner across turns.
    initial_state = {
        "messages": [HumanMessage(content=(transcript or payload.intent)[:400])],
        "user_id": payload.thread_id,
        "intent": payload.intent,
        "lesson_id": lesson["id"],
        "exercise_index": idx,
        "is_last_exercise": is_last,
        "target_phrase": target,
        "user_transcript": transcript,
        "pronunciation_report": None,
        "conversation_reply": "",
        "recommended_lesson_id": "",
        "progress_snapshot": current_progress,
        "last_xp_gained": 0,
        "auto_handoff_pending": payload.intent == "auto",
        "handoff_history": [],
        "visited_agents": [],
        "step_count": 0,
        "max_steps": 8,
        "trace": [],
        "final_response": "",
    }

    try:
        result = tutor_graph.invoke(
            initial_state,
            config={"configurable": {"thread_id": f"{payload.thread_id}:{lesson['id']}"}},
        )
    except Exception as exc:
        raise _map_agent_error(exc) from exc

    return {
        "pronunciation_report": result.get("pronunciation_report"),
        "conversation_reply": result.get("conversation_reply", ""),
        "final_response": result.get("final_response", ""),
        "recommended_lesson_id": result.get("recommended_lesson_id", lesson["id"]),
        "progress": result.get("progress_snapshot") or current_progress,
        "last_xp_gained": result.get("last_xp_gained", 0),
        "active_agent": result.get("active_agent", ""),
        "handoff_history": result.get("handoff_history", []),
        "trace": result.get("trace", []),
    }


@app.post("/api/s2s/complete")
def complete_s2s_lesson(payload: S2sCompleteRequest) -> dict:
    """Calculate updated progress & XP for a live S2S roleplay call (persisted on client)."""
    lesson = get_lesson(payload.lesson_id)
    current = normalize_progress(payload.progress)
    updated, xp_gained = update_progress_record(
        progress=current,
        lesson_id=lesson["id"],
        accuracy_score=95,
        focus_sounds=lesson.get("focus_sounds", []),
        xp_bonus=min(max(0, payload.turns - 1), 10) * 5,
    )
    return {
        "progress": updated,
        "last_xp_gained": xp_gained,
        "lesson_completed": lesson["id"] in updated.get("completed_lessons", []),
        "lesson_title": lesson["title"],
        "recommended_lesson_id": get_next_lesson_id(updated.get("completed_lessons", []), lesson["id"]),
    }


@app.websocket("/ws/s2s")
async def s2s_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    mode = websocket.query_params.get("mode", "roleplay")
    lesson_id = websocket.query_params.get("lesson_id", "u2-l1")
    lesson = get_lesson(lesson_id)
    target_phrase = websocket.query_params.get("target", "")
    greet = websocket.query_params.get("greet", "1") != "0"
    scenario = lesson.get("scenario", "Everyday English conversation.")
    starter = lesson.get("starter", "") if greet else ""
    try:
        await run_s2s_bridge(
            websocket,
            mode=mode,
            target_phrase=target_phrase,
            scenario=scenario,
            starter=starter,
        )
    except WebSocketDisconnect:
        return
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@app.post("/api/reset")
def reset_all() -> dict:
    progress = default_progress()
    return {"progress": progress, "recommended_lesson_id": get_next_lesson_id([])}
