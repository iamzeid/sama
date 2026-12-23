"""Official Gemini API model discovery with TTL caching."""

from __future__ import annotations

import logging
import time
from typing import Any

from app.config import Settings

logger = logging.getLogger(__name__)

# In-memory TTL cache shared across requests in the worker process.
_model_cache: dict[str, Any] = {
    "fetched_at": 0.0,
    "models": [],
    "source": "uninitialized",
    "error": None,
}


def _normalize_model_id(name: str) -> str:
    """Strip leading 'models/' prefix returned by the Gemini API."""
    return name.removeprefix("models/").strip()


def _is_chat_capable(model_obj: Any) -> bool:
    """Keep models that support content generation for the LlamaIndex agent."""
    supported = getattr(model_obj, "supported_actions", None) or getattr(
        model_obj, "supported_generation_methods", None
    )
    if supported is None:
        return True
    methods = {str(m).lower() for m in supported}
    return "generatecontent" in methods or "generate_content" in methods


def _serialize_model(model_obj: Any, default_model: str) -> dict[str, Any]:
    raw_name = getattr(model_obj, "name", "") or ""
    model_id = _normalize_model_id(raw_name)
    display_name = getattr(model_obj, "display_name", None) or getattr(
        model_obj, "displayName", None
    ) or model_id
    description = getattr(model_obj, "description", None) or ""
    input_limit = getattr(model_obj, "input_token_limit", None) or getattr(
        model_obj, "inputTokenLimit", None
    )
    output_limit = getattr(model_obj, "output_token_limit", None) or getattr(
        model_obj, "outputTokenLimit", None
    )

    return {
        "id": model_id,
        "display_name": display_name,
        "description": description[:220] if description else "",
        "input_token_limit": input_limit,
        "output_token_limit": output_limit,
        "is_default": model_id == default_model,
    }


def _sort_models(models: list[dict[str, Any]], default_model: str) -> list[dict[str, Any]]:
    """Pin default model first, then sort newest/Gemini models alphabetically."""
    return sorted(
        models,
        key=lambda m: (
            0 if m["id"] == default_model else 1,
            0 if "gemini" in m["id"].lower() else 1,
            m["id"].lower(),
        ),
    )


def list_available_models(
    settings: Settings,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch available models via the official google-genai `models.list()` endpoint.

    Uses `GET /v1beta/models` under the hood through the official `google-genai` SDK.
    Returns a clean JSON-ready dict containing `models`, `default_model`, `source`,
    `cached_at`, and optional `warning`.
    """
    now = time.time()
    ttl = settings.model_cache_ttl_seconds
    cache_fresh = (
        not force_refresh
        and _model_cache["models"]
        and (now - _model_cache["fetched_at"]) < ttl
    )

    if cache_fresh:
        return {
            "default_model": settings.default_model,
            "source": _model_cache["source"],
            "cached": True,
            "fetched_at": int(_model_cache["fetched_at"]),
            "models": _model_cache["models"],
            "warning": _model_cache["error"],
        }

    api_key = settings.resolved_api_key
    fallback_entry = {
        "id": settings.default_model,
        "display_name": f"{settings.default_model} (Default)",
        "description": "Configured default model. Set GEMINI_API_KEY to load the full live model list from the official Gemini API.",
        "input_token_limit": None,
        "output_token_limit": None,
        "is_default": True,
    }

    if not api_key:
        warning = "GEMINI_API_KEY is not configured. Showing only the configured default model."
        return {
            "default_model": settings.default_model,
            "source": "fallback",
            "cached": False,
            "fetched_at": int(now),
            "models": [fallback_entry],
            "warning": warning,
        }

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        fetched: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for model_obj in client.models.list():
            if not _is_chat_capable(model_obj):
                continue
            item = _serialize_model(model_obj, settings.default_model)
            model_id = item["id"]
            if not model_id or model_id in seen_ids:
                continue
            # Exclude non-conversational utility models
            lower_id = model_id.lower()
            if any(skip in lower_id for skip in ("embedding", "aqa", "imagen", "veo")):
                continue
            seen_ids.add(model_id)
            fetched.append(item)

        if settings.default_model not in seen_ids:
            fetched.append(
                {
                    **fallback_entry,
                    "description": "Configured default model (pinned; not returned in current models.list() page).",
                }
            )

        sorted_models = _sort_models(fetched, settings.default_model)
        _model_cache.update(
            {
                "fetched_at": now,
                "models": sorted_models,
                "source": "official_api",
                "error": None,
            }
        )
        logger.info("Loaded %d models from official Gemini API endpoint", len(sorted_models))
        return {
            "default_model": settings.default_model,
            "source": "official_api",
            "cached": False,
            "fetched_at": int(now),
            "models": sorted_models,
            "warning": None,
        }

    except Exception as exc:
        logger.warning("Failed to list models from Gemini API: %s", exc)
        warning = "Could not reach the official Gemini models endpoint; showing cached or default model."
        if _model_cache["models"]:
            return {
                "default_model": settings.default_model,
                "source": "stale_cache",
                "cached": True,
                "fetched_at": int(_model_cache["fetched_at"]),
                "models": _model_cache["models"],
                "warning": warning,
            }
        return {
            "default_model": settings.default_model,
            "source": "fallback",
            "cached": False,
            "fetched_at": int(now),
            "models": [fallback_entry],
            "warning": warning,
        }


def clear_model_cache() -> None:
    """Clear the in-memory model cache (useful for tests)."""
    _model_cache.update(
        {
            "fetched_at": 0.0,
            "models": [],
            "source": "uninitialized",
            "error": None,
        }
    )
