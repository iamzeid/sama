"""Latency-aware LLM provider factory (no demo mode).

- Latency-critical interactive tasks ('router', 'coach', 'chat', 'explain') route
  through Gemini Live models via WebSocket when using Gemini.
- Background/non-blocking tasks ('background') use the standard chat model.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Literal, TypeVar, get_args, get_origin

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from backend.s2s import get_api_key as get_gemini_key
from backend.s2s import invoke_live_text

T = TypeVar("T", bound=BaseModel)

_LIVE_TASKS = {"router", "coach", "chat", "explain"}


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


def get_chat_model(
    task: str = "general",
    temperature: float = 0.3,
) -> Any:
    """Return a standard LangChain chat model (used for Ollama, OpenAI, or background tasks)."""
    provider = get_provider_name()
    max_tokens = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "400"))

    if task == "router":
        thinking_budget = 0
        max_tokens = min(max_tokens, 160)
    elif task == "explain":
        thinking_budget = 128
        max_tokens = max(max_tokens, 320)
    else:
        thinking_budget = 0

    if provider == "gemini":
        api_key = get_gemini_key()
        if not api_key:
            raise RuntimeError("GOOGLE_API_KEY (or GEMINI_API_KEY) is required for LLM_PROVIDER=gemini.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            google_api_key=api_key,
            temperature=temperature,
            max_output_tokens=max_tokens,
            thinking_budget=thinking_budget,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=os.getenv("OLLAMA_MODEL", "llama3.2"),
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            temperature=temperature,
            num_predict=max_tokens,
        )

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for LLM_PROVIDER=openai.")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            temperature=temperature,
            max_tokens=max_tokens,
        )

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
    """Invoke structured output, routing latency-sensitive Gemini tasks to Gemini Live."""
    provider = get_provider_name()
    use_live = provider == "gemini" and task in _LIVE_TASKS

    if use_live:
        required_keys = {name for name, f in schema.model_fields.items() if f.is_required()}
        format_hint = _build_compact_format_hint(schema)
        live_system = (
            f"{system_prompt}\n\n"
            "Return ONLY a single JSON object with real values (do NOT return a JSON schema, "
            "do NOT wrap in markdown or 'properties'). Use this exact shape:\n"
            f"{format_hint}"
        )
        max_tokens = 140 if task == "router" else 300
        raw_text, model_used = invoke_live_text(
            system_prompt=live_system,
            user_prompt=user_prompt,
            max_output_tokens=max_tokens,
        )
        try:
            parsed = schema.model_validate(_extract_json_object(raw_text, required_keys=required_keys))
            return parsed, model_used
        except Exception:
            # Single fast retry asking strictly for filled values.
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
    if provider == "gemini" and task in _LIVE_TASKS:
        return invoke_live_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_output_tokens=260,
        )

    model = get_chat_model(task=task, temperature=temperature)
    resp = model.invoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
    )
    return str(resp.content).strip(), provider


def get_provider_status() -> dict[str, Any]:
    try:
        provider = get_provider_name()
        return {
            "configured_provider": provider,
            "ready": True,
            "s2s_configured": bool(get_gemini_key()),
            "live_for_interactive_tasks": provider == "gemini",
        }
    except RuntimeError as exc:
        return {
            "configured_provider": None,
            "ready": False,
            "error": str(exc),
            "s2s_configured": False,
            "live_for_interactive_tasks": False,
        }
