"""
utils.py
--------
Shared utility functions used across the agent modules.
Kept small — only pure helpers with no Streamlit or OpenAI dependencies.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from config import FIELD_BY_KEY, JOB_FIELDS


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def format_job_summary(slots: dict[str, Any]) -> str:
    """
    Render a Markdown-formatted summary of the collected job details.

    Only fields that have been collected (non-None) are included.
    Fields are listed in definition order (required first, then optional).
    """
    lines: list[str] = [
        "## 📋 Job Posting Summary\n",
        "Please review the details below before I submit the listing:\n",
    ]

    for fd in JOB_FIELDS:
        val = slots.get(fd.key)
        if val is None:
            continue
        label = fd.label
        badge = "" if fd.required else " *(optional)*"
        lines.append(f"**{label}**{badge}: {val}")

    lines.append(
        "\n---\n"
        "Does everything look correct? "
        "Reply **yes** to post the job, or tell me what you'd like to change."
    )
    return "\n".join(lines)


def format_missing_fields_prompt(missing_labels: list[str]) -> str:
    """Return a short, natural sentence listing the still-missing fields."""
    if not missing_labels:
        return ""
    if len(missing_labels) == 1:
        return f"I still need the **{missing_labels[0]}** to complete the posting."
    elif len(missing_labels) == 2:
        return (
            f"I still need the **{missing_labels[0]}** and "
            f"**{missing_labels[1]}** to complete the posting."
        )
    else:
        items = ", ".join(f"**{l}**" for l in missing_labels[:-1])
        return f"I still need a few more details: {items}, and **{missing_labels[-1]}**."


# ---------------------------------------------------------------------------
# Salary parsing helpers
# ---------------------------------------------------------------------------

# Matches "NUMBER[unit] - NUMBER[unit]" in various formats.
# Group 1 = min digits, Group 2 = min unit, Group 3 = max digits, Group 4 = max unit
_SALARY_RANGE_RE = re.compile(
    r"(?:[$₹£€]\s*)?(\d[\d,\.]*)\s*(lpa|l|k)?"
    r"\s*(?:to|[-–])\s*"
    r"(?:[$₹£€]\s*)?(\d[\d,\.]*)\s*(lpa|l|k)?",
    re.IGNORECASE,
)

# Single-value match: "NUMBER[unit]"
_SALARY_SINGLE_RE = re.compile(
    r"(?:[$₹£€]\s*)?(\d[\d,\.]*)\s*(lpa|l|k)?",
    re.IGNORECASE,
)


def parse_salary_range(raw: str) -> tuple[int, int]:
    """
    Parse a salary range string into (salary_min, salary_max) integers.

    Handles:
      - "80000 - 100000"
      - "80000-100000"
      - "₹80,000 - ₹1,00,000"
      - "6 LPA - 10 LPA"  → 600000 - 1000000
      - "6L - 10L"        → 600000 - 1000000
      - "$80k - $120k"    → 80000 - 120000

    Returns (0, 0) if parsing fails.
    """
    text = raw.strip()
    m = _SALARY_RANGE_RE.search(text)
    if m:
        min_digits, min_unit, max_digits, max_unit = m.groups()
        # Use max_unit if min_unit is absent (e.g. "6 - 10 LPA")
        unit = (min_unit or max_unit or "").lower()
        sal_min = _apply_unit(min_digits, unit)
        sal_max = _apply_unit(max_digits, unit)
        return (sal_min, sal_max)

    # Single value fallback
    s = _SALARY_SINGLE_RE.search(text)
    if s:
        digits, unit = s.groups()
        return (_apply_unit(digits, (unit or "").lower()), 0)

    return (0, 0)


def _apply_unit(digits: str, unit: str) -> int:
    """Convert a digit string + unit suffix to an integer."""
    clean = digits.replace(",", "").strip()
    # Remove trailing decimal noise
    if "." in clean:
        clean = clean.split(".")[0]
    try:
        val = int(clean)
    except ValueError:
        return 0
    if unit in ("lpa",):
        return val * 100_000
    if unit == "l":
        return val * 100_000
    if unit == "k":
        return val * 1_000
    return val


# ---------------------------------------------------------------------------
# Date / string helpers
# ---------------------------------------------------------------------------


def normalise_date(value: str) -> str:
    """
    Attempt to convert common date formats to YYYY-MM-DD.
    Returns the original string unchanged if parsing fails.
    """
    formats = [
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d-%m-%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d %B %Y",
        "%d %b %Y",
    ]
    clean = value.strip()
    for fmt in formats:
        try:
            return datetime.strptime(clean, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return value  # fallback: return as-is


def slugify(text: str) -> str:
    """Convert a string to a URL-friendly slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    text = re.sub(r"^-+|-+$", "", text)
    return text


def truncate(text: str, max_chars: int = 120) -> str:
    """Truncate *text* to *max_chars*, appending '…' if needed."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1] + "…"


# ---------------------------------------------------------------------------
# Confirmation detection
# ---------------------------------------------------------------------------

_CONFIRM_PATTERNS = re.compile(
    r"\b(yes|yeah|yep|yup|sure|ok|okay|correct|confirm|confirmed|"
    r"looks good|look(s)? (good|right|fine|correct)|go ahead|go for it|"
    r"submit|post it|post the job|post now|do it|send it|publish|"
    r"that'?s? (right|correct|good|fine)|approve[sd]?|proceed|"
    r"all good|perfect|great|sounds good|let'?s? (go|do it))\b",
    re.IGNORECASE,
)

_DENY_PATTERNS = re.compile(
    r"\b(no|nope|wait|hold on|change|update|wrong|incorrect|fix|edit|"
    r"actually|modify|revise|not (right|correct)|cancel)\b",
    re.IGNORECASE,
)


def is_confirmation(text: str) -> bool:
    """Return True if *text* looks like an affirmative confirmation."""
    clean = text.strip().lower()
    # Single-word affirmatives always confirm regardless of other content
    if clean in {"yes", "yeah", "yep", "yup", "ok", "okay", "sure",
                 "confirm", "confirmed", "correct", "submit", "proceed",
                 "do it", "post it", "go ahead", "go for it", "sounds good",
                 "looks good", "approved", "approve", "publish", "send it"}:
        return True
    return bool(_CONFIRM_PATTERNS.search(text)) and not bool(
        _DENY_PATTERNS.search(text)
    )


def is_denial(text: str) -> bool:
    """Return True if *text* looks like a rejection / correction request."""
    return bool(_DENY_PATTERNS.search(text))
