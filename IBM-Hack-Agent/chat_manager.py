"""
chat_manager.py
---------------
Manages the Streamlit session_state for:
  - chat history (list of {"role": str, "content": str} dicts)
  - conversation memory (ConversationMemory instance)
  - UI flags (e.g. awaiting confirmation, job submitted)

All public methods interact exclusively through st.session_state, so the
state persists across Streamlit re-runs without any external store.
"""

from __future__ import annotations

from typing import Literal

import streamlit as st

from config import WELCOME_MESSAGE
from memory import ConversationMemory

# Session-state key names — centralised to avoid typos
_CHAT_HISTORY_KEY = "chat_history"
_MEMORY_KEY = "memory"
_AWAITING_CONFIRMATION_KEY = "awaiting_confirmation"
_SESSION_INITIALISED_KEY = "_session_initialised"

Role = Literal["user", "assistant", "system"]


# ---------------------------------------------------------------------------
# Initialisation
# ---------------------------------------------------------------------------


def init_session() -> None:
    """Initialise all session-state keys on the very first run."""
    if st.session_state.get(_SESSION_INITIALISED_KEY):
        return

    st.session_state[_CHAT_HISTORY_KEY] = []
    st.session_state[_MEMORY_KEY] = ConversationMemory().to_dict()
    st.session_state[_AWAITING_CONFIRMATION_KEY] = False
    st.session_state[_SESSION_INITIALISED_KEY] = True

    # Add the greeting message from the assistant
    add_message("assistant", WELCOME_MESSAGE)


# ---------------------------------------------------------------------------
# Chat history helpers
# ---------------------------------------------------------------------------


def add_message(role: Role, content: str) -> None:
    """Append a message to the chat history."""
    st.session_state[_CHAT_HISTORY_KEY].append({"role": role, "content": content})


def get_history() -> list[dict]:
    """Return the full chat history list."""
    return st.session_state.get(_CHAT_HISTORY_KEY, [])


def get_history_for_llm() -> list[dict]:
    """
    Return chat history in the format expected by the OpenAI messages API.
    Filters out any 'system' role entries — those are injected separately.
    """
    return [
        {"role": msg["role"], "content": msg["content"]}
        for msg in get_history()
        if msg["role"] in ("user", "assistant")
    ]


def clear_history() -> None:
    """Clear chat history and reset memory (start a new conversation)."""
    st.session_state[_CHAT_HISTORY_KEY] = []
    st.session_state[_MEMORY_KEY] = ConversationMemory().to_dict()
    st.session_state[_AWAITING_CONFIRMATION_KEY] = False
    add_message("assistant", WELCOME_MESSAGE)


# ---------------------------------------------------------------------------
# Memory helpers
# ---------------------------------------------------------------------------


def get_memory() -> ConversationMemory:
    """Deserialise and return the ConversationMemory from session_state."""
    raw = st.session_state.get(_MEMORY_KEY)
    if raw is None:
        mem = ConversationMemory()
        save_memory(mem)
        return mem
    return ConversationMemory.from_dict(raw)


def save_memory(memory: ConversationMemory) -> None:
    """Serialise and persist the ConversationMemory to session_state."""
    st.session_state[_MEMORY_KEY] = memory.to_dict()


# ---------------------------------------------------------------------------
# Confirmation flag helpers
# ---------------------------------------------------------------------------


def set_awaiting_confirmation(value: bool) -> None:
    st.session_state[_AWAITING_CONFIRMATION_KEY] = value


def is_awaiting_confirmation() -> bool:
    return bool(st.session_state.get(_AWAITING_CONFIRMATION_KEY, False))
