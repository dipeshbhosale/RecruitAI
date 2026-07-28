"""
agent.py
--------
Core AI agent that orchestrates the job-posting conversation.

Responsibilities:
  1. Receive a recruiter message.
  2. Extract any newly mentioned job fields via job_parser.
  3. Update ConversationMemory with the new slots.
  4. Decide the next step: ask for more info, show summary, or submit.
  5. Call the Groq API to generate the next assistant reply (streaming).
  6. Handle confirmation flow and portal submission.

LLM backend: Groq (via openai-compatible SDK).
"""

from __future__ import annotations

import logging
import re
from typing import Generator, Optional

from groq import Groq

import config
from chat_manager import (
    add_message,
    get_history_for_llm,
    get_memory,
    is_awaiting_confirmation,
    save_memory,
    set_awaiting_confirmation,
)
from job_parser import extract_fields_from_text
from job_validator import validate_job
from memory import ConversationMemory
from utils import format_job_summary, is_confirmation, is_denial
from website_connector import get_connector

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Groq client — lazy singleton
# ---------------------------------------------------------------------------

_client: Optional[Groq] = None


def _get_client() -> Groq:
    global _client  # noqa: PLW0603
    if _client is None:
        if not config.GROQ_API_KEY:
            raise ValueError(
                "GROQ_API_KEY is not set. "
                "Please add it to your .env file or Streamlit secrets."
            )
        _client = Groq(api_key=config.GROQ_API_KEY)
    return _client


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def process_message(user_text: str) -> Generator[str, None, None]:
    """
    Process a recruiter's message and stream the agent's reply.

    This is a generator — yield each text chunk as it arrives from the
    Groq streaming API.  The caller (app.py) renders them in real time.

    Side effects:
    - Updates ConversationMemory in session_state.
    - Appends assistant reply to chat history.
    - Triggers job submission when confirmed.
    """
    memory = get_memory()

    # ------------------------------------------------------------------
    # 1. Handle confirmation flow first (no extraction needed)
    # ------------------------------------------------------------------
    if is_awaiting_confirmation():
        yield from _handle_confirmation(user_text, memory)
        return

    # ------------------------------------------------------------------
    # SAFETY NET: if memory is already complete and the user sounds
    # affirmative, they may have confirmed on a previous turn where
    # awaiting_confirmation was lost (e.g. Streamlit session reset).
    # Re-enter the confirmation path immediately.
    # ------------------------------------------------------------------
    if memory.is_complete() and not memory.submitted and is_confirmation(user_text):
        set_awaiting_confirmation(True)
        yield from _handle_confirmation(user_text, memory)
        return

    # ------------------------------------------------------------------
    # 2. Extract job fields — pass the full conversation so the LLM can
    #    see values stated in earlier turns, not just the latest message.
    # ------------------------------------------------------------------
    client = _get_client()
    try:
        extracted = extract_fields_from_text(
            user_text,
            client=client,
            conversation_history=get_history_for_llm(),
        )
        memory.update_slots(extracted)
        save_memory(memory)
    except Exception as exc:  # noqa: BLE001
        logger.error("Field extraction error: %s", exc)
        save_memory(memory)

    # ------------------------------------------------------------------
    # 3. Auto-fill job_description if the LLM offered a generic one
    #    ("use generic", "use standard", "generate one", etc.) — the LLM
    #    says it but never writes it into slots.  Fill a sensible default
    #    so memory.is_complete() can become True.
    # ------------------------------------------------------------------
    _autofill_from_user_intent(user_text, memory)
    save_memory(memory)

    # ------------------------------------------------------------------
    # 4. Check if all required fields are now complete
    # ------------------------------------------------------------------
    if memory.is_complete():
        yield from _present_summary(memory)
        return

    # ------------------------------------------------------------------
    # 5. Continue the conversation — ask for missing fields
    # ------------------------------------------------------------------
    yield from _continue_conversation(user_text, memory, client)


# ---------------------------------------------------------------------------
# Auto-fill helper
# ---------------------------------------------------------------------------

# Phrases that mean "use a generic / standard description"
_GENERIC_DESC_RE = re.compile(
    r"\b(use generic|use standard|generic|standard|generate one|auto.?fill|"
    r"make (one|it) up|you (can )?decide|just use|any description|"
    r"no description|skip|doesn.?t matter)\b",
    re.IGNORECASE,
)


