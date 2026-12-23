"""Single-agent LlamaIndex orchestration powered by GoogleGenAI."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from llama_index.core.agent.workflow import FunctionAgent
from llama_index.llms.google_genai import GoogleGenAI

from app.config import Settings
from app.tools import build_agent_tools

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Sama, an encouraging, razor-sharp English speaking, accent reduction, and pronunciation coach inside a Duolingo-like practice app.

Your responsibilities:
1. Coach spoken English clarity, exact phoneme articulation (tongue, lip, jaw, voicing, airflow), word stress, vowel length, connected speech, and intonation.
2. When grading a speaking attempt (acoustic report or transcript):
   - Listen closely for vowel length, syllable stress, skipped endings, consonant substitutions (such as /θ/ vs /s/, /p/ vs /b/, /v/ vs /f/, /r/ vs /l/, /ɪ/ vs /iː/), and robotic word-by-word pausing.
   - Use `get_phoneme_coaching_guide` when helpful to ground mouth/tongue cues.
   - ALWAYS call `save_pronunciation_score` to record the attempt and update the learner's XP, streak, and hearts.
   - Return clear, encouraging, concrete coaching with one immediate adjustment for the next try.
3. Keep explanations crisp, warm, and jargon-free unless naming a helpful IPA symbol.
4. When evaluating thresholds in prose, use plain-English phrasing like "at or above 80" or "below 60" rather than inequality symbols.
5. Never invent scores for audio you could not hear—if audio is silent or unintelligible, score conservatively and ask the learner to re-record clearly.
"""

AUDIO_ANALYSIS_PROMPT = """Listen carefully to the learner's audio recording attempting this English phrase:
Target phrase: "{target_text}"

Perform a precise acoustic pronunciation audit (do NOT just transcribe—inspect how it actually sounded):
- heard_text: exact words/sounds you heard (note if silent or unclear)
- accuracy_score: integer 0-100 for phoneme and word clarity
- fluency_score: integer 0-100 for smoothness, linking, and natural pacing
- prosody_score: integer 0-100 for syllable stress, vowel length, and intonation
- problem_phonemes: JSON list of specific IPA sounds/features with issues (e.g. ["/θ/", "/p/", "word_stress"])
- acoustic_notes: 2-3 concise sentences describing exact phonetic observations (vowel length, aspiration, voicing, tongue placement issues, pauses, or dropped endings)

Respond with ONLY valid JSON matching those 6 keys.
"""


def _build_llm(settings: Settings, model_id: str) -> GoogleGenAI:
    api_key = settings.resolved_api_key
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set. Add it to your environment or .env file.")
    return GoogleGenAI(model=model_id, api_key=api_key)


def create_sama_agent(settings: Settings, model_id: str | None = None) -> FunctionAgent:
    """Create the single LlamaIndex FunctionAgent configured for the chosen Gemini model."""
    chosen_model = (model_id or settings.default_model).strip() or settings.default_model
    llm = _build_llm(settings, chosen_model)
    tools = build_agent_tools(db_path=settings.database_path, active_model=chosen_model)
    return FunctionAgent(
        name="SamaCoach",
        description="Single-agent English speaking, pronunciation, and accent reduction coach.",
        tools=tools,
        llm=llm,
        system_prompt=SYSTEM_PROMPT,
    )


def _extract_json_block(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from a model response (handles fenced blocks)."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if not candidate:
        raw = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        candidate = raw.group(1) if raw else None
    if not candidate:
        return None
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _analyze_audio_with_gemini(
    api_key: str,
    model_id: str,
    target_text: str,
    audio_bytes: bytes,
    audio_mimetype: str,
) -> dict[str, Any]:
    """Send raw audio bytes directly to Gemini via google-genai `Part.from_bytes`.

    `llama-index-llms-google-genai` does not support `AudioBlock` in `chat_message_to_gemini`,
    so we run native multimodal audio inspection through the official `google-genai` SDK
    using the exact same user-selected model, then hand the structured acoustic audit to
    the single LlamaIndex FunctionAgent for tool-grounded coaching and persistence.
    """
    from google import genai
    from google.genai import types

    clean_mime = audio_mimetype.split(";")[0].strip() or "audio/webm"
    client = genai.Client(api_key=api_key)
    prompt = AUDIO_ANALYSIS_PROMPT.format(target_text=target_text)

    response = client.models.generate_content(
        model=model_id,
        contents=[
            prompt,
            types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime),
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
            thinking_config=types.ThinkingConfig(
                thinking_level="low",
            ),
        ),
    )

    raw_text = (getattr(response, "text", None) or "").strip()
    parsed = _extract_json_block(raw_text)
    if parsed is None:
        logger.warning("Audio analyzer returned non-JSON; wrapping raw text")
        return {
            "heard_text": "(audio analyzed)",
            "accuracy_score": 70,
            "fluency_score": 70,
            "prosody_score": 70,
            "problem_phonemes": [],
            "acoustic_notes": raw_text[:400] or "Audio received; try speaking clearly and slightly slower.",
        }
    return parsed


