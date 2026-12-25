# LinguaSpeak — Low-Latency LangGraph Supervisor & Gemini Live S2S Tutor

A Duolingo-style English speaking and pronunciation web app backed by a **100% live LangGraph Supervisor multi-agent architecture** optimized for low latency using **Gemini Live / S2S models**.

There is **no demo mode** and no fake agent fallbacks. Set `GOOGLE_API_KEY` (or configure `ollama` / `openai`) in `.env` before running.

## Why It's Fast
- **Interactive tasks use Gemini Live** (`backend/s2s.py` + `backend/llm.py`): `supervisor`, `pronunciation_coach`, `speaking_partner`, and Max **✨ Explain** all run on the low-latency Gemini Live WebSocket model chain (`gemini-4-live`, `gemini-3.8-live`, `gemini-3.1-flash-live-preview`, `gemini-live-2.5-flash-native-audio`, `gemini-3.8-live-extended-thinking`) instead of slow standard REST `generateContent` calls.
- **Working-model caching**: Once a Live model succeeds, it's promoted to the front of the chain in memory so subsequent turns don't waste seconds re-probing unavailable models.
- **Fewer hot-path hops**: Mid-lesson drill cards skip `curriculum_planner` until `is_last_exercise=True` (or when `intent="next_lesson"`), cutting two sequential LLM calls off every card.
- **Background tasks stay on standard models**: `curriculum_planner` uses `task="background"`.
- **Native S2S Live Call (`/ws/s2s`)**: Streams real **16kHz mono PCM16** mic audio directly to Gemini Live and plays back native **24kHz PCM16** audio with live captions.

## Quick Start (Windows 11)
1. Copy `.env.example` to `.env` and set `GOOGLE_API_KEY`.
2. Double-click `run_windows.bat` (or run `pip install -r requirements.txt` and `uvicorn backend.main:app --reload --port 8000`).
3. Open `http://127.0.0.1:8000`.
