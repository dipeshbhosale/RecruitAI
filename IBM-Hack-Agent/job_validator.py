"""
job_validator.py
----------------
Validates a collected job payload for completeness and basic correctness
before it is submitted to the website.

Validation is intentionally lightweight — the goal is to catch obvious
problems (missing required fields, invalid date format, non-positive openings
count) without turning this into a full-blown schema validator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from config import FIELD_BY_KEY, REQUIRED_FIELD_KEYS


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)
        self.is_valid = False

    def add_warning(self, msg: str) -> None:
        self.warnings.append(msg)

    def summary(self) -> str:
        lines: list[str] = []
        if self.errors:
            lines.append("**Validation Errors:**")
            lines.extend(f"- {e}" for e in self.errors)
        if self.warnings:
            lines.append("**Warnings:**")
            lines.extend(f"- {w}" for w in self.warnings)
        return "\n".join(lines) if lines else "All checks passed."


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_job(slots: dict[str, Any]) -> ValidationResult:
    """
    Validate the collected job data.

    Parameters
    ----------
    slots:
        Dictionary of field_key → value (None for uncollected fields).

    Returns
    -------
    ValidationResult
    """
    result = ValidationResult(is_valid=True)

    _check_required_fields(slots, result)
    _check_number_of_openings(slots, result)
    _check_work_mode(slots, result)
    _check_employment_type(slots, result)
    _check_application_deadline(slots, result)
    _check_contact_email(slots, result)
    _check_salary_range(slots, result)

    return result


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------


def _check_required_fields(slots: dict[str, Any], result: ValidationResult) -> None:
    for key in REQUIRED_FIELD_KEYS:
        val = slots.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            label = FIELD_BY_KEY[key].label
            result.add_error(f"'{label}' is required but has not been provided.")


def _check_number_of_openings(slots: dict[str, Any], result: ValidationResult) -> None:
    val = slots.get("number_of_openings")
    if val is None:
        return
    try:
        n = int(str(val).strip())
        if n <= 0:
            result.add_error("'Number of Openings' must be a positive integer.")
    except ValueError:
        result.add_error(
            f"'Number of Openings' must be a number, got: '{val}'."
        )


def _check_work_mode(slots: dict[str, Any], result: ValidationResult) -> None:
    val = slots.get("work_mode")
    if val is None:
        return
    allowed = FIELD_BY_KEY["work_mode"].options or []
    if allowed and val not in allowed:
        result.add_warning(
            f"Work mode '{val}' is not one of the standard options: "
            f"{', '.join(allowed)}."
        )


def _check_employment_type(slots: dict[str, Any], result: ValidationResult) -> None:
    val = slots.get("employment_type")
    if val is None:
        return
    allowed = FIELD_BY_KEY["employment_type"].options or []
    if allowed and val not in allowed:
        result.add_warning(
            f"Employment type '{val}' is not one of the standard options: "
            f"{', '.join(allowed)}."
        )


def _check_application_deadline(
    slots: dict[str, Any], result: ValidationResult
) -> None:
    val = slots.get("application_deadline")
    if val is None:
        return
    # Accept YYYY-MM-DD
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(val).strip()):
        result.add_warning(
            f"Application deadline '{val}' should be in YYYY-MM-DD format."
        )
        return
    try:
        deadline = datetime.strptime(str(val).strip(), "%Y-%m-%d").date()
        if deadline < datetime.today().date():
            result.add_warning(
                f"Application deadline '{val}' is in the past."
            )
    except ValueError:
        result.add_warning(f"Could not parse application deadline '{val}'.")


def _check_contact_email(slots: dict[str, Any], result: ValidationResult) -> None:
    val = slots.get("contact_email")
    if val is None:
        return
    email_re = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    if not email_re.match(str(val).strip()):
        result.add_error(
            f"Contact email '{val}' does not look like a valid email address."
        )


def _check_salary_range(slots: dict[str, Any], result: ValidationResult) -> None:
    """Warn if the salary range can't be parsed into numbers."""
    val = slots.get("salary_range")
    if val is None:
        return
    from utils import parse_salary_range  # lazy import to avoid circular
    sal_min, sal_max = parse_salary_range(str(val))
    if sal_min == 0 and sal_max == 0:
        result.add_warning(
            f"Could not parse salary range '{val}' into numbers. "
            "Provide a numeric range like '80000 - 120000' for best results."
        )
    elif sal_max > 0 and sal_min > sal_max:
        result.add_error(
            "Minimum salary cannot be greater than maximum salary."
        )
