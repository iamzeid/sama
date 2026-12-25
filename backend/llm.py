"""Low-latency, resilient LLM provider factory (no demo mode).

Architecture:
- Text and structured specialist agents ('router', 'coach', 'chat', 'explain', 'background')
  use persistent-connection Gemini REST `generateContent` (`gemini-3.5-flash-lite` primary)
  with native JSON Schema structured outputs, model-aware thinking settings, bounded timeouts,
  and fast fallback across backup models. This eliminates the WebSocket handshake overhead,
  audio-only modality errors, invalid `thinking_budget` errors, and fragile JSON parsing
  caused by misrouting text/JSON turns through Gemini Live audio models.
- Native real-time Speech-to-Speech (S2S) voice calls stay on Gemini Live WebSockets
  in `backend/s2s.py`.
- Optional opt-in `USE_LIVE_FOR_TEXT=1` preserves routing interactive text tasks through
  Gemini Live if explicitly requested.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from typing import Any, Literal, TypeVar, get_args, get_origin

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from backend.s2s import get_api_key as get_gemini_key
from backend.s2s import invoke_live_text

T = TypeVar("T", bound=BaseModel)

_LIVE_TASKS = {"router", "coach", "chat", "explain"}

DEFAULT_GEMINI_TEXT_MODELS: list[str] = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-2.5-flash-lite",
]

_FAILURE_COOLDOWN_SECONDS = 300.0
_MAX_RETRIES_PER_MODEL = 2

_state_lock = threading.Lock()
_cached_gemini_model: str | None = None
_failed_gemini_models: dict[str, float] = {}
_gemini_clients: dict[tuple[str, int], Any] = {}
_chat_models: dict[tuple[Any, ...], Any] = {}


def get_provider_name() -> str:
    configured = os.getenv("LLM_PROVIDER", "").strip().lower()
    if configured:
        return configured
    if get_gemini_key():
        return "gemini"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    raise RuntimeError(
        "No LLM provider configured. Set GOOGLE_API_KEY (recommended), "
        "OPENAI_API_KEY, or LLM_PROVIDER=ollama in your .env file."
    )


def _use_live_for_text() -> bool:
    return os.getenv("USE_LIVE_FOR_TEXT", "").strip().lower() in ("1", "true", "yes")


def get_gemini_text_model_chain() -> list[str]:
    """Return prioritized Gemini REST model IDs, honoring GEMINI_MODEL and working cache."""
    override = os.getenv("GEMINI_MODELS", "").strip()
    if override:
        base = [m.strip() for m in override.split(",") if m.strip()]
    else:
        single = os.getenv("GEMINI_MODEL", "").strip()
        if single:
            base = [single, *[m for m in DEFAULT_GEMINI_TEXT_MODELS if m != single]]
        else:
            base = list(DEFAULT_GEMINI_TEXT_MODELS)

    with _state_lock:
        cached = _cached_gemini_model
    if cached and cached in base:
        return [cached, *[m for m in base if m != cached]]
    return base


def _remember_gemini_model(model_name: str) -> None:
    global _cached_gemini_model
    with _state_lock:
        _cached_gemini_model = model_name
        _failed_gemini_models.pop(model_name, None)


def _forget_gemini_model(model_name: str) -> None:
    global _cached_gemini_model
    with _state_lock:
        if _cached_gemini_model == model_name:
            _cached_gemini_model = None


def _mark_gemini_model_failed(model_name: str) -> None:
    with _state_lock:
        _failed_gemini_models[model_name] = time.monotonic()


def _is_gemini_model_in_cooldown(model_name: str) -> bool:
    with _state_lock:
        failed_at = _failed_gemini_models.get(model_name)
        if failed_at is None:
            return False
        if (time.monotonic() - failed_at) >= _FAILURE_COOLDOWN_SECONDS:
            _failed_gemini_models.pop(model_name, None)
            return False
        return True


def _active_gemini_models() -> list[str]:
    chain = get_gemini_text_model_chain()
    active = [m for m in chain if not _is_gemini_model_in_cooldown(m)]
    if active:
        return active
    with _state_lock:
        _failed_gemini_models.clear()
    return chain


def _is_legacy_gemini_2x(model_name: str) -> bool:
    name = model_name.lower()
    return "gemini-2." in name or "gemini-1." in name


def _supports_minimal_thinking_level(model_name: str) -> bool:
    name = model_name.lower()
    # gemini-3.8-flash and gemini-3.7-flash accept LOW/MEDIUM/HIGH only (reject MINIMAL).
    if "gemini-3.8-flash" in name or "gemini-3.7-flash" in name:
        return False
    return True


def _build_gemini_thinking_config(model_name: str, task: str) -> dict[str, Any]:
    """Return a valid thinking_config dict matching the target Gemini model's schema."""
    if _is_legacy_gemini_2x(model_name):
        return {"thinking_budget": 0}
    if _supports_minimal_thinking_level(model_name):
        return {"thinking_level": "MINIMAL"}
    return {"thinking_level": "LOW"}


