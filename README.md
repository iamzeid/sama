# LinguaSpeak — Decentralized LangGraph Swarm & Gemini Live S2S Tutor

A Duolingo-style English speaking and pronunciation web app rebuilt on a **100% live LangGraph Swarm architecture** (no central supervisor node — peer specialists hand off control directly via `langgraph.types.Command` with sticky `active_agent` state) paired with **fast Gemini REST structured outputs** and **Gemini Live native Speech-to-Speech (S2S)** for real-time voice roleplay.

## Screenshots

| Home — Learning Path | Lesson — Focus Card |
| :---: | :---: |
| ![Home learning path view showing Daily Goal, Unit 1 Everyday Sounds, lesson nodes, and Start Lesson CTA](./screenshots/01-home.png) | ![One-card focus lesson view with pronunciation stress and IPA hints](./screenshots/02-lesson.png) |
| *Daily goal tracking, unit path, and lesson selection.* | *One-card focus drill with stress and IPA pronunciation hints.* |

| Lesson — Feedback Sheet | Live S2S Speaking Call |
| :---: | :---: |
| ![Lesson view with bottom feedback sheet showing pronunciation score, word chips, Explain, and Continue buttons](./screenshots/03-lesson-feedback.png) | ![Live Speech-to-Speech speaking call view with listening orb and live captions](./screenshots/04-live-call.png) |
| *Scored pronunciation feedback with word-level chips and coach explanations.* | *Real-time Gemini Live voice roleplay with live captions.* |

| Lesson Complete |
| :---: |
| ![Lesson complete reward screen showing XP gained, accuracy, and streak](./screenshots/05-complete.png) |
| *End-of-lesson reward summary with XP, accuracy, and streak.* |


## Swarm Architecture
- **No central supervisor hub** (`backend/graph.py`, `backend/agents/handoff.py`): A stateless `route_to_active_agent` conditional edge on `START` dispatches explicit UI intents directly to their specialist peer and resumes `intent="auto"` turns at the thread's sticky `active_agent` (persisted in `MemorySaver`).
- **Direct peer-to-peer `Command` handoffs**:
  - `pronunciation_coach` → `progress_tracker` (or `END` in `explain` mode), or LLM peer handoff in `auto` mode.
  - `speaking_partner` → `progress_tracker` (keeping `speaking_partner` as sticky `active_agent`), or LLM peer handoff in `auto` mode.
  - `progress_tracker` → `curriculum_planner` on the final exercise of a drill, or `END` (also answers `intent="status"` without mutating XP).
  - `curriculum_planner` → `END` after recommending the next unlocked lesson.
- **Safety guards**: `SWARM_REGISTRY` validates allowed peer-to-peer edges, `visited_agents` prevents handoff cycles, and `max_steps` bounds turn depth.
- **Fast REST Gemini agents** (`backend/llm.py`): Text/JSON specialist calls and `auto` peer handoff decisions run on `gemini-3.5-flash-lite` (with automatic fallback to `gemini-3.6-flash`, `gemini-3.8-flash`, and `gemini-2.5-flash-lite`) with native JSON Schema structured outputs, reused HTTP keep-alive clients, model-aware `thinking_level`, bounded timeouts, jittered retries, and failure cooldowns.
- **Native S2S Live Call (`/ws/s2s`)** (`backend/s2s.py`): Streams real **16kHz mono PCM16** mic audio to Gemini Live (`gemini-live-1`, `gemini-4-live`, `gemini-3.8-live`, `gemini-3.1-flash-live-preview`, `gemini-2.5-flash-native-audio-preview-12-2025`) on `v1beta`.
- **Swarm introspection**: `GET /api/health` exposes `architecture: "swarm"` and the full peer handoff topology; `POST /api/turn` returns `active_agent` and `handoff_history` alongside `trace`.

## Quick Start
1. Copy `.env.example` to `.env` and set `GOOGLE_API_KEY`.
2. Run `pip install -r requirements.txt` and `uvicorn backend.main:app --reload --port 8000`.
3. Open `http://127.0.0.1:8000`.
