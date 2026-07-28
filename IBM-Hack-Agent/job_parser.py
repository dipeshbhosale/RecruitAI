"""
job_parser.py
-------------
Extracts structured job field values from free-form recruiter text using
the Groq API's tool-calling (function-calling) feature.

The parser is intentionally separate from the conversational agent so that
extraction logic can be tested independently.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from groq import Groq

import config
from config import ALL_FIELD_KEYS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool schema — built dynamically from field definitions in config.py
# ---------------------------------------------------------------------------

_PROPERTIES: dict[str, Any] = {}
for _fd in config.JOB_FIELDS:
    _prop: dict[str, Any] = {
        "type": "string",
        # Keep description concise; omit the example so the LLM never
        # copies example values into real slots.
        "description": _fd.description,
    }
    if _fd.options:
        _prop["enum"] = _fd.options
    _PROPERTIES[_fd.key] = _prop

# Groq tool-calling schema
EXTRACTION_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "extract_job_fields",
        "description": (
            "Extract any job-posting fields explicitly mentioned in the recruiter's "
            "message. Leave a field as null / omit it if the recruiter did NOT mention it."
        ),
        "parameters": {
            "type": "object",
            "properties": _PROPERTIES,
            # No 'required' here — all fields are optional in the extraction call
            # (the agent tracks which are required separately)
        },
    },
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_fields_from_text(
    text: str,
    client: Optional[Groq] = None,
    conversation_history: Optional[list[dict]] = None,
) -> dict[str, Any]:
    """
    Parse the full conversation and return a dict mapping field keys → extracted values.
    Fields not mentioned anywhere in the conversation are returned as None.

    Parameters
    ----------
    text : str
        The recruiter's latest message (also included in conversation_history).
    client : Groq | None
        An already-initialised Groq client. If None, one is created.
    conversation_history : list[dict] | None
        Full chat history in OpenAI message format (role/content dicts).
        When provided, extraction scans the ENTIRE conversation so values
        mentioned in earlier turns are never missed or hallucinated.

    Returns
    -------
    dict[str, Any]
        Keys match ALL_FIELD_KEYS; values are either strings or None.
    """
    if client is None:
        client = Groq(api_key=config.GROQ_API_KEY)

    # Build candidate list: extraction model first, then valid fallbacks
    primary = config.GROQ_EXTRACTION_MODEL
    tool_capable = [
        "llama-3.1-8b-instant",
        "llama-3.3-70b-versatile",
        "qwen/qwen3.6-27b",
    ]
    candidates: list[str] = [primary] + [m for m in tool_capable if m != primary]

    # Build the messages array for the extraction call.
    # Use full conversation history when available so the LLM can see every
    # field the recruiter mentioned across all turns — not just the latest.
    system_msg = {
        "role": "system",
        "content": (
            "You are a precise job-field extractor. "
            "Read the ENTIRE conversation below and extract ONLY the values the recruiter "
            "actually stated. "
            "NEVER invent, guess, or use placeholder/example values. "
            "If a field was not mentioned by the recruiter, omit it entirely (leave as null). "
            "Do NOT fill in defaults for missing fields."
        ),
    }

    if conversation_history:
        # Full history gives the LLM complete context
        messages: list[dict] = [system_msg] + conversation_history
    else:
        # Fallback: single-message extraction
        messages = [system_msg, {"role": "user", "content": text}]

    for model in candidates:
        try:
            response = client.chat.completions.create(
                model=model,
                temperature=0,          # deterministic extraction
                max_tokens=512,
                messages=messages,  # type: ignore[arg-type]
                tools=[EXTRACTION_TOOL],
                tool_choice={
                    "type": "function",
                    "function": {"name": "extract_job_fields"},
                },
            )

            tool_calls = response.choices[0].message.tool_calls
            if not tool_calls:
                logger.warning("Groq returned no tool call during extraction (model=%s).", model)
                return {key: None for key in ALL_FIELD_KEYS}

            raw: dict[str, Any] = json.loads(tool_calls[0].function.arguments)
            return _sanitise(raw)

        except Exception as exc:  # noqa: BLE001
            exc_str = str(exc)
            is_rate_limit = (
                "429" in exc_str
                or "rate_limit" in exc_str.lower()
                or "rate limit" in exc_str.lower()
            )
            if is_rate_limit:
                logger.warning("Rate limit on extraction model %s — trying next.", model)
                continue
            logger.error("Field extraction failed on model %s: %s", model, exc, exc_info=True)
            return {key: None for key in ALL_FIELD_KEYS}

    logger.error("All extraction model fallbacks exhausted.")
    return {key: None for key in ALL_FIELD_KEYS}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _sanitise(raw: dict[str, Any]) -> dict[str, Any]:
    """
    Normalise the raw extraction result:
    - Ensure all ALL_FIELD_KEYS are present (fill missing with None).
    - Convert empty strings to None.
    """
    result: dict[str, Any] = {}
    for key in ALL_FIELD_KEYS:
        val = raw.get(key)
        if isinstance(val, str) and not val.strip():
            val = None
        result[key] = val
    return result