def _task_max_output_tokens(task: str) -> int:
    """Return generous output caps so thinking tokens never truncate JSON mid-object."""
    configured = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "600"))
    if task == "router":
        return max(256, min(configured, 512))
    if task == "explain":
        return max(configured, 600)
    if task == "chat":
        return max(configured, 512)
    return max(configured, 512)


def _get_gemini_client(api_key: str, timeout_seconds: float = 15.0) -> Any:
    """Return a cached google-genai Client so HTTP keep-alive connections are reused."""
    timeout_ms = max(3000, int(timeout_seconds * 1000))
    cache_key = (api_key, timeout_ms)
    with _state_lock:
        existing = _gemini_clients.get(cache_key)
        if existing is not None:
            return existing

    from google import genai

    # Explicitly pin v1beta and keep SDK retries minimal so we control fast fallback/backoff.
    api_ver = os.getenv("GEMINI_API_VERSION", "v1beta").strip() or "v1beta"
    http_opts: dict[str, Any] = {
        "api_version": api_ver,
        "timeout": timeout_ms,
        "retry_options": {"attempts": 1},
    }
    try:
        client = genai.Client(api_key=api_key, http_options=http_opts)
    except Exception:
        # Compatibility fallback for older google-genai versions without retry_options dict support.
        client = genai.Client(
            api_key=api_key,
            http_options={"api_version": api_ver, "timeout": timeout_ms},
        )

    with _state_lock:
        _gemini_clients[cache_key] = client
    return client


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
            " 401 ",
            " 403 ",
            "http 401",
            "http 403",
        )
    )


def _is_transient_error(err_text: str) -> bool:
    lower = err_text.lower()
    return any(
        token in lower
        for token in (
            "429",
            "500",
            "502",
            "503",
            "504",
            "408",
            "rate limit",
            "resource_exhausted",
            "quota",
            "unavailable",
            "deadline",
            "timeout",
            "timed out",
            "connection",
            "reset by peer",
            "temporary",
            "overloaded",
        )
    )


def _is_model_unavailable_error(err_text: str) -> bool:
    lower = err_text.lower()
    return any(
        token in lower
        for token in (
            "404",
            "not found",
            "is not supported",
            "no longer available",
            "deprecated",
            "model not found",
        )
    )


