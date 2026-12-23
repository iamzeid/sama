"""Production FastAPI server for Sama — English Speaking & Accent Coach."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent import evaluate_speaking_attempt, run_coach_chat
from app.config import get_settings
from app.curriculum import PHONEME_GUIDE, TRACKS, find_drill
from app.db import get_learner_progress, init_db, refill_hearts
from app.models_catalog import list_available_models

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize persistent storage on startup."""
    init_db(settings.database_path)
    logger.info(
        "Started %s (env=%s, default_model=%s)",
        settings.app_name,
        settings.app_env,
        settings.default_model,
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    user_id: str = Field(default="default-learner", min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)
    model: str | None = Field(default=None, max_length=128)


class RefillRequest(BaseModel):
    user_id: str = Field(default="default-learner", min_length=1, max_length=64)


@app.get("/healthz")
async def health_check() -> dict[str, Any]:
    """Liveness/readiness endpoint for Docker, Cloud Run, and Render."""
    return {
        "status": "ok",
        "service": "sama-speaking-coach",
        "default_model": settings.default_model,
        "api_key_configured": bool(settings.resolved_api_key),
    }


@app.get("/api/models")
async def get_models(
    refresh: bool = Query(default=False, description="Force refresh from official Gemini API."),
) -> dict[str, Any]:
    """Return available models discovered via Google's official models.list() endpoint."""
    return list_available_models(settings, force_refresh=refresh)


@app.get("/api/curriculum")
async def get_curriculum() -> dict[str, Any]:
    """Return the Duolingo-like unit tracks, speaking drills, and phoneme guides."""
    return {
        "tracks": TRACKS,
        "phoneme_guide": PHONEME_GUIDE,
    }


@app.get("/api/progress/{user_id}")
async def read_progress(user_id: str) -> dict[str, Any]:
    """Return learner XP, streak, hearts, mastered drills, and weak phonemes."""
    clean_user = user_id.strip()
    if not clean_user or len(clean_user) > 64:
        raise HTTPException(status_code=400, detail="Invalid user_id.")
    return get_learner_progress(settings.database_path, clean_user)


@app.post("/api/hearts/refill")
async def post_refill_hearts(payload: RefillRequest) -> dict[str, Any]:
    """Restore learner hearts to 5 after reviewing weak phonemes."""
    return refill_hearts(settings.database_path, payload.user_id.strip())


@app.post("/api/chat")
async def post_chat(payload: ChatRequest) -> dict[str, Any]:
    """Ask the single LlamaIndex coach agent any pronunciation or accent question."""
    try:
        return await run_coach_chat(
            settings=settings,
            user_id=payload.user_id.strip(),
            message=payload.message,
            model_id=payload.model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Coach chat error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="The AI coach could not complete that request. Check your selected model and API key.",
        ) from exc


@app.post("/api/evaluate")
async def post_evaluate(
    user_id: str = Form(default="default-learner"),
    drill_id: str = Form(default="free_practice"),
    target_text: str = Form(...),
    model: str = Form(default=""),
    transcript: str = Form(default=""),
    audio: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    """Evaluate a recorded speaking attempt (or typed transcript) with the LlamaIndex agent."""
    clean_target = target_text.strip()
    if not clean_target:
        raise HTTPException(status_code=400, detail="target_text is required.")

    audio_bytes: bytes | None = None
    audio_mime = "audio/webm"
    if audio is not None:
        audio_bytes = await audio.read()
        if len(audio_bytes) > settings.max_audio_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail="Audio file is too large. Please keep recordings under 10 MB.",
            )
        if len(audio_bytes) == 0:
            audio_bytes = None
        else:
            audio_mime = audio.content_type or "audio/webm"

    if not audio_bytes and not transcript.strip():
        raise HTTPException(
            status_code=400,
            detail="Provide either a recorded audio clip or a typed transcript.",
        )

    drill_info = find_drill(drill_id)
    if drill_info and not target_text.strip():
        clean_target = drill_info["target_text"]

    try:
        result = await evaluate_speaking_attempt(
            settings=settings,
            user_id=user_id.strip() or "default-learner",
            drill_id=drill_id.strip() or "free_practice",
            target_text=clean_target,
            model_id=model.strip() or None,
            audio_bytes=audio_bytes,
            audio_mimetype=audio_mime,
            spoken_transcript=transcript,
        )
        result["progress"] = get_learner_progress(
            settings.database_path, user_id.strip() or "default-learner"
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Speaking evaluation error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Could not evaluate your recording. Verify your API key and selected model.",
        ) from exc


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def serve_index() -> FileResponse:
    """Serve the Duolingo-like single-page speaking studio."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend assets not found.")
    return FileResponse(str(index_path))
