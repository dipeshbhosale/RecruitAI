"""
memory.py
---------
Manages the conversation memory — a typed slot-filling structure that tracks
which job fields have been collected and their current values.

All state is stored in (and hydrated from) Streamlit session_state so it
survives re-runs without any external storage.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional

from config import ALL_FIELD_KEYS, FIELD_BY_KEY, REQUIRED_FIELD_KEYS, FieldDefinition


class ConversationMemory:
    """
    Tracks collected job-field slots and conversation metadata.

    Attributes
    ----------
    slots : dict[str, Any]
        Maps field key → collected value (or None if not yet collected).
    confirmed : bool
        True once the recruiter has approved the final summary.
    submitted : bool
        True once the job has been successfully posted to the website.
    submission_error : Optional[str]
        Contains the error message if submission failed.
    """

    def __init__(self) -> None:
        self.slots: dict[str, Any] = {key: None for key in ALL_FIELD_KEYS}
        self.confirmed: bool = False
        self.submitted: bool = False
        self.submission_error: Optional[str] = None

    # ------------------------------------------------------------------
    # Slot management
    # ------------------------------------------------------------------

    def update_slots(self, updates: dict[str, Any]) -> None:
        """Merge extracted field values into the slot store.

        Only keys that exist in ALL_FIELD_KEYS and have non-None/non-empty
        values are accepted.
        """
        for key, value in updates.items():
            if key not in self.slots:
                continue
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            self.slots[key] = value

    def get(self, key: str) -> Any:
        return self.slots.get(key)

    def set(self, key: str, value: Any) -> None:
        if key in self.slots:
            self.slots[key] = value

    def clear_slot(self, key: str) -> None:
        if key in self.slots:
            self.slots[key] = None

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def missing_required(self) -> list[FieldDefinition]:
        """Return FieldDefinition objects for required fields not yet collected."""
        return [
            FIELD_BY_KEY[key]
            for key in REQUIRED_FIELD_KEYS
            if self.slots.get(key) is None
        ]

    def missing_optional(self) -> list[FieldDefinition]:
        """Return FieldDefinition objects for optional fields not yet collected."""
        from config import OPTIONAL_FIELD_KEYS

        return [
            FIELD_BY_KEY[key]
            for key in OPTIONAL_FIELD_KEYS
            if self.slots.get(key) is None
        ]

    def is_complete(self) -> bool:
        """True when all required fields are collected."""
        return len(self.missing_required()) == 0

    def collected_fields(self) -> dict[str, Any]:
        """Return only the fields that have been collected (non-None)."""
        return {k: v for k, v in self.slots.items() if v is not None}

    def as_job_payload(self) -> dict[str, Any]:
        """
        Return a clean dict ready to POST to the job portal API.
        Keys with None values are omitted.
        """
        return {k: v for k, v in self.slots.items() if v is not None}

    # ------------------------------------------------------------------
    # Serialisation helpers (for Streamlit session_state round-trips)
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "slots": deepcopy(self.slots),
            "confirmed": self.confirmed,
            "submitted": self.submitted,
            "submission_error": self.submission_error,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ConversationMemory":
        obj = cls()
        obj.slots = data.get("slots", {key: None for key in ALL_FIELD_KEYS})
        obj.confirmed = data.get("confirmed", False)
        obj.submitted = data.get("submitted", False)
        obj.submission_error = data.get("submission_error", None)
        return obj

    def __repr__(self) -> str:  # pragma: no cover
        filled = sum(1 for v in self.slots.values() if v is not None)
        total = len(self.slots)
        return f"<ConversationMemory filled={filled}/{total} confirmed={self.confirmed}>"
