# LinguaSpeak — Low-Latency LangGraph Supervisor & Gemini Live S2S Tutor

A Duolingo-style English speaking and pronunciation web app backed by a **100% live LangGraph multi-agent architecture** with **fast Gemini REST structured outputs** for turn evaluation and **Gemini Live native Speech-to-Speech (S2S)** for real-time voice roleplay.

| ![Level up your skills with fun, game-based challenges that keep you hooked.](./screenshots/demo.gif) |
|:--:|
| *Level up your skills with fun, game-based challenges that keep you hooked.* |


## Why It's Fast & Reliable
- **Text/structured agents use persistent Gemini REST** (`backend/llm.py`): `pronunciation_coach`, `speaking_partner`, `curriculum_planner`, Max **✨ Explain**, and the `auto` `supervisor` run on `gemini-3.5-flash-lite` (with automatic fallback to `gemini-3.6-flash`, `gemini-3.8-flash`, and `gemini-2.5-flash-lite`) using **native JSON Schema structured outputs**, reused HTTP keep-alive clients, model-aware `thinking_level`, bounded timeouts, jittered retries, and failure cooldowns.
- **No wasted sequential hops** (`backend/agents/supervisor.py`): Explicit UI intents (`speak_drill`, `explain`, `roleplay`, `next_lesson`) route directly without 3–5 redundant supervisor LLM round-trips per turn, while `intent="auto"` still routes through the live LLM supervisor.
- **Native S2S Live Call (`/ws/s2s`)** (`backend/s2s.py`): Streams real **16kHz mono PCM16** mic audio to Gemini Live (`gemini-live-1`, `gemini-4-live`, `gemini-3.8-live`, `gemini-3.1-flash-live-preview`, `gemini-2.5-flash-native-audio-preview-12-2025`) on `v1beta` with model-specific `thinking_config`, multi-turn `receive()` looping, barge-in interruption handling, live streaming captions, and clean disconnect handling.
- **Opt-in Live text mode**: Set `USE_LIVE_FOR_TEXT=1` in `.env` only if you explicitly want text/JSON agents routed over Gemini Live WebSockets.

## Quick Start
1. Copy `.env.example` to `.env` and set `GOOGLE_API_KEY`.
2. Double-click `run_windows.bat` (or run `pip install -r requirements.txt` and `uvicorn backend.main:app --reload --port 8000`).
3. Open `http://127.0.0.1:8000`.