def _extract_message_text(content: Any) -> str:
    """Safely extract plain text from a LangChain message content string or block list."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "".join(parts).strip()
    return str(content).strip()


def _build_gemini_generate_config(
    model_name: str,
    system_prompt: str,
    task: str,
    temperature: float,
    schema: type[BaseModel] | None = None,
) -> dict[str, Any]:
    """Build a model-compatible GenerateContentConfig dict for google-genai."""
    cfg: dict[str, Any] = {
        "system_instruction": system_prompt,
        "max_output_tokens": _task_max_output_tokens(task),
        "thinking_config": _build_gemini_thinking_config(model_name, task),
    }
    # Gemini 3.5+ and Gemini 4 deprecate custom sampling parameters like temperature.
    if _is_legacy_gemini_2x(model_name):
        cfg["temperature"] = temperature

    if schema is not None:
        cfg["response_mime_type"] = "application/json"
        cfg["response_json_schema"] = schema.model_json_schema()

    return cfg


def _invoke_gemini_rest(
    system_prompt: str,
    user_prompt: str,
    task: str,
    temperature: float,
    schema: type[T] | None = None,
    timeout_seconds: float = 15.0,
) -> tuple[Any, str]:
    """Call Gemini REST generateContent with caching, native JSON schema, retries, and fallback."""
    api_key = get_gemini_key()
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY (or GEMINI_API_KEY) is required for LLM_PROVIDER=gemini.")

    client = _get_gemini_client(api_key, timeout_seconds=timeout_seconds)
    errors: list[str] = []
    required_keys = (
        {name for name, f in schema.model_fields.items() if f.is_required()} if schema else None
    )

    for model_name in _active_gemini_models():
        config = _build_gemini_generate_config(
            model_name=model_name,
            system_prompt=system_prompt,
            task=task,
            temperature=temperature,
            schema=schema,
        )
        for attempt in range(_MAX_RETRIES_PER_MODEL + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=user_prompt,
                    config=config,
                )
                raw_text = (getattr(response, "text", None) or "").strip()
                if not raw_text:
                    raise ValueError("Empty response text from Gemini API.")

                if schema is not None:
                    try:
                        parsed = schema.model_validate_json(raw_text)
                    except Exception:
                        parsed = schema.model_validate(
                            _extract_json_object(raw_text, required_keys=required_keys)
                        )
                    _remember_gemini_model(model_name)
                    return parsed, model_name

                _remember_gemini_model(model_name)
                return raw_text, model_name

            except Exception as exc:
                err_text = str(exc).strip()[:220]
                if _is_auth_error(err_text):
                    raise RuntimeError(f"Gemini API authentication failed: {err_text}") from exc

                # Older google-genai SDK versions may not accept `response_json_schema`.
                if (
                    schema is not None
                    and "response_json_schema" in config
                    and "response_json_schema" in err_text
                ):
                    config = dict(config)
                    config.pop("response_json_schema", None)
                    config["response_schema"] = schema
                    continue

                if _is_model_unavailable_error(err_text):
                    _forget_gemini_model(model_name)
                    _mark_gemini_model_failed(model_name)
                    errors.append(f"{model_name}: {err_text}")
                    break

                if _is_transient_error(err_text) and attempt < _MAX_RETRIES_PER_MODEL:
                    delay = (0.25 * (2**attempt)) + random.uniform(0.0, 0.15)
                    time.sleep(delay)
                    continue

                # Non-retryable parse/validation/400 error on this attempt.
                if attempt == 0 and schema is not None and isinstance(exc, ValueError):
                    # One quick retry with stricter JSON hint on the same model.
                    config = dict(config)
                    config["system_instruction"] = (
                        f"{system_prompt}\n"
                        f"Return ONLY valid JSON matching keys {sorted(schema.model_fields.keys())}."
                    )
                    continue

                _forget_gemini_model(model_name)
                errors.append(f"{model_name}: {err_text}")
                break

    summary = " | ".join(errors[:6])
    raise RuntimeError(f"All Gemini models failed ({len(errors)} model attempts): {summary}")


def get_chat_model(
    task: str = "general",
    temperature: float = 0.3,
) -> Any:
    """Return a cached standard LangChain chat model (for Ollama, OpenAI, or direct callers)."""
    provider = get_provider_name()
    max_tokens = _task_max_output_tokens(task)

    if provider == "gemini":
        api_key = get_gemini_key()
        if not api_key:
            raise RuntimeError("GOOGLE_API_KEY (or GEMINI_API_KEY) is required for LLM_PROVIDER=gemini.")
        model_name = get_gemini_text_model_chain()[0]
        cache_key = (provider, model_name, task, max_tokens, temperature, api_key)
        with _state_lock:
            cached = _chat_models.get(cache_key)
        if cached is not None:
            return cached

        from langchain_google_genai import ChatGoogleGenerativeAI

        kwargs: dict[str, Any] = {
            "model": model_name,
            "google_api_key": api_key,
            "max_output_tokens": max_tokens,
            "max_retries": 1,
            "timeout": 15,
        }
        thinking_cfg = _build_gemini_thinking_config(model_name, task)
        if "thinking_budget" in thinking_cfg:
            kwargs["thinking_budget"] = thinking_cfg["thinking_budget"]
            kwargs["temperature"] = temperature
        else:
            kwargs["thinking_level"] = thinking_cfg["thinking_level"].lower()

        instance = ChatGoogleGenerativeAI(**kwargs)
        with _state_lock:
            _chat_models[cache_key] = instance
        return instance

    if provider == "ollama":
        model_name = os.getenv("OLLAMA_MODEL", "llama3.2")
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        cache_key = (provider, model_name, base_url, max_tokens, temperature)
        with _state_lock:
            cached = _chat_models.get(cache_key)
        if cached is not None:
            return cached

        from langchain_ollama import ChatOllama

        instance = ChatOllama(
            model=model_name,
            base_url=base_url,
            temperature=temperature,
            num_predict=max_tokens,
        )
        with _state_lock:
            _chat_models[cache_key] = instance
        return instance

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for LLM_PROVIDER=openai.")
        model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        cache_key = (provider, model_name, max_tokens, temperature, api_key)
        with _state_lock:
            cached = _chat_models.get(cache_key)
        if cached is not None:
            return cached

        from langchain_openai import ChatOpenAI

        instance = ChatOpenAI(
            model=model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=2,
            timeout=15,
        )
        with _state_lock:
            _chat_models[cache_key] = instance
        return instance

    raise RuntimeError(f"Unsupported LLM_PROVIDER: '{provider}'. Use 'gemini', 'ollama', or 'openai'.")


def _build_compact_format_hint(schema: type[BaseModel]) -> str:
    """Build a concise example JSON template (avoids models echoing JSON Schema metadata)."""
    example: dict[str, Any] = {}
    for name, field in schema.model_fields.items():
        ann = field.annotation
        if get_origin(ann) is Literal:
            opts = ", ".join(repr(x) for x in get_args(ann))
            example[name] = f"<one of: {opts}>"
        elif ann is list[str] or get_origin(ann) is list:
            example[name] = ["<short item>"]
        elif ann is int:
            example[name] = 0
        else:
            example[name] = f"<{field.description or name}>"
    return json.dumps(example, ensure_ascii=False)


def _extract_json_object(raw: str, required_keys: set[str] | None = None) -> dict[str, Any]:
    """Extract the best matching JSON object from model output, ignoring echoed JSON Schemas."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()

    decoder = json.JSONDecoder()
    candidates: list[dict[str, Any]] = []
    pos = 0
    while True:
        start = cleaned.find("{", pos)
        if start == -1:
            break
        try:
            obj, end = decoder.raw_decode(cleaned, start)
            if isinstance(obj, dict):
                candidates.append(obj)
            pos = end
        except json.JSONDecodeError:
            pos = start + 1

    if not candidates:
        raise ValueError(f"Live model did not return valid JSON: {raw[:200]}")

    # Prefer a non-schema dict containing the required keys.
    if required_keys:
        for obj in reversed(candidates):
            if "properties" in obj and not required_keys.issubset(obj.keys()):
                continue
            if required_keys.issubset(obj.keys()):
                return obj

    for obj in candidates:
        if not ("properties" in obj and "title" in obj):
            return obj

    raise ValueError(f"Live model echoed JSON Schema instead of values: {raw[:200]}")


