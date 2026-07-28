"""
website_connector.py
--------------------
Submits a collected job payload to the TalentForge job portal (Web-1-Hack).

Since the portal is a pure Streamlit app with JSON file storage (no REST API),
this connector supports three modes controlled by the CONNECTOR_MODE env var:

  "github"  (default)
      Reads data/jobs.json from the Web-1-Hack GitHub repo, appends the new
      job, and commits the updated file back via the GitHub Contents API.
      Works from any host — no shared filesystem required.
      Requires: GITHUB_TOKEN, GITHUB_REPO, GITHUB_BRANCH, GITHUB_JOBS_FILE

  "local"
      Reads/writes a local jobs.json file directly.
      Use this when both apps share a filesystem (e.g. same machine / container).
      Requires: LOCAL_JOBS_FILE (path to data/jobs.json of the portal)

  "http"
      POSTs JSON to a REST endpoint.
      Use this if a future REST backend is added to the portal.
      Requires: JOB_POST_API_URL, API_AUTH_TOKEN (optional)
"""

from __future__ import annotations

import base64
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import requests

import config
from utils import parse_salary_range

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class SubmissionResult:
    success: bool
    job_id: Optional[str] = None
    message: str = ""
    portal_url: str = ""          # link to view the job on TalentForge
    commit_url: str = ""          # GitHub commit URL (github mode only)
    job_index: int = 0            # 1-based position in jobs.json
    status_code: Optional[int] = None
    raw_response: Optional[dict] = None


# ---------------------------------------------------------------------------
# Field mapping  (agent slots → TalentForge jobs.json schema)
# ---------------------------------------------------------------------------


def build_portal_payload(agent_slots: dict[str, Any]) -> dict[str, Any]:
    """
    Convert the agent's slot dict into the exact schema expected by
    the TalentForge jobs.json / render_post_job_form().

    TalentForge schema
    ------------------
    company_name        str
    job_title           str
    location            str   ← agent: job_location
    work_mode           str   Remote | Hybrid | Onsite
    experience_required str
    openings            int   ← agent: number_of_openings
    salary_min          int   ← parsed from agent: salary_range
    salary_max          int   ← parsed from agent: salary_range
    employment_type     str
    skills_required     str   ← agent: required_skills
    job_description     str
    responsibilities    str   (optional)
    qualifications      str   (optional)
    benefits            str   (optional)
    contact_email       str
    application_deadline str  YYYY-MM-DD (optional)
    """
    # Parse salary_range → salary_min, salary_max
    salary_raw = agent_slots.get("salary_range") or ""
    salary_min, salary_max = parse_salary_range(str(salary_raw)) if salary_raw else (0, 0)

    # Parse openings → int
    try:
        openings = int(str(agent_slots.get("number_of_openings") or 1).strip())
    except (ValueError, TypeError):
        openings = 1

    # Normalise work_mode (guard against "On-site" from older sessions)
    work_mode = str(agent_slots.get("work_mode") or "").strip()
    if work_mode.lower() in ("on-site", "on site", "office"):
        work_mode = "Onsite"

    payload: dict[str, Any] = {
        "company_name":       str(agent_slots.get("company_name") or "").strip(),
        "job_title":          str(agent_slots.get("job_title") or "").strip(),
        "location":           str(agent_slots.get("job_location") or "").strip(),
        "work_mode":          work_mode,
        "experience_required":str(agent_slots.get("experience_required") or "").strip(),
        "openings":           openings,
        "salary_min":         salary_min,
        "salary_max":         salary_max,
        "employment_type":    str(agent_slots.get("employment_type") or "").strip(),
        "skills_required":    str(agent_slots.get("required_skills") or "").strip(),
        "job_description":    str(agent_slots.get("job_description") or "").strip(),
        "responsibilities":   str(agent_slots.get("responsibilities") or "").strip(),
        "qualifications":     str(agent_slots.get("qualifications") or "").strip(),
        "benefits":           str(agent_slots.get("benefits") or "").strip(),
        "contact_email":      str(agent_slots.get("contact_email") or "").strip(),
        "application_deadline": str(agent_slots.get("application_deadline") or ""),
    }
    return payload


# ---------------------------------------------------------------------------
# GitHub connector
# ---------------------------------------------------------------------------