def _autofill_from_user_intent(user_text: str, memory: ConversationMemory) -> None:
    """
    If the recruiter says 'use generic' (or similar) for job_description,
    synthesise a placeholder so memory.is_complete() can become True.
    The LLM naturally offers to do this but never writes into the slots —
    this function closes that gap.
    """
    if memory.slots.get("job_description"):
        return  # already filled

    if _GENERIC_DESC_RE.search(user_text):
        title   = memory.slots.get("job_title")   or "this role"
        company = memory.slots.get("company_name") or "the company"
        emp     = memory.slots.get("employment_type") or "full-time"
        exp     = memory.slots.get("experience_required") or ""
        skills  = memory.slots.get("required_skills") or ""

        desc_parts = [f"We are looking for a talented professional to join {company} as {title}."]
        if exp:
            desc_parts.append(f"The ideal candidate brings {exp} of relevant experience.")
        if skills:
            desc_parts.append(f"Key skills include: {skills}.")
        desc_parts.append(
            f"This is a {emp} position offering growth, learning, and impactful work."
        )
        memory.slots["job_description"] = " ".join(desc_parts)
        logger.info("Auto-filled job_description from generic intent.")


# ---------------------------------------------------------------------------
# Conversation stages
# ---------------------------------------------------------------------------


def _continue_conversation(
    user_text: str,
    memory: ConversationMemory,
    client: Groq,
) -> Generator[str, None, None]:
    """Generate the next assistant message asking for still-missing details."""
    missing = memory.missing_required()
    collected = memory.collected_fields()

    # Build a context block so the LLM always knows exactly what's filled
    ctx_lines: list[str] = ["=== CURRENT SLOT STATE ==="]

    ctx_lines.append("COLLECTED:")
    if collected:
        for key, val in collected.items():
            label = config.FIELD_BY_KEY[key].label
            ctx_lines.append(f"  ✅ {label}: {val}")
    else:
        ctx_lines.append("  (nothing yet)")

    ctx_lines.append("STILL NEEDED (required):")
    for fd in missing:
        ctx_lines.append(f"  ❌ {fd.label} — {fd.description}")

    opt_missing = memory.missing_optional()
    if opt_missing:
        ctx_lines.append("OPTIONAL (not yet collected):")
        for fd in opt_missing:
            ctx_lines.append(f"  ⬜ {fd.label}")

    ctx_lines.append("=== END STATE ===")
    context_block = "\n".join(ctx_lines)

    messages = [
        {"role": "system", "content": config.SYSTEM_PROMPT},
        {
            "role": "system",
            "content": (
                f"{context_block}\n\n"
                "INSTRUCTION: Ask for the top 1-2 missing required fields only. "
                "Do NOT repeat anything already collected. "
                "Be natural and conversational."
            ),
        },
        *get_history_for_llm(),
    ]

    yield from _stream_llm(client, messages)


def _present_summary(memory: ConversationMemory) -> Generator[str, None, None]:
    """All required fields complete — validate, show summary, await confirmation."""
    result = validate_job(memory.slots)

    if not result.is_valid:
        warning_text = (
            "⚠️ I found some issues before I can submit:\n\n"
            + result.summary()
            + "\n\nPlease correct the above and I'll update the posting."
        )
        add_message("assistant", warning_text)
        yield warning_text
        return

    summary = format_job_summary(memory.slots)

    if result.warnings:
        summary += "\n\n⚠️ **Notes:**\n" + "\n".join(
            f"- {w}" for w in result.warnings
        )

    add_message("assistant", summary)
    set_awaiting_confirmation(True)
    yield summary


def _handle_confirmation(
    user_text: str,
    memory: ConversationMemory,
) -> Generator[str, None, None]:
    """The recruiter has seen the summary — handle yes / no / edit."""
    if is_confirmation(user_text):
        set_awaiting_confirmation(False)
        yield from _submit_job(memory)

    elif is_denial(user_text):
        set_awaiting_confirmation(False)
        reply = (
            "No problem! Please tell me what you'd like to change "
            "and I'll update the posting accordingly."
        )
        add_message("assistant", reply)
        yield reply

    else:
        # Ambiguous response — ask again clearly
        reply = (
            "Just to confirm — shall I **submit** this job posting now? "
            "Reply **yes** to go ahead, or tell me what you'd like to edit."
        )
        add_message("assistant", reply)
        yield reply