def invoke_structured_fast(
    schema: type[T],
    system_prompt: str,
    user_prompt: str,
    task: str = "general",
    temperature: float = 0.2,
) -> tuple[T, str]:
    """Invoke structured output with native schema validation, caching, and retries."""
    provider = get_provider_name()

    if provider == "gemini":
        if task in _LIVE_TASKS and _use_live_for_text():
            required_keys = {name for name, f in schema.model_fields.items() if f.is_required()}
            format_hint = _build_compact_format_hint(schema)
            live_system = (
                f"{system_prompt}\n\n"
                "Return ONLY a single JSON object with real values (do NOT return a JSON schema, "
                "do NOT wrap in markdown or 'properties'). Use this exact shape:\n"
                f"{format_hint}"
            )
            max_tokens = _task_max_output_tokens(task)
            raw_text, model_used = invoke_live_text(
                system_prompt=live_system,
                user_prompt=user_prompt,
                max_output_tokens=max_tokens,
            )
            try:
                parsed = schema.model_validate(_extract_json_object(raw_text, required_keys=required_keys))
                return parsed, model_used
            except Exception:
                retry_text, retry_model = invoke_live_text(
                    system_prompt=(
                        f"Output ONLY raw JSON matching keys {sorted(schema.model_fields.keys())}. "
                        "Fill in real values, never output schema metadata."
                    ),
                    user_prompt=f"{user_prompt}\nFormat example: {format_hint}",
                    max_output_tokens=max_tokens,
                )
                parsed = schema.model_validate(_extract_json_object(retry_text, required_keys=required_keys))
                return parsed, retry_model

        return _invoke_gemini_rest(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            task=task,
            temperature=temperature,
            schema=schema,
        )

    model = get_chat_model(task=task, temperature=temperature)
    structured = model.with_structured_output(schema)
    parsed = structured.invoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
    )
    return parsed, provider


def invoke_text_fast(
    system_prompt: str,
    user_prompt: str,
    task: str = "chat",
    temperature: float = 0.5,
) -> tuple[str, str]:
    provider = get_provider_name()
    if provider == "gemini":
        if task in _LIVE_TASKS and _use_live_for_text():
            return invoke_live_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_output_tokens=_task_max_output_tokens(task),
            )
        return _invoke_gemini_rest(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            task=task,
            temperature=temperature,
            schema=None,
        )

    model = get_chat_model(task=task, temperature=temperature)
    resp = model.invoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
    )
    return _extract_message_text(resp.content), provider


def get_provider_status() -> dict[str, Any]:
    try:
        provider = get_provider_name()
        return {
            "configured_provider": provider,
            "ready": True,
            "s2s_configured": bool(get_gemini_key()),
            "live_for_interactive_tasks": provider == "gemini" and _use_live_for_text(),
            "text_models": get_gemini_text_model_chain() if provider == "gemini" else [provider],
        }
    except RuntimeError as exc:
        return {
            "configured_provider": None,
            "ready": False,
            "error": str(exc),
            "s2s_configured": False,
            "live_for_interactive_tasks": False,
            "text_models": [],
        }