class GitHubConnector:
    """
    Appends a job to data/jobs.json in the Web-1-Hack GitHub repository
    using the GitHub Contents API.
    """

    _API_BASE = "https://api.github.com"

    def __init__(
        self,
        token: Optional[str] = None,
        repo: Optional[str] = None,
        branch: Optional[str] = None,
        file_path: Optional[str] = None,
    ) -> None:
        # Read from config at call time (not at class definition time)
        # so that .env values loaded after import are picked up correctly.
        self.token     = token     if token     is not None else os.getenv("GITHUB_TOKEN",     config.GITHUB_TOKEN)
        self.repo      = repo      if repo      is not None else os.getenv("GITHUB_REPO",      config.GITHUB_REPO)
        self.branch    = branch    if branch    is not None else os.getenv("GITHUB_BRANCH",    config.GITHUB_BRANCH)
        self.file_path = file_path if file_path is not None else os.getenv("GITHUB_JOBS_FILE", config.GITHUB_JOBS_FILE)

    def submit_job(self, agent_slots: dict[str, Any]) -> SubmissionResult:
        if not self.token:
            logger.warning("GITHUB_TOKEN not set — falling back to LocalFileConnector.")
            local_result = LocalFileConnector().submit_job(agent_slots)
            if local_result.success:
                local_result.message = (
                    "Job saved locally (no GITHUB_TOKEN set). "
                    "Add GITHUB_TOKEN to .env to publish live."
                )
            return local_result

        payload = build_portal_payload(agent_slots)
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        # 1. Fetch current file content + SHA
        url = f"{self._API_BASE}/repos/{self.repo}/contents/{self.file_path}"
        try:
            resp = requests.get(url, headers=headers, params={"ref": self.branch}, timeout=15)
        except requests.RequestException as exc:
            return SubmissionResult(success=False, message=f"GitHub fetch failed: {exc}")

        if resp.status_code not in (200, 404):
            return SubmissionResult(
                success=False,
                message=f"GitHub API returned {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )

        if resp.status_code == 200:
            file_data = resp.json()
            sha = file_data["sha"]
            existing_content = base64.b64decode(file_data["content"]).decode("utf-8")
            try:
                jobs: list[dict] = json.loads(existing_content)
                if not isinstance(jobs, list):
                    jobs = []
            except json.JSONDecodeError:
                jobs = []
        else:
            # File doesn't exist yet — create it
            sha = None
            jobs = []

        # 2. Append the new job
        jobs.append(payload)
        new_content = json.dumps(jobs, indent=2, ensure_ascii=False) + "\n"
        new_content_b64 = base64.b64encode(new_content.encode("utf-8")).decode("ascii")

        job_title = payload.get("job_title", "Unknown Role")
        company = payload.get("company_name", "Unknown Company")
        commit_body: dict[str, Any] = {
            "message": f"feat: post job — {job_title} at {company} (via RecruitAI)",
            "content": new_content_b64,
            "branch": self.branch,
        }
        if sha:
            commit_body["sha"] = sha

        # 3. Commit the updated file
        try:
            put_resp = requests.put(url, headers=headers, json=commit_body, timeout=20)
        except requests.RequestException as exc:
            return SubmissionResult(success=False, message=f"GitHub commit failed: {exc}")

        if put_resp.status_code in (200, 201):
            resp_body = put_resp.json()
            commit_url = (
                resp_body.get("commit", {}).get("html_url") or
                f"https://github.com/{self.repo}/commit/HEAD"
            )
            portal_url = os.getenv("WEBSITE_BASE_URL", config.WEBSITE_BASE_URL)
            job_idx = len(jobs)   # jobs already has the new entry appended
            logger.info("Job committed to GitHub: %s", commit_url)
            return SubmissionResult(
                success=True,
                message="Job committed to GitHub and will appear on TalentForge shortly.",
                portal_url=portal_url,
                commit_url=commit_url,
                job_index=job_idx,
                status_code=put_resp.status_code,
                raw_response=resp_body,
            )

        return SubmissionResult(
            success=False,
            message=f"GitHub commit returned {put_resp.status_code}: {put_resp.text[:300]}",
            status_code=put_resp.status_code,
        )


# ---------------------------------------------------------------------------
# Local file connector
# ---------------------------------------------------------------------------


class LocalFileConnector:
    """
    Appends a job directly to a local jobs.json file.
    Use when both apps share a filesystem (dev mode).
    """

    def __init__(self, file_path: str = config.LOCAL_JOBS_FILE) -> None:
        self.file_path = Path(file_path)

    def submit_job(self, agent_slots: dict[str, Any]) -> SubmissionResult:
        payload = build_portal_payload(agent_slots)

        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)

            if self.file_path.exists():
                with self.file_path.open("r", encoding="utf-8") as f:
                    jobs: list[dict] = json.load(f)
                if not isinstance(jobs, list):
                    jobs = []
            else:
                jobs = []

            jobs.append(payload)

            tmp = self.file_path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as f:
                json.dump(jobs, f, indent=2, ensure_ascii=False)
                f.write("\n")
            tmp.replace(self.file_path)

            logger.info("Job saved to %s (%d total)", self.file_path, len(jobs))
            portal_url = os.getenv("WEBSITE_BASE_URL", config.WEBSITE_BASE_URL)
            return SubmissionResult(
                success=True,
                message=f"Job saved to local jobs.json ({len(jobs)} total).",
                portal_url=portal_url,
                job_index=len(jobs),
            )

        except Exception as exc:  # noqa: BLE001
            logger.exception("LocalFileConnector failed: %s", exc)
            return SubmissionResult(success=False, message=f"File write failed: {exc}")


