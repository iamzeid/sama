![Sama — Concept, Single Agent, Supervisor, and Swarm](./assets/sama-banner.jpg)

# Sama

This repo started as a personal challenge: take one use case—an adaptive AI English speaking and pronunciation coach—and rebuild it across different agent architectures to see how each approach actually holds up in code. I named it **Sama** because it's easy to pronounce across languages and carries good meanings in a few of them (sky/elevation in Arabic, harmony in Sanskrit, respect in Japanese).

`main` is just the index and reflection. The actual work lives across the branches below, in the order I built them.

## Branches at a Glance

| Branch | What's inside |
| :--- | :--- |
| [`main`](https://github.com/iamzeid/sama/tree/main) | Repo index, evolution overview, and architecture comparison (this branch). |
| [`sama-concept`](https://github.com/iamzeid/sama/tree/sama-concept) | First draft in Markdown: problem framing, native speech-to-speech idea, tool contracts, and tutoring prompt. |
| [`sama-single-agent`](https://github.com/iamzeid/sama/tree/sama-single-agent) | First working app using a **LlamaIndex `FunctionAgent`**, FastAPI, SQLite, and Gemini multimodal audio (`AudioBlock`). |
| [`sama-supervisor-agent`](https://github.com/iamzeid/sama/tree/sama-supervisor-agent) | Multi-agent **LangGraph Supervisor** (`StateGraph`) with 4 specialists and **Gemini Live** WebSocket native S2S (`/ws/s2s`). |
| [`sama-swarm`](https://github.com/iamzeid/sama/tree/sama-swarm) | Decentralized **LangGraph Swarm** with direct peer `Command` handoffs, sticky `active_agent`, cycle guards, and **Gemini Live** S2S. |

---

## How the Architecture Evolved

```mermaid
flowchart LR
    subgraph S1["Single Agent"]
        direction TB
        U1["User Audio"] --> A1["FunctionAgent"]
        A1 --> T1["5 Tools + SQLite"]
    end

    subgraph S2["Supervisor"]
        direction TB
        U2["User"] --> SUP["Supervisor"]
        SUP <--> P2["Pronunciation"]
        SUP <--> SP2["Speaking"]
        SUP <--> PR2["Progress"]
        SUP <--> C2["Curriculum"]
    end

    subgraph S3["Swarm"]
        direction TB
        U3["User"] --> R3["Stateless Router"]
        R3 --> P3["Active Specialist"]
        P3 -->|"Command handoff"| PE3["Next Peer"]
    end
```

### 1. [`sama-concept`](https://github.com/iamzeid/sama/tree/sama-concept) — Starting on paper

Before writing any code, I wrote down the full spec in one Markdown file. The main idea behind Sama is pretty simple: normal `STT -> LLM -> TTS` voice pipelines don't work well for pronunciation coaching because speech-to-text quietly fixes learner mistakes. If someone says *"I sank you"* instead of *"I thank you"*, transcription turns it into *"I thank you"* and the tutor never sees the error. On this branch I sketched out the native audio approach, the core tools, implicit recasting rules, and the session flow.

### 2. [`sama-single-agent`](https://github.com/iamzeid/sama/tree/sama-single-agent) — One agent doing everything

Next I built the first working web app on **FastAPI + SQLite + LlamaIndex `FunctionAgent`**: a Duolingo-style speaking coach with 5 practice tracks, XP, daily streaks, 5 hearts, weak-phoneme tracking, and a live Gemini model picker. Recorded audio goes straight to Gemini through LlamaIndex `AudioBlock` instead of running through STT first, and the agent gets 5 bound tools (`list_lesson_drills`, `get_phoneme_coaching_guide`, `save_pronunciation_score`, `fetch_learner_progress`, `get_drill_details`).

*What pushed the next step:* It was quick to build and genuinely fun to use, but putting scoring, explanations, progress updates, and open-ended coaching into a single prompt starts to feel cramped once you want real-time roleplay and multi-step lesson flows.

### 3. [`sama-supervisor-agent`](https://github.com/iamzeid/sama/tree/sama-supervisor-agent) — Splitting into a Supervisor and Specialists

I rebuilt the backend with **LangGraph**, putting a central `supervisor` node in front of 4 focused specialists: `pronunciation_coach`, `speaking_partner`, `progress_tracker`, and `curriculum_planner`. This is also where I added real-time **Gemini Live native Speech-to-Speech** over WebSockets (`/ws/s2s`, 16kHz PCM16 audio with barge-in and live captions) alongside fast Gemini REST structured outputs for grading turns.

*What pushed the next step:* Splitting the prompts by role made each piece much cleaner, but bouncing every turn back through a central LLM supervisor adds noticeable latency. Even after I added fast-path routing for explicit UI actions (`speak_drill`, `explain`, `roleplay`, `next_lesson`), I still had to maintain central routing rules on top of every specialist.

### 4. [`sama-swarm`](https://github.com/iamzeid/sama/tree/sama-swarm) — Dropping the hub for a Swarm

For the last iteration I removed the central supervisor node completely and moved to a decentralized **LangGraph Swarm**. A stateless `route_to_active_agent` edge (zero LLM calls) dispatches explicit UI intents straight to the right agent and resumes `auto` turns at the thread's sticky `active_agent`, persisted via `MemorySaver`. Specialists hand off directly to peers with LangGraph `Command` (for example, `pronunciation_coach -> progress_tracker -> curriculum_planner`).

To keep it predictable, I added `SWARM_REGISTRY` to validate allowed peer edges, `visited_agents` to catch cycles, and `max_steps` to cap turn depth. The API also returns the swarm topology and `handoff_history` so you can see exactly how each turn moved.

---

## Side-by-Side Comparison

| | [`sama-single-agent`](https://github.com/iamzeid/sama/tree/sama-single-agent) | [`sama-supervisor-agent`](https://github.com/iamzeid/sama/tree/sama-supervisor-agent) | [`sama-swarm`](https://github.com/iamzeid/sama/tree/sama-swarm) |
| :--- | :--- | :--- | :--- |
| **Framework** | LlamaIndex `FunctionAgent` | LangGraph `StateGraph` | LangGraph Swarm |
| **Control Flow** | Single tool-calling loop | Central supervisor hub with worker return edges | Direct peer `Command` handoffs + sticky `active_agent` |
| **Audio / Voice** | Recorded audio via `AudioBlock` | Gemini Live S2S (`/ws/s2s`) + REST structured outputs | Gemini Live S2S (`/ws/s2s`) + REST structured outputs |
| **Best Fit** | Fast MVP and simple drill loops | Strict central control and easy auditability | Multi-turn coaching with lower hop overhead |
| **Main Trade-off** | Prompt and tool bloat as features grow | Extra hub hops and central routing rules to maintain | Needs explicit handoff contracts and cycle guards |

---

## Key Takeaways

- **Start single-agent.** `sama-single-agent` already handles most of the core drill loop with way less moving parts than the multi-agent versions.
- **A naive LLM supervisor hurts voice latency.** Adding deterministic fast-paths for explicit UI clicks made a big difference before I even tried removing the hub.
- **Swarms fit stateful tutoring naturally—with guardrails.** Keeping the learner with `speaking_partner` or `pronunciation_coach` through `active_agent` feels clean, but it only stays predictable because of the allowed-edge registry, `visited_agents` check, and step limit.
- **Raw audio isn't optional for pronunciation.** Sending audio directly to multimodal or native S2S models beats `STT -> LLM -> TTS` every time, because transcription erases the exact mistakes you're trying to coach.

---

## Trying Any Branch Locally

```bash
git clone https://github.com/iamzeid/sama.git
cd sama
git checkout sama-swarm   # or sama-concept, sama-single-agent, sama-supervisor-agent
```

Each branch has its own `README.md` with setup instructions, `.env` variables, and screenshots or demos.