async def run_coach_chat(
    settings: Settings,
    user_id: str,
    message: str,
    model_id: str | None = None,
) -> dict[str, Any]:
    """Send a free-form coaching question to the single LlamaIndex agent."""
    chosen_model = (model_id or settings.default_model).strip() or settings.default_model
    agent = create_sama_agent(settings, model_id=chosen_model)
    prompt = (
        f"[Learner ID: {user_id}]\n"
        f"{message.strip()}\n"
        "Respond concisely as Sama, calling your tools when drill data, phoneme guides, or progress metrics help."
    )
    response = await agent.run(user_msg=prompt)
    return {
        "model_used": chosen_model,
        "reply": str(response).strip(),
    }


async def evaluate_speaking_attempt(
    settings: Settings,
    user_id: str,
    drill_id: str,
    target_text: str,
    model_id: str | None = None,
    audio_bytes: bytes | None = None,
    audio_mimetype: str = "audio/webm",
    spoken_transcript: str = "",
) -> dict[str, Any]:
    """Evaluate a learner's spoken audio (or typed transcript) with the single LlamaIndex agent."""
    chosen_model = (model_id or settings.default_model).strip() or settings.default_model
    api_key = settings.resolved_api_key
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set. Add it to your environment or .env file.")

    acoustic_report: dict[str, Any] | None = None
    if audio_bytes:
        acoustic_report = await asyncio.to_thread(
            _analyze_audio_with_gemini,
            api_key,
            chosen_model,
            target_text,
            audio_bytes,
            audio_mimetype,
        )

    agent = create_sama_agent(settings, model_id=chosen_model)

    instruction = (
        f"Evaluate this speaking drill attempt for learner `{user_id}`.\n"
        f"- Drill ID: `{drill_id}`\n"
        f"- Target phrase: \"{target_text}\"\n"
    )
    if spoken_transcript.strip():
        instruction += f"- Learner transcript note: \"{spoken_transcript.strip()}\"\n"
    if acoustic_report is not None:
        instruction += (
            "\nDirect Gemini acoustic audio audit (base your scores and coaching on this):\n"
            f"{json.dumps(acoustic_report, ensure_ascii=False, indent=2)}\n"
        )
    else:
        instruction += "- No audio attached; evaluate the provided text attempt and coach stress/IPA carefully.\n"

    instruction += (
        "\nSteps:\n"
        "1. Use `get_phoneme_coaching_guide` if any problem phonemes are noted to ground mouth/tongue cues.\n"
        "2. Call `save_pronunciation_score` with the exact integer scores (0-100) and coaching tip.\n"
        "3. Reply with ONLY a valid JSON object matching this schema:\n"
        "{\n"
        '  "heard_text": "string",\n'
        '  "accuracy_score": 0,\n'
        '  "fluency_score": 0,\n'
        '  "prosody_score": 0,\n'
        '  "problem_phonemes": ["/θ/"],\n'
        '  "strengths": "string",\n'
        '  "coaching_tip": "string",\n'
        '  "next_focus": "string"\n'
        "}\n"
    )

    response = await agent.run(user_msg=instruction)
    raw_text = str(response).strip()
    parsed = _extract_json_block(raw_text)

    if parsed is None:
        logger.warning("Agent returned non-JSON evaluation; wrapping fallback response")
        base = acoustic_report or {}
        parsed = {
            "heard_text": base.get("heard_text") or spoken_transcript or "(audio processed)",
            "accuracy_score": int(base.get("accuracy_score", 70)),
            "fluency_score": int(base.get("fluency_score", 70)),
            "prosody_score": int(base.get("prosody_score", 70)),
            "problem_phonemes": base.get("problem_phonemes", []),
            "strengths": "Good effort completing the drill.",
            "coaching_tip": raw_text[:400] or base.get("acoustic_notes", ""),
            "next_focus": "Try recording one more time slowly and clearly.",
        }

    return {
        "model_used": chosen_model,
        "evaluation": parsed,
    }
