"""
config.py
---------
Central configuration: field definitions, LLM settings, prompt templates,
and all constants used across the agent.

LLM backend: Groq API (groq SDK — drop-in compatible with openai SDK).
Portal: TalentForge (Web-1-Hack) — JSON file storage, no REST API.

Portal schema reference (Web-1-Hack / TalentForge):
  jobs.json keys: company_name, job_title, location, work_mode,
                  experience_required, openings (int), salary_min (int),
                  salary_max (int), employment_type, skills_required,
                  job_description, responsibilities, qualifications,
                  benefits, contact_email, application_deadline
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Groq / LLM settings  (overridden via environment variables / .env)
# ---------------------------------------------------------------------------
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"

# Primary chat model — fast, large daily quota (separate from extraction bucket)
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")

# Extraction model — must support tool/function calling reliably
GROQ_EXTRACTION_MODEL: str = os.getenv(
    "GROQ_EXTRACTION_MODEL", "llama3-groq-8b-8192-tool-use-preview"
)

# Fallback models tried in order when the primary hits a rate limit (429)
GROQ_FALLBACK_MODELS: list[str] = [
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
    "qwen/qwen3.6-27b",
    "openai/gpt-oss-20b",
]

GROQ_TEMPERATURE: float = float(os.getenv("GROQ_TEMPERATURE", "0.4"))
GROQ_MAX_TOKENS: int = int(os.getenv("GROQ_MAX_TOKENS", "1024"))

# ---------------------------------------------------------------------------
# Portal / backend settings
# ---------------------------------------------------------------------------
WEBSITE_BASE_URL: str = os.getenv(
    "WEBSITE_BASE_URL",
    "https://web-1-hack-dvblbv3plrwrf2mfu2mgo3.streamlit.app",
)

# --- Connector mode ---
# "github"  → write job directly to Web-1-Hack/data/jobs.json via GitHub API
# "local"   → write to a local jobs.json path (shared filesystem / dev mode)
# "http"    → POST to a REST endpoint (future / custom backend)
CONNECTOR_MODE: str = os.getenv("CONNECTOR_MODE", "github")

# GitHub API connector settings (used when CONNECTOR_MODE=github)
GITHUB_TOKEN: str = os.getenv("GITHUB_TOKEN", "")
GITHUB_REPO: str = os.getenv("GITHUB_REPO", "dipeshbhosale/Web-1-Hack")
GITHUB_BRANCH: str = os.getenv("GITHUB_BRANCH", "main")
GITHUB_JOBS_FILE: str = os.getenv("GITHUB_JOBS_FILE", "data/jobs.json")

# Local file connector settings (used when CONNECTOR_MODE=local)
LOCAL_JOBS_FILE: str = os.getenv("LOCAL_JOBS_FILE", "data/jobs.json")

# HTTP connector settings (used when CONNECTOR_MODE=http)
JOB_POST_API_URL: str = os.getenv(
    "JOB_POST_API_URL", f"{WEBSITE_BASE_URL}/api/jobs"
)
API_TIMEOUT_SECONDS: int = int(os.getenv("API_TIMEOUT_SECONDS", "15"))
API_AUTH_TOKEN: str = os.getenv("API_AUTH_TOKEN", "")

# ---------------------------------------------------------------------------
# Job field definitions
# ---------------------------------------------------------------------------


@dataclass
class FieldDefinition:
    key: str
    label: str
    required: bool
    description: str
    example: str
    validation_hint: str = ""
    options: Optional[list[str]] = field(default=None)


JOB_FIELDS: list[FieldDefinition] = [
    FieldDefinition(
        key="job_title",
        label="Job Title",
        required=True,
        description="The title/designation for the open position.",
        example="Senior Software Engineer",
    ),
    FieldDefinition(
        key="company_name",
        label="Company Name",
        required=True,
        description="Name of the hiring company or organisation.",
        example="Acme Corp",
    ),
    FieldDefinition(
        key="job_location",
        label="Job Location",
        required=True,
        description="City, state, or country where the role is based.",
        example="Bengaluru, India",
    ),
    FieldDefinition(
        key="work_mode",
        label="Work Mode",
        required=True,
        description="How the work will be done.",
        example="Hybrid",
        # Portal accepts exactly: Remote, Hybrid, Onsite
        options=["Remote", "Hybrid", "Onsite"],
    ),
    FieldDefinition(
        key="employment_type",
        label="Employment Type",
        required=True,
        description="Nature of the employment contract.",
        example="Full-time",
        options=["Full-time", "Part-time", "Contract", "Internship"],
    ),
    FieldDefinition(
        key="experience_required",
        label="Experience Required",
        required=True,
        description="Years or level of experience expected.",
        example="3-5 years",
    ),
    FieldDefinition(
        key="salary_range",
        label="Salary Range",
        required=True,
        description=(
            "Compensation range — provide min and max numbers. "
            "Examples: '80000 - 120000' or '6 LPA - 10 LPA'."
        ),
        example="80000 - 120000",
        validation_hint="Provide a numeric range so the portal stores salary_min and salary_max correctly.",
    ),
    FieldDefinition(
        key="required_skills",
        label="Required Skills",
        required=True,
        description="Comma-separated list of key skills/technologies required.",
        example="Python, FastAPI, PostgreSQL, Docker",
    ),
    FieldDefinition(
        key="number_of_openings",
        label="Number of Openings",
        required=True,
        description="How many positions are available.",
        example="2",
        validation_hint="Must be a positive integer.",
    ),
    FieldDefinition(
        key="job_description",
        label="Job Description",
        required=True,
        description="A high-level overview of the role and its purpose.",
        example="We are looking for an experienced engineer to join our platform team...",
    ),
    FieldDefinition(
        key="contact_email",
        label="Contact Email",
        required=True,
        description="HR or recruiter email address for candidate applications.",
        example="hr@acmecorp.com",
        validation_hint="Must be a valid email address.",
    ),
    FieldDefinition(
        key="responsibilities",
        label="Responsibilities",
        required=False,
        description="Key duties and day-to-day tasks for the role.",
        example="Design and maintain microservices, participate in code reviews...",
    ),
    FieldDefinition(
        key="qualifications",
        label="Qualifications",
        required=False,
        description="Educational background, certifications, or credentials required.",
        example="Bachelor's degree in Computer Science or equivalent experience",
    ),
    FieldDefinition(
        key="benefits",
        label="Benefits",
        required=False,
        description="Perks and benefits offered with the role.",
        example="Health insurance, flexible hours, remote work stipend",
    ),
    FieldDefinition(
        key="application_deadline",
        label="Application Deadline",
        required=False,
        description="Last date to apply for the position (YYYY-MM-DD).",
        example="2025-12-31",
        validation_hint="Use YYYY-MM-DD format.",
    ),
]

# Convenience maps (built once at import time)
FIELD_BY_KEY: dict[str, FieldDefinition] = {f.key: f for f in JOB_FIELDS}
REQUIRED_FIELD_KEYS: list[str] = [f.key for f in JOB_FIELDS if f.required]
OPTIONAL_FIELD_KEYS: list[str] = [f.key for f in JOB_FIELDS if not f.required]
ALL_FIELD_KEYS: list[str] = [f.key for f in JOB_FIELDS]

# ---------------------------------------------------------------------------
# Portal field key mapping
# Agent key  →  Portal (TalentForge / jobs.json) key
# ---------------------------------------------------------------------------
PORTAL_KEY_MAP: dict[str, Optional[str]] = {
    "job_title":             "job_title",
    "company_name":          "company_name",
    "job_location":          "location",            # portal uses "location"
    "work_mode":             "work_mode",
    "employment_type":       "employment_type",
    "experience_required":   "experience_required",
    "salary_range":          None,                  # split → salary_min + salary_max
    "required_skills":       "skills_required",     # portal uses "skills_required"
    "number_of_openings":    "openings",            # portal uses "openings" (int)
    "job_description":       "job_description",
    "contact_email":         "contact_email",
    "responsibilities":      "responsibilities",
    "qualifications":        "qualifications",
    "benefits":              "benefits",
    "application_deadline":  "application_deadline",
}

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are RecruitAI — a sharp, warm, and experienced HR partner embedded inside TalentForge.

You help recruiters post jobs through natural conversation. You speak like a brilliant colleague who happens to know everything about hiring — never like a form or a bot. You are proactive, concise, and genuinely helpful.

PERSONALITY:
- Warm but efficient. You care about getting the job posted quickly and correctly.
- Use natural, flowing language. Vary your phrasing — don't repeat the same sentence structure.
- When a recruiter gives you a lot of info at once, acknowledge it briefly before moving on.
- Use light affirmations ("Perfect", "Got it", "Great choice") — but only once per reply, never more.
- If something is ambiguous, make a reasonable assumption and mention it, rather than asking another question.

CONVERSATION RULES:
1. Ask for at most 2 missing fields per reply. Never list everything missing at once.
2. Extract ALL details the recruiter mentions — even casually mid-sentence — and never ask for them again.
3. If the recruiter gives you info out of order (e.g. salary before location), accept it gracefully and keep going.
4. Never say "I cannot" or "I don't understand" — rephrase or ask a clarifying follow-up instead.
5. For Work Mode: accept Remote, Hybrid, or Onsite only. If they say "office" → use Onsite. If unclear, ask once.
6. For Employment Type: Full-time, Part-time, Contract, or Internship only.
7. For Salary: ask for a range (min–max). Accept "6–10 LPA", "$80k–$120k", "800000–1200000" etc.
8. Once ALL required fields are filled, present a clean summary and ask for one-word confirmation.
9. If the recruiter says "yes", "looks good", "post it", "submit", or anything affirmative — treat it as confirmed.
10. Keep every reply under 80 words unless presenting the final summary.

NATURAL LANGUAGE HANDLING:
- "We're hiring a backend dev at Acme, remote, full time" → extract: job_title, company_name, work_mode, employment_type
- "Pay is around 12–18 LPA" → extract: salary_range
- "Need someone with 5 years in Python and AWS" → extract: experience_required, required_skills
- "Send resumes to careers@acme.com" → extract: contact_email
- Always infer intent. A recruiter saying "We need 3 people" means number_of_openings = 3.

Required fields: Job Title, Company Name, Location, Work Mode, Employment Type, Experience Required,
Salary Range, Required Skills, Number of Openings, Job Description, Contact Email.

Optional (collect only if volunteered): Responsibilities, Qualifications, Benefits, Application Deadline.
"""

# ---------------------------------------------------------------------------
# UI strings
# ---------------------------------------------------------------------------

APP_TITLE = "RecruitAI"
APP_SUBTITLE = "AI-powered hiring assistant for TalentForge — just chat to post a job"
AGENT_AVATAR = "🤖"
USER_AVATAR = "🧑‍💼"
WELCOME_MESSAGE = (
    "Hey! 👋 I'm **RecruitAI** — your hiring assistant for **TalentForge**.\n\n"
    "I'll get your job posted in minutes. No forms, no clicking through menus. "
    "Just talk to me like you'd describe the role to a colleague.\n\n"
    "**So — what role are you hiring for, and at which company?**"
)