def _submit_job(memory: ConversationMemory) -> Generator[str, None, None]:
    """Call the website connector and yield exactly one final message."""
    import os
    from dotenv import load_dotenv
    # Reload .env so the connector always gets the latest token/mode
    load_dotenv(override=True)

    connector = get_connector()
    slots = memory.as_job_payload()

    logger.info(
        "Submit called | mode=%s | token_set=%s | job=%s",
        os.getenv("CONNECTOR_MODE", "?"),
        bool(os.getenv("GITHUB_TOKEN", "")),
        slots.get("job_title", "?"),
    )

    result = connector.submit_job(slots)
    logger.info(
        "Submit result: success=%s portal_url=%s commit_url=%s",
        result.success, result.portal_url, result.commit_url,
    )

    if result.success:
        title   = slots.get("job_title", "the role")
        company = slots.get("company_name", "the company")
        portal  = result.portal_url or config.WEBSITE_BASE_URL

        # Guarantee a valid URL — never display "None"
        if not portal or portal == "None":
            portal = config.WEBSITE_BASE_URL

        commit_line = (
            f"\n\n📝 [View GitHub commit →]({result.commit_url})"
            if result.commit_url else ""
        )

        success_msg = (
            f"🎉 **Job posted successfully!**\n\n"
            f"**{title}** at **{company}** is now live on TalentForge.\n\n"
            f"---\n\n"
            f"**🔗 [Open TalentForge portal →]({portal})**"
            f"{commit_line}\n\n"
            f"---\n\n"
            f"_Reload the portal page if the listing isn't visible yet. "
            f"Would you like to post another job?_"
        )
        memory.submitted = True
        save_memory(memory)
        add_message("assistant", success_msg)
        yield success_msg

    else:
        memory.submission_error = result.message
        save_memory(memory)
        error_msg = (
            "❌ **Submission failed.**\n\n"
            f"**Error:** {result.message}\n\n"
            "Please check the details and type **submit** to try again."
        )
        add_message("assistant", error_msg)
        yield error_msg


# ---------------------------------------------------------------------------
# Groq streaming helper  (with automatic model fallback on rate-limit)
# ---------------------------------------------------------------------------


def _stream_llm(
    client: Groq,
    messages: list[dict],
) -> Generator[str, None, None]:
    """
    Stream a Groq chat completion and yield text chunks.

    On HTTP 429 (rate-limit) automatically retries with the next model in
    config.GROQ_FALLBACK_MODELS so the conversation never hard-crashes.
    Accumulates the full reply and appends it to chat history after streaming.
    """
    # Build the candidate list: primary first, then unique fallbacks
    primary = config.GROQ_MODEL
    candidates: list[str] = [primary] + [
        m for m in config.GROQ_FALLBACK_MODELS if m != primary
    ]

    full_reply = ""
    last_exc: Exception | None = None

    for model in candidates:
        full_reply = ""
        try:
            if model != primary:
                logger.warning("Rate-limited on %s — retrying with %s", primary, model)

            stream = client.chat.completions.create(
                model=model,
                temperature=config.GROQ_TEMPERATURE,
                max_tokens=config.GROQ_MAX_TOKENS,
                messages=messages,  # type: ignore[arg-type]
                stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content or ""
                full_reply += delta
                yield delta

            # Successful — stop trying fallbacks
            if full_reply:
                add_message("assistant", full_reply)
            return

        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            exc_str = str(exc)
            is_rate_limit = (
                "429" in exc_str
                or "rate_limit" in exc_str.lower()
                or "rate limit" in exc_str.lower()
                or "RateLimitError" in type(exc).__name__
            )
            if is_rate_limit:
                logger.warning("Rate limit hit on model %s: %s", model, exc)
                continue   # try next fallback
            # Non-rate-limit error — don't retry
            logger.error("Groq streaming error on %s: %s", model, exc, exc_info=True)
            break

    # All models exhausted or non-retriable error
    exc_str = str(last_exc) if last_exc else "Unknown error"
    is_rate_limit = last_exc and (
        "429" in exc_str
        or "rate_limit" in exc_str.lower()
        or "rate limit" in exc_str.lower()
    )

    if is_rate_limit:
        error = (
            "⚠️ **Daily token limit reached** on all available models.\n\n"
            "The free Groq tier has a 100 000 token/day limit. "
            "Please wait a few minutes and try again, or "
            "[upgrade your Groq plan](https://console.groq.com/settings/billing) "
            "to get more tokens."
        )
    else:
        error = (
            f"⚠️ **AI service error.** Please try again in a moment.\n\n"
            f"_(Details: `{type(last_exc).__name__}`)_"
        )

    logger.error("All model fallbacks exhausted. Last error: %s", last_exc)
    add_message("assistant", error)
    yield error
