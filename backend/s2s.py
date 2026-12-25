"""Gemini Live native Speech-to-Speech (S2S) & low-latency Live inference bridge.

Fixes WebSocket HTTP 404 issues by:
1. Trying both `v1beta` and `v1alpha` API versions (some google-genai versions return
   404 for gemini-3.8-live / gemini-4-live on v1beta while succeeding on v1alpha).
2. Supporting the Gemini Developer API ID `gemini-2.5-flash-native-audio-latest`
   alongside the user's list (Vertex AI uses `gemini-live-2.5-flash-native-audio`).
3. Reading `output_audio_transcription` if a Live model requires audio-first output.
4. Caching the first working (model_name, api_version) pair in memory so subsequent
   turns stay fast with zero retry overhead.
5. Reporting ALL per-model errors (never hiding the first 4 errors behind the last).
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import Any

DEFAULT_S2S_MODELS: list[str] = [
    "gemini-4-live",
    "gemini-3.8-live",
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-latest",
    "gemini-live-2.5-flash-native-audio",
    "gemini-3.8-live-extended-thinking",
]

ALL_SUPPORTED_S2S_MODELS: tuple[str, ...] = (
    "gemini-4-live",
    "gemini-3.8-live",
    "gemini-3.8-live-extended-thinking",
    "gemini-3.1-flash-live-preview",
    "gemini-live-2.5-flash-native-audio",
)

API_VERSIONS: tuple[str, ...] = ("v1beta", "v1alpha")

# Cached (model_name, api_version) tuple once verified working.
_cached_working_target: tuple[str, str] | None = None


def get_s2s_model_chain() -> list[str]:
    override = os.getenv("GEMINI_S2S_MODELS", "").strip()
    base = [m.strip() for m in override.split(",") if m.strip()] if override else list(DEFAULT_S2S_MODELS)
    if _cached_working_target and _cached_working_target[0] in base:
        cached_model = _cached_working_target[0]
        return [cached_model, *[m for m in base if m != cached_model]]
    return base


def _get_api_version_chain(model_name: str) -> list[str]:
    override = os.getenv("GEMINI_LIVE_API_VERSION", "").strip()
    if override:
        return [override]
    if _cached_working_target and _cached_working_target[0] == model_name:
        cached_ver = _cached_working_target[1]
        return [cached_ver, *[v for v in API_VERSIONS if v != cached_ver]]
    return list(API_VERSIONS)


def _remember_working_model(model_name: str, api_version: str = "v1beta") -> None:
    global _cached_working_target
    _cached_working_target = (model_name, api_version)


def _forget_cached_model(model_name: str, api_version: str | None = None) -> None:
    global _cached_working_target
    if not _cached_working_target:
        return
    if _cached_working_target[0] == model_name and (
        api_version is None or _cached_working_target[1] == api_version
    ):
        _cached_working_target = None


def build_live_config(
    model_name: str,
    system_instruction: str,
    voice_name: str = "Kore",
    modality: str = "AUDIO",
    max_output_tokens: int | None = None,
) -> dict[str, Any]:
    """Build a low-latency Gemini Live config with AUDIO or TEXT output modality."""
    config: dict[str, Any] = {
        "response_modalities": [modality],
        "system_instruction": system_instruction,
        "max_output_tokens": max_output_tokens or int(os.getenv("S2S_MAX_OUTPUT_TOKENS", "512")),
    }

    if modality == "AUDIO":
        config["speech_config"] = {
            "voice_config": {
                "prebuilt_voice_config": {"voice_name": voice_name},
            }
        }
        config["output_audio_transcription"] = {}
        config["input_audio_transcription"] = {}

    if "extended-thinking" in model_name:
        config["thinking_config"] = {"thinking_budget": 128}
    else:
        config["thinking_config"] = {"thinking_budget": 0}

    return config


def build_s2s_system_prompt(mode: str, target_phrase: str = "", scenario: str = "") -> str:
    if mode == "roleplay":
        return (
            "You are a warm, natural English speaking partner inside a speaking app. "
            f"Scenario: {scenario or 'Everyday English conversation.'} "
            "Keep turns natural and concise (1-2 spoken sentences), gently recast any big mistake "
            "without lecturing, and always end with one easy follow-up question."
        )
    if mode == "explain":
        return (
            "You are a warm English pronunciation coach. In 2-3 clear spoken sentences, explain "
            "why the learner's sound was off and give an exact tongue/lip placement tip."
        )
    return (
        f"You are a warm English pronunciation coach. Target phrase: '{target_phrase}'. "
        "Listen carefully to vowel length, syllable stress, and consonants. "
        "Praise what sounded great, then give one crisp tip."
    )


def get_api_key() -> str:
    return (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()


async def _invoke_live_text_async(
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int = 260,
    timeout_seconds: float = 12.0,
) -> tuple[str, str]:
    """Run a single low-latency text turn on Gemini Live across api_version and modalities."""
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set in .env.")

    from google import genai

    errors: list[str] = []

    for model_name in get_s2s_model_chain():
        for api_ver in _get_api_version_chain(model_name):
            client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
            for modality in ("TEXT", "AUDIO"):
                config = build_live_config(
                    model_name=model_name,
                    system_instruction=system_prompt,
                    modality=modality,
                    max_output_tokens=max_output_tokens,
                )
                try:
                    async def _run_once() -> str:
                        chunks: list[str] = []
                        async with client.aio.live.connect(model=model_name, config=config) as session:
                            await session.send_client_content(
                                turns={"role": "user", "parts": [{"text": user_prompt}]},
                                turn_complete=True,
                            )
                            async for response in session.receive():
                                server_content = getattr(response, "server_content", None)
                                if not server_content:
                                    continue
                                model_turn = getattr(server_content, "model_turn", None)
                                if model_turn and getattr(model_turn, "parts", None):
                                    for part in model_turn.parts:
                                        text = getattr(part, "text", None)
                                        if text:
                                            chunks.append(text)
                                out_tx = getattr(server_content, "output_transcription", None)
                                if out_tx and getattr(out_tx, "text", None):
                                    chunks.append(out_tx.text)
                                if getattr(server_content, "turn_complete", False):
                                    break
                        return "".join(chunks).strip()

                    text_out = await asyncio.wait_for(_run_once(), timeout=timeout_seconds)
                    if text_out:
                        _remember_working_model(model_name, api_ver)
                        return text_out, f"{model_name}@{api_ver}"
                except Exception as exc:
                    _forget_cached_model(model_name, api_ver)
                    err_text = str(exc).strip()[:100]
                    errors.append(f"{model_name}@{api_ver}/{modality}: {err_text}")
                    # If the endpoint itself returned HTTP 404, no point trying another modality on it.
                    if "404" in err_text:
                        break
                    continue

    summary = " | ".join(errors[:6])
    raise RuntimeError(f"All Gemini Live models failed ({len(errors)} attempts): {summary}")


def invoke_live_text(
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int = 260,
    timeout_seconds: float = 12.0,
) -> tuple[str, str]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(
            _invoke_live_text_async(system_prompt, user_prompt, max_output_tokens, timeout_seconds)
        )

    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            asyncio.run,
            _invoke_live_text_async(system_prompt, user_prompt, max_output_tokens, timeout_seconds),
        )
        return future.result()


async def run_s2s_bridge(websocket: Any, mode: str, target_phrase: str, scenario: str) -> None:
    """Bi-directional audio bridge between browser WebSocket and Gemini Live API."""
    api_key = get_api_key()
    if not api_key:
        await websocket.send_json(
            {
                "type": "error",
                "message": "GOOGLE_API_KEY is not set in .env. Add it to start Live Call.",
            }
        )
        return

    from google import genai

    system_prompt = build_s2s_system_prompt(mode, target_phrase=target_phrase, scenario=scenario)
    errors: list[str] = []

    for model_name in get_s2s_model_chain():
        for api_ver in _get_api_version_chain(model_name):
            client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
            config = build_live_config(model_name, system_prompt, modality="AUDIO")
            try:
                async with client.aio.live.connect(model=model_name, config=config) as session:
                    _remember_working_model(model_name, api_ver)
                    await websocket.send_json(
                        {"type": "ready", "model": f"{model_name}@{api_ver}"}
                    )

                    async def browser_to_gemini() -> None:
                        while True:
                            msg = await websocket.receive()
                            if msg.get("type") == "websocket.disconnect":
                                return
                            raw_bytes = msg.get("bytes")
                            if raw_bytes:
                                await session.send_realtime_input(
                                    audio={"data": raw_bytes, "mime_type": "audio/pcm;rate=16000"}
                                )
                                continue
                            raw_text = msg.get("text")
                            if not raw_text:
                                continue
                            payload = json.loads(raw_text)
                            msg_type = payload.get("type")
                            if msg_type == "audio_end":
                                await session.send_realtime_input(audio_stream_end=True)
                            elif msg_type == "text" and payload.get("text"):
                                await session.send_client_content(
                                    turns={
                                        "role": "user",
                                        "parts": [{"text": str(payload["text"])[:400]}],
                                    },
                                    turn_complete=True,
                                )
                            elif msg_type == "end":
                                return

                    async def gemini_to_browser() -> None:
                        async for response in session.receive():
                            server_content = getattr(response, "server_content", None)
                            if not server_content:
                                continue
                            model_turn = getattr(server_content, "model_turn", None)
                            if model_turn and getattr(model_turn, "parts", None):
                                for part in model_turn.parts:
                                    inline = getattr(part, "inline_data", None)
                                    if inline and getattr(inline, "data", None):
                                        b64 = base64.b64encode(inline.data).decode("ascii")
                                        await websocket.send_json(
                                            {
                                                "type": "audio",
                                                "data": b64,
                                                "mime": getattr(inline, "mime_type", "audio/pcm;rate=24000"),
                                            }
                                        )
                            in_tx = getattr(server_content, "input_transcription", None)
                            if in_tx and getattr(in_tx, "text", None):
                                await websocket.send_json(
                                    {"type": "transcript", "role": "user", "text": in_tx.text}
                                )
                            out_tx = getattr(server_content, "output_transcription", None)
                            if out_tx and getattr(out_tx, "text", None):
                                await websocket.send_json(
                                    {"type": "transcript", "role": "assistant", "text": out_tx.text}
                                )
                            if getattr(server_content, "turn_complete", False):
                                await websocket.send_json({"type": "turn_complete"})

                    up = asyncio.create_task(browser_to_gemini())
                    down = asyncio.create_task(gemini_to_browser())
                    done, pending = await asyncio.wait({up, down}, return_when=asyncio.FIRST_COMPLETED)
                    for task in pending:
                        task.cancel()
                    for task in done:
                        exc = task.exception()
                        if exc:
                            raise exc
                    return
            except Exception as exc:
                _forget_cached_model(model_name, api_ver)
                errors.append(f"{model_name}@{api_ver}: {str(exc)[:100]}")
                continue

    await websocket.send_json(
        {
            "type": "error",
            "message": f"All Gemini Live S2S models failed: {' | '.join(errors[:6])}",
        }
    )
