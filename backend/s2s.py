"""Gemini Live native Speech-to-Speech (S2S) & Live API bridge.

Fixes WebSocket HTTP 404, INVALID_ARGUMENT, premature disconnect, and retry-storm issues:
1. Uses current Gemini Developer API Live models (`gemini-live-1`, `gemini-4-live`,
   `gemini-3.8-live`, `gemini-3.1-flash-live-preview`,
   `gemini-2.5-flash-native-audio-preview-12-2025`), removing retired Vertex-only IDs.
2. Explicitly pins `v1beta` first (avoiding `google-genai >= 3.0` defaulting to `v1`,
   which returns HTTP 404 for Live WebSockets), falling back to `v1alpha` if needed.
3. Builds model-specific `thinking_config` (`gemini-3.8-live` omits it,
   `gemini-live-1` / `gemini-4-live` / `gemini-3.1-flash-live-preview` use
   `thinking_level="MINIMAL"`, `extended-thinking` uses `thinking_level="LOW"`,
   and legacy `2.5` uses `thinking_budget=0`).
4. Loops `session.receive()` across multiple turns instead of dropping the call
   after the first reply, and forwards barge-in `interrupted` signals to the browser.
5. Separates client disconnects / malformed frames from Gemini model failures so
   a closed browser tab never evicts the working model cache or triggers reconnect loops.
6. Caches the working `(model_name, api_version)` thread-safely and applies a
   short failure cooldown so unavailable models aren't re-probed on every request.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import threading
import time
from typing import Any

DEFAULT_S2S_MODELS: list[str] = [
    "gemini-live-1",
    "gemini-4-live",
    "gemini-3.8-live",
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-preview-12-2025",
]

ALL_SUPPORTED_S2S_MODELS: tuple[str, ...] = tuple(DEFAULT_S2S_MODELS)

API_VERSIONS: tuple[str, ...] = ("v1beta", "v1alpha")

# Cooldown window (seconds) before re-probing a failed (model, api_version) pair.
_FAILURE_COOLDOWN_SECONDS = 300.0

_cache_lock = threading.Lock()
_cached_working_target: tuple[str, str] | None = None
_failed_targets: dict[tuple[str, str], float] = {}


def get_s2s_model_chain() -> list[str]:
    """Return prioritized S2S model names, placing the cached working model first."""
    override = os.getenv("GEMINI_S2S_MODELS", "").strip()
    base = [m.strip() for m in override.split(",") if m.strip()] if override else list(DEFAULT_S2S_MODELS)
    with _cache_lock:
        cached = _cached_working_target
    if cached and cached[0] in base:
        cached_model = cached[0]
        return [cached_model, *[m for m in base if m != cached_model]]
    return base


def _get_api_version_chain(model_name: str) -> list[str]:
    """Return prioritized API versions for a Live model."""
    override = os.getenv("GEMINI_LIVE_API_VERSION", "").strip()
    if override:
        return [override]
    with _cache_lock:
        cached = _cached_working_target
    if cached and cached[0] == model_name:
        cached_ver = cached[1]
        return [cached_ver, *[v for v in API_VERSIONS if v != cached_ver]]
    return list(API_VERSIONS)


def _remember_working_model(model_name: str, api_version: str = "v1beta") -> None:
    global _cached_working_target
    with _cache_lock:
        _cached_working_target = (model_name, api_version)
        _failed_targets.pop((model_name, api_version), None)


def _forget_cached_model(model_name: str, api_version: str | None = None) -> None:
    global _cached_working_target
    with _cache_lock:
        if _cached_working_target and _cached_working_target[0] == model_name and (
            api_version is None or _cached_working_target[1] == api_version
        ):
            _cached_working_target = None


def _mark_target_failed(model_name: str, api_version: str) -> None:
    with _cache_lock:
        _failed_targets[(model_name, api_version)] = time.monotonic()


def _is_target_in_cooldown(model_name: str, api_version: str) -> bool:
    with _cache_lock:
        failed_at = _failed_targets.get((model_name, api_version))
        if failed_at is None:
            return False
        if (time.monotonic() - failed_at) >= _FAILURE_COOLDOWN_SECONDS:
            _failed_targets.pop((model_name, api_version), None)
            return False
        return True


def _clear_failure_cooldowns() -> None:
    with _cache_lock:
        _failed_targets.clear()


def _is_auth_error(err_text: str) -> bool:
    lower = err_text.lower()
    return any(
        token in lower
        for token in (
            "api_key_invalid",
            "api key not valid",
            "invalid api key",
            "unauthenticated",
            "permission_denied",
            "http 401",
            "http 403",
            " 401 ",
            " 403 ",
        )
    )


def _build_thinking_config(model_name: str) -> dict[str, Any] | None:
    """Return model-compatible thinking_config for Gemini Live API, or None to omit."""
    name = model_name.lower()
    if "extended-thinking" in name:
        # gemini-3.8-live-extended-thinking rejects MINIMAL and thinking_budget.
        return {"thinking_level": "LOW"}
    if "gemini-3.8-live" in name:
        # gemini-3.8-live uses built-in interleaved reasoning and rejects thinking_config.
        return None
    if "2.5" in name:
        # Legacy Gemini 2.5 native audio models use thinking_budget.
        return {"thinking_budget": 0}
    # gemini-live-1, gemini-4-live, gemini-3.1-flash-live-preview use thinking_level.
    return {"thinking_level": "MINIMAL"}


def build_live_config(
    model_name: str,
    system_instruction: str,
    voice_name: str = "Kore",
    modality: str = "AUDIO",
    max_output_tokens: int | None = None,
) -> dict[str, Any]:
    """Build a low-latency, schema-valid Gemini Live config for the given model."""
    config: dict[str, Any] = {
        "response_modalities": [modality],
        "system_instruction": system_instruction,
        "max_output_tokens": max_output_tokens or int(os.getenv("S2S_MAX_OUTPUT_TOKENS", "1024")),
    }

    if modality == "AUDIO":
        config["speech_config"] = {
            "voice_config": {
                "prebuilt_voice_config": {"voice_name": voice_name},
            }
        }
        config["output_audio_transcription"] = {}
        config["input_audio_transcription"] = {}

    thinking_cfg = _build_thinking_config(model_name)
    if thinking_cfg is not None:
        config["thinking_config"] = thinking_cfg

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


async def _close_genai_client(client: Any) -> None:
    """Best-effort cleanup of an async google-genai client."""
    aio = getattr(client, "aio", None)
    if aio is not None and hasattr(aio, "aclose"):
        try:
            await aio.aclose()
        except Exception:
            pass
    if hasattr(client, "close"):
        try:
            client.close()
        except Exception:
            pass


def _build_candidate_targets() -> list[tuple[str, str]]:
    """Return ordered (model_name, api_version) candidates, skipping cooled-down pairs."""
    all_targets: list[tuple[str, str]] = []
    active_targets: list[tuple[str, str]] = []
    for model_name in get_s2s_model_chain():
        for api_ver in _get_api_version_chain(model_name):
            pair = (model_name, api_ver)
            all_targets.append(pair)
            if not _is_target_in_cooldown(model_name, api_ver):
                active_targets.append(pair)
    if active_targets:
        return active_targets
    # If every target cooled down, clear cooldowns and try the full chain again.
    _clear_failure_cooldowns()
    return all_targets


def _is_disconnect_exc(exc: BaseException) -> bool:
    """Return True if an exception indicates the browser WebSocket closed."""
    name = type(exc).__name__
    if name in ("WebSocketDisconnect", "ClientDisconnected"):
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "websocket is not connected",
            "cannot call \"send\" once a close message has been sent",
            "cannot call 'send' once a close message has been sent",
            "close message has been sent",
            "websocket disconnect",
        )
    )


async def _safe_send_json(websocket: Any, payload: dict[str, Any]) -> bool:
    """Send JSON to browser WebSocket; return False if client disconnected."""
    try:
        await websocket.send_json(payload)
        return True
    except Exception:
        return False


def _is_audio_only_live_model(model_name: str) -> bool:
    lower = model_name.lower()
    return any(
        key in lower
        for key in (
            "native-audio",
            "gemini-live-1",
            "gemini-4-live",
            "gemini-3.8-live",
            "gemini-3.1-flash-live",
        )
    )


async def _invoke_live_text_async(
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int = 512,
    timeout_seconds: float = 10.0,
) -> tuple[str, str]:
    """Run a single text turn on Gemini Live (optional fallback / explicit Live text mode)."""
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set in .env.")

    from google import genai

    errors: list[str] = []

    for model_name, api_ver in _build_candidate_targets():
        # Native-audio Live models reject modality="TEXT"; start with AUDIO directly to avoid wasted RTT.
        modalities = ("AUDIO",) if _is_audio_only_live_model(model_name) else ("TEXT", "AUDIO")
        client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
        try:
            for modality in modalities:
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
                    errors.append(f"{model_name}@{api_ver}/{modality}: empty response")
                except Exception as exc:
                    err_text = str(exc).strip()[:160]
                    errors.append(f"{model_name}@{api_ver}/{modality}: {err_text}")
                    if _is_auth_error(err_text):
                        raise RuntimeError(f"Gemini API authentication failed: {err_text}") from exc
                    _forget_cached_model(model_name, api_ver)
                    if "404" in err_text or "not found" in err_text.lower():
                        _mark_target_failed(model_name, api_ver)
                        break
                    if "invalid" in err_text.lower() and modality == "AUDIO":
                        _mark_target_failed(model_name, api_ver)
        finally:
            await _close_genai_client(client)

    summary = " | ".join(errors[:6])
    raise RuntimeError(f"All Gemini Live models failed ({len(errors)} attempts): {summary}")


def invoke_live_text(
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int = 512,
    timeout_seconds: float = 10.0,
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


async def run_s2s_bridge(
    websocket: Any,
    mode: str,
    target_phrase: str,
    scenario: str,
    starter: str = "",
) -> None:
    """Bi-directional audio bridge between browser WebSocket and Gemini Live API."""
    api_key = get_api_key()
    if not api_key:
        await _safe_send_json(
            websocket,
            {
                "type": "error",
                "message": "GOOGLE_API_KEY is not set in .env. Add it to start Live Call.",
            },
        )
        return

    from google import genai

    system_prompt = build_s2s_system_prompt(mode, target_phrase=target_phrase, scenario=scenario)
    errors: list[str] = []

    for model_name, api_ver in _build_candidate_targets():
        client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
        config = build_live_config(model_name, system_prompt, modality="AUDIO")
        client_disconnected = False
        session_established = False
        try:
            async with client.aio.live.connect(model=model_name, config=config) as session:
                session_established = True
                _remember_working_model(model_name, api_ver)
                if not await _safe_send_json(
                    websocket, {"type": "ready", "model": f"{model_name}@{api_ver}"}
                ):
                    return

                awaiting_greeting_turn = False
                if mode == "roleplay" and starter.strip():
                    try:
                        await _safe_send_json(websocket, {"type": "greeting_start"})
                        await session.send_client_content(
                            turns={
                                "role": "user",
                                "parts": [
                                    {
                                        "text": (
                                            "Start the roleplay call right now by greeting the learner warmly "
                                            "out loud in 1-2 short, natural spoken sentences. "
                                            f"Suggested opening: {starter.strip()}"
                                        )
                                    }
                                ],
                            },
                            turn_complete=True,
                        )
                        awaiting_greeting_turn = True
                    except Exception:
                        awaiting_greeting_turn = False

                stop_event = asyncio.Event()

                async def browser_to_gemini() -> None:
                    nonlocal client_disconnected, awaiting_greeting_turn
                    while not stop_event.is_set():
                        try:
                            msg = await websocket.receive()
                        except Exception as exc:
                            if _is_disconnect_exc(exc):
                                client_disconnected = True
                                stop_event.set()
                                return
                            raise
                        if msg.get("type") == "websocket.disconnect":
                            client_disconnected = True
                            stop_event.set()
                            return
                        raw_bytes = msg.get("bytes")
                        if raw_bytes:
                            # Ensure even byte length for 16-bit PCM.
                            if len(raw_bytes) % 2 == 1:
                                raw_bytes = raw_bytes[:-1]
                            if raw_bytes:
                                await session.send_realtime_input(
                                    audio={"data": raw_bytes, "mime_type": "audio/pcm;rate=16000"}
                                )
                            continue
                        raw_text = msg.get("text")
                        if not raw_text:
                            continue
                        try:
                            payload = json.loads(raw_text)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(payload, dict):
                            continue
                        msg_type = payload.get("type")
                        if msg_type == "audio_end":
                            await session.send_realtime_input(audio_stream_end=True)
                        elif msg_type == "text" and payload.get("text"):
                            awaiting_greeting_turn = False
                            await session.send_client_content(
                                turns={
                                    "role": "user",
                                    "parts": [{"text": str(payload["text"])[:400]}],
                                },
                                turn_complete=True,
                            )
                        elif msg_type == "end":
                            client_disconnected = True
                            stop_event.set()
                            return

                async def gemini_to_browser() -> None:
                    nonlocal client_disconnected, awaiting_greeting_turn
                    saw_nonzero_audio = False
                    # Loop receive() because google-genai stops iterating after each turn_complete.
                    while not stop_event.is_set():
                        received_any = False
                        async for response in session.receive():
                            received_any = True
                            if stop_event.is_set():
                                return
                            if getattr(response, "go_away", None):
                                await _safe_send_json(
                                    websocket,
                                    {"type": "info", "message": "Live session will renew soon."},
                                )
                            server_content = getattr(response, "server_content", None)
                            if not server_content:
                                continue
                            if getattr(server_content, "interrupted", False):
                                saw_nonzero_audio = False
                                if not await _safe_send_json(websocket, {"type": "interrupted"}):
                                    client_disconnected = True
                                    stop_event.set()
                                    return
                            model_turn = getattr(server_content, "model_turn", None)
                            if model_turn and getattr(model_turn, "parts", None):
                                for part in model_turn.parts:
                                    inline = getattr(part, "inline_data", None)
                                    if inline and getattr(inline, "data", None):
                                        data = inline.data
                                        if isinstance(data, (bytes, bytearray)):
                                            if not saw_nonzero_audio and len(data) <= 4 and not any(data):
                                                continue
                                            saw_nonzero_audio = True
                                            b64 = base64.b64encode(data).decode("ascii")
                                        else:
                                            saw_nonzero_audio = True
                                            b64 = str(data)
                                        if not await _safe_send_json(
                                            websocket,
                                            {
                                                "type": "audio",
                                                "data": b64,
                                                "mime": getattr(inline, "mime_type", "audio/pcm;rate=24000"),
                                            },
                                        ):
                                            client_disconnected = True
                                            stop_event.set()
                                            return
                            in_tx = getattr(server_content, "input_transcription", None)
                            if in_tx and getattr(in_tx, "text", None):
                                awaiting_greeting_turn = False
                                if not await _safe_send_json(
                                    websocket,
                                    {"type": "transcript", "role": "user", "text": in_tx.text},
                                ):
                                    client_disconnected = True
                                    stop_event.set()
                                    return
                            out_tx = getattr(server_content, "output_transcription", None)
                            if out_tx and getattr(out_tx, "text", None):
                                if not await _safe_send_json(
                                    websocket,
                                    {"type": "transcript", "role": "assistant", "text": out_tx.text},
                                ):
                                    client_disconnected = True
                                    stop_event.set()
                                    return
                            interaction_status = getattr(server_content, "interaction_status", None)
                            if getattr(server_content, "turn_complete", False) and interaction_status != "IN_PROGRESS":
                                saw_nonzero_audio = False
                                payload: dict[str, Any] = {"type": "turn_complete"}
                                if awaiting_greeting_turn:
                                    payload["is_greeting"] = True
                                    awaiting_greeting_turn = False
                                if not await _safe_send_json(websocket, payload):
                                    client_disconnected = True
                                    stop_event.set()
                                    return
                        if not received_any:
                            # Underlying stream closed cleanly.
                            return

                up = asyncio.create_task(browser_to_gemini())
                down = asyncio.create_task(gemini_to_browser())
                done, pending = await asyncio.wait({up, down}, return_when=asyncio.FIRST_COMPLETED)
                stop_event.set()
                for task in pending:
                    task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)

                for task in done:
                    exc = task.exception()
                    if exc:
                        if client_disconnected or _is_disconnect_exc(exc):
                            return
                        raise exc
                return
        except Exception as exc:
            if client_disconnected or _is_disconnect_exc(exc):
                return
            err_text = str(exc).strip()[:160]
            if _is_auth_error(err_text):
                await _safe_send_json(
                    websocket,
                    {"type": "error", "message": f"Gemini API authentication failed: {err_text}"},
                )
                return
            if session_established:
                # Session already connected & ran; report cleanly instead of masking with fallback loop.
                await _safe_send_json(
                    websocket,
                    {"type": "error", "message": f"Live Call ended unexpectedly: {err_text}"},
                )
                return
            _forget_cached_model(model_name, api_ver)
            if "404" in err_text or "not found" in err_text.lower() or "invalid" in err_text.lower():
                _mark_target_failed(model_name, api_ver)
            errors.append(f"{model_name}@{api_ver}: {err_text}")
            continue
        finally:
            await _close_genai_client(client)

    await _safe_send_json(
        websocket,
        {
            "type": "error",
            "message": f"All Gemini Live S2S models failed: {' | '.join(errors[:6])}",
        },
    )