# ---------------------------------------------------------------------------
# HTTP connector (future REST backend)
# ---------------------------------------------------------------------------


class HttpConnector:
    """POST job payload to a REST endpoint."""

    def __init__(
        self,
        api_url: str = config.JOB_POST_API_URL,
        auth_token: str = config.API_AUTH_TOKEN,
        timeout: int = config.API_TIMEOUT_SECONDS,
    ) -> None:
        self.api_url = api_url
        self.auth_token = auth_token
        self.timeout = timeout

    def submit_job(self, agent_slots: dict[str, Any]) -> SubmissionResult:
        payload = build_portal_payload(agent_slots)
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        try:
            resp = requests.post(
                self.api_url, json=payload, headers=headers, timeout=self.timeout
            )
        except requests.exceptions.ConnectionError:
            return SubmissionResult(
                success=False,
                message="Could not connect to the job portal API. Check JOB_POST_API_URL.",
            )
        except requests.exceptions.Timeout:
            return SubmissionResult(
                success=False,
                message=f"Request timed out after {self.timeout}s.",
            )
        except Exception as exc:  # noqa: BLE001
            return SubmissionResult(success=False, message=f"HTTP error: {exc}")

        try:
            body: dict = resp.json()
        except Exception:  # noqa: BLE001
            body = {"raw": resp.text}

        if resp.status_code in (200, 201):
            job_id = str(body.get("id") or body.get("job_id") or "") or None
            return SubmissionResult(
                success=True,
                job_id=job_id,
                message=body.get("message", "Job posted successfully! ✅"),
                status_code=resp.status_code,
                raw_response=body,
            )

        error = body.get("error") or body.get("message") or body.get("detail") or \
            f"Request failed with status {resp.status_code}."
        return SubmissionResult(
            success=False,
            message=str(error),
            status_code=resp.status_code,
            raw_response=body,
        )


# ---------------------------------------------------------------------------
# WebsiteConnector — unified facade (used by agent.py)
# ---------------------------------------------------------------------------


class WebsiteConnector:
    """
    Unified facade that delegates to the appropriate backend connector.
    Mode and credentials are read fresh from env on every instantiation
    so that .env changes are picked up without restarting Python.
    """

    def __init__(self, mode: Optional[str] = None) -> None:
        # Always read env at call time — never use module-level defaults
        self.mode = mode or os.getenv("CONNECTOR_MODE", "github")
        if self.mode == "github":
            self._impl: GitHubConnector | LocalFileConnector | HttpConnector = (
                GitHubConnector()  # also reads env at call time now
            )
        elif self.mode == "local":
            self._impl = LocalFileConnector()
        else:
            self._impl = HttpConnector()

    def submit_job(self, agent_slots: dict[str, Any]) -> SubmissionResult:
        token_preview = os.getenv("GITHUB_TOKEN", "")[:12] or "(empty)"
        logger.info(
            "Submitting via %s connector | job=%s | company=%s | token=%s...",
            self.mode,
            agent_slots.get("job_title", "?"),
            agent_slots.get("company_name", "?"),
            token_preview,
        )
        return self._impl.submit_job(agent_slots)

    def health_check(self) -> bool:
        """Quick reachability check (best-effort)."""
        if self.mode == "github":
            try:
                resp = requests.get(
                    f"https://api.github.com/repos/{os.getenv('GITHUB_REPO', config.GITHUB_REPO)}",
                    headers={"Authorization": f"Bearer {os.getenv('GITHUB_TOKEN', '')}"},
                    timeout=5,
                )
                return resp.status_code < 400
            except Exception:  # noqa: BLE001
                return False
        elif self.mode == "local":
            return True
        else:
            try:
                resp = requests.get(config.WEBSITE_BASE_URL, timeout=5)
                return resp.status_code < 500
            except Exception:  # noqa: BLE001
                return False


# ---------------------------------------------------------------------------
# Connector factory — always create fresh (never cache across reruns)
# ---------------------------------------------------------------------------

def get_connector() -> WebsiteConnector:
    """Return a fresh WebsiteConnector reading current env values."""
    return WebsiteConnector()
