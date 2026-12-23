# Sama — Learning that feels like playing.

A production-ready, Duolingo-like English speaking, accent reduction, and pronunciation web app powered by a **single LlamaIndex `FunctionAgent`** (`llama-index-core` + `llama-index-llms-google-genai`).

## Preview


| ![Level up your skills with fun, game-based challenges that keep you hooked.](./screenshots/hero-section.png) |
|:--:|
| *Level up your skills with fun, game-based challenges that keep you hooked.* |


| ![Test your speaking and pronunciation capabilty.](./screenshots/speaking.png) |
|:--:|
| *Test your speaking and pronunciation capabilty.* |


| ![Get instant feedback.](./screenshots/result.png) |
|:--:|
| *Get instant feedback.* |


| ![Ask Sama how to pronunciation any tricky sounds.](./screenshots/ask-sama.png) |
|:--:|
| *Ask Sama how to pronunciation any tricky sounds.* |


## Overview

- **Default model:** `gemini-helium`
- **Dynamic Model Picker:** Queries Google's official `models.list()` API endpoint (`GET /v1beta/models` via `google-genai`) with TTL caching and manual refresh, letting you switch to any available `generateContent` model at runtime.
- **Multimodal Speaking Evaluation:** Sends browser-recorded audio directly to Gemini through LlamaIndex `AudioBlock` so acoustic cues (vowel length, syllable stress, consonant aspiration, rhythm, and intonation) are graded without a lossy speech-to-text detour.
- **Duolingo-like Loop:** 5 speaking tracks (Minimal Pairs, Vowel Clarity, Word Stress & Rhythm, Connected Speech, Shadowing), XP, daily streak, 5 hearts, mastered drill tracking, and weak-phoneme focus cards persisted in SQLite.

## Project Structure

```
sama-speaking-coach/
├── app/
│   ├── config.py           # Pydantic settings (.env driven, default gemini-helium)
│   ├── models_catalog.py   # Official Gemini API models.list() fetcher + TTL cache
│   ├── curriculum.py       # 5 speaking units, IPA, stress guides, phoneme cues
│   ├── db.py               # SQLite persistence (XP, streaks, hearts, attempts)
│   ├── tools.py            # Bound LlamaIndex tools for the single agent
│   ├── agent.py            # Single FunctionAgent + GoogleGenAI runner
│   ├── main.py             # FastAPI production server + healthcheck
│   └── static/             # Dark-mode responsive SPA (HTML/CSS/JS)
├── tests/
│   └── test_app.py         # Pytest unit tests
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Quick Start (Local)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Add your GEMINI_API_KEY inside .env

uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000`.

## Production Deployment

### Option 1: Docker Compose (VPS / Home Server)

```bash
cp .env.example .env
# Set GEMINI_API_KEY in .env
docker compose up -d --build
```

The SQLite database persists under `./data/sama.db` via the mounted volume.

### Option 2: Google Cloud Run

```bash
gcloud run deploy sama-speaking-coach \
  --source . \
  --allow-unauthenticated \
  --set-env-vars "DEFAULT_MODEL=gemini-helium,APP_ENV=production" \
  --set-secrets "GEMINI_API_KEY=GEMINI_API_KEY:latest"
```

### Option 3: Render / Railway / Fly.io

1. Push the repository to GitHub.
2. Select **Dockerfile** as the runtime.
3. Set `GEMINI_API_KEY` and optionally `DEFAULT_MODEL=gemini-helium`.
4. Point the platform health check to `/healthz`.

## API Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/healthz` | Liveness and readiness check |
| `GET` | `/api/models?refresh=false` | Live Gemini model list via official API endpoint |
| `GET` | `/api/curriculum` | Speaking units, drills, IPA, and phoneme guides |
| `GET` | `/api/progress/{user_id}` | Learner XP, level, streak, hearts, weak phonemes |
| `POST` | `/api/hearts/refill` | Restore hearts back to 5 |
| `POST` | `/api/evaluate` | Multipart audio (or transcript) evaluation via single LlamaIndex agent |
| `POST` | `/api/chat` | Free-form coaching Q&A with the single LlamaIndex agent |

## Running Tests

```bash
pytest -v
```
