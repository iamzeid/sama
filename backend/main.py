"""FastAPI server for LinguaSpeak (Gemini Live S2S + real LangGraph Supervisor)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

load_dotenv()

from backend.curriculum import UNITS, get_lesson, get_next_lesson_id
from backend.graph import tutor_graph
from backend.llm import get_provider_status
from backend.s2s import get_s2s_model_chain, run_s2s_bridge
from backend.storage import load_progress, reset_progress

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="LinguaSpeak", version="3.1.0")
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


class TurnRequest(BaseModel):
    intent: Literal["speak_drill", "roleplay", "explain", "next_lesson", "status", "auto"] = "speak_drill"
    lesson_id: str = "u1-l1"
    exercise_index: int = Field(default=0, ge=0)
    target_phrase: str = ""
    user_transcript: str = ""
    thread_id: str = "default-learner"


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm": get_provider_status(),
        "s2s_models": get_s2s_model_chain(),
    }


@app.get("/api/curriculum")
def get_curriculum() -> dict:
    progress = load_progress()
    return {
        "units": UNITS,
        "recommended_lesson_id": get_next_lesson_id(progress.get("completed_lessons", [])),
    }


@app.get("/api/state")
def get_state() -> dict:
    progress = load_progress()
    status = get_provider_status()
    return {
        "progress": progress,
        "recommended_lesson_id": get_next_lesson_id(progress.get("completed_lessons", [])),
        "s2s_enabled": status.get("s2s_configured", False),
        "llm_ready": status.get("ready", False),
        "llm_error": status.get("error"),
    }


@app.post("/api/turn")
def run_turn(payload: TurnRequest) -> dict:
    lesson = get_lesson(payload.lesson_id)
    exercises = lesson.get("exercises", [])
    idx = min(payload.exercise_index, max(len(exercises) - 1, 0))
    is_last = idx >= max(len(exercises) - 1, 0)
    target = payload.target_phrase or (exercises[idx]["target"] if exercises else "")

    initial_state = {
        "messages": [HumanMessage(content=(payload.user_transcript or payload.intent)[:400])],
        "user_id": payload.thread_id,
        "intent": payload.intent,
        "lesson_id": lesson["id"],
        "exercise_index": idx,
        "is_last_exercise": is_last,
        "target_phrase": target,
        "user_transcript": payload.user_transcript,
        "pronunciation_report": None,
        "conversation_reply": "",
        "recommended_lesson_id": "",
        "progress_snapshot": load_progress(),
        "last_xp_gained": 0,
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
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent execution failed: {exc}") from exc

    return {
        "pronunciation_report": result.get("pronunciation_report"),
        "conversation_reply": result.get("conversation_reply", ""),
        "final_response": result.get("final_response", ""),
        "recommended_lesson_id": result.get("recommended_lesson_id", lesson["id"]),
        "progress": result.get("progress_snapshot", load_progress()),
        "last_xp_gained": result.get("last_xp_gained", 0),
        "trace": result.get("trace", []),
    }


@app.websocket("/ws/s2s")
async def s2s_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    mode = websocket.query_params.get("mode", "roleplay")
    lesson_id = websocket.query_params.get("lesson_id", "u2-l1")
    lesson = get_lesson(lesson_id)
    target_phrase = websocket.query_params.get("target", "")
    scenario = lesson.get("scenario", "Everyday English conversation.")
    await run_s2s_bridge(websocket, mode=mode, target_phrase=target_phrase, scenario=scenario)


@app.post("/api/reset")
def reset_all() -> dict:
    progress = reset_progress()
    return {"progress": progress, "recommended_lesson_id": get_next_lesson_id([])}
