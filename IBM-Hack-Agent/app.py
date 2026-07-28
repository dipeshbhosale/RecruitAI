"""
app.py
------
RecruitAI — AI-powered Job Posting Agent
Streamlit chat interface.

Run locally:
    streamlit run app.py
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

# Load .env BEFORE importing any module that reads config at import time
load_dotenv(override=True)

# Enable INFO logging so connector activity is visible in the terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)

import config  # noqa: E402
from agent import process_message  # noqa: E402
from chat_manager import (  # noqa: E402
    add_message,
    clear_history,
    get_history,
    get_memory,
    init_session,
    is_awaiting_confirmation,
)

# ---------------------------------------------------------------------------
# Page config — MUST be the very first Streamlit call
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title=config.APP_TITLE,
    page_icon="🤖",
    layout="centered",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS — premium designer-quality UI
# ---------------------------------------------------------------------------
st.markdown(
    """
<style>
/* ── Google Font import ──────────────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* ── CSS Variables ───────────────────────────────────────────────────────── */
:root {
    --brand:        #6366f1;
    --brand-light:  #818cf8;
    --brand-soft:   #eef2ff;
    --brand-dark:   #4338ca;
    --success:      #10b981;
    --success-soft: #d1fae5;
    --warn:         #f59e0b;
    --warn-soft:    #fef3c7;
    --info:         #3b82f6;
    --info-soft:    #dbeafe;
    --surface:      #ffffff;
    --bg:           #f8fafc;
    --border:       #e2e8f0;
    --text:         #0f172a;
    --muted:        #64748b;
    --radius:       14px;
    --radius-sm:    8px;
    --shadow:       0 1px 3px rgba(0,0,0,.06), 0 4px 16px rgba(99,102,241,.08);
    --shadow-md:    0 4px 24px rgba(0,0,0,.08), 0 1px 4px rgba(0,0,0,.04);
}

/* ── Base reset ─────────────────────────────────────────────────────────── */
html, body, [data-testid="stApp"] {
    background: var(--bg) !important;
    font-family: 'Inter', -apple-system, 'Segoe UI', system-ui, sans-serif !important;
    color: var(--text) !important;
}

/* ── Block container ────────────────────────────────────────────────────── */
.block-container {
    padding-top: 0.5rem !important;
    padding-bottom: 2rem !important;
    max-width: 760px !important;
}

/* ── Hide Streamlit default chrome ──────────────────────────────────────── */
#MainMenu, footer, header { visibility: hidden; }

/* ══════════════════════════════════════════════════════════════════════════
   SIDEBAR
══════════════════════════════════════════════════════════════════════════ */
[data-testid="stSidebar"] {
    background: var(--surface) !important;
    border-right: 1px solid var(--border) !important;
    box-shadow: 2px 0 16px rgba(0,0,0,.04) !important;
}
[data-testid="stSidebar"] > div:first-child {
    padding: 1.5rem 1.2rem !important;
}

/* Brand block in sidebar */
.sb-brand {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    margin-bottom: 1.4rem;
}
.sb-brand-icon {
    width: 38px; height: 38px;
    background: linear-gradient(135deg, var(--brand) 0%, var(--brand-light) 100%);
    border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    font-size: 1.1rem;
    flex-shrink: 0;
    box-shadow: 0 2px 8px rgba(99,102,241,.35);
}
.sb-brand-text { line-height: 1.2; }
.sb-brand-title {
    font-size: 1rem; font-weight: 700; color: var(--text);
    letter-spacing: -.01em;
}
.sb-brand-sub {
    font-size: 0.72rem; color: var(--muted); font-weight: 400;
}

/* Progress ring container */
.sb-progress-wrap {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 1rem;
    margin-bottom: 1.2rem;
}
.sb-progress-label {
    font-size: 0.72rem;
    font-weight: 600;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: .07em;
    margin-bottom: 0.5rem;
}
.sb-progress-row {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    margin-bottom: 0.5rem;
}
.sb-progress-bar-track {
    flex: 1;
    height: 6px;
    background: var(--border);
    border-radius: 999px;
    overflow: hidden;
}
.sb-progress-bar-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--brand) 0%, var(--brand-light) 100%);
    transition: width .4s ease;
}
.sb-progress-pct {
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--brand);
    min-width: 2.2rem;
    text-align: right;
}

/* Field status cards */
.sb-field-section-label {
    font-size: 0.72rem;
    font-weight: 600;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: .07em;
    margin: 1rem 0 0.5rem 0;
}
.sb-field-item {
    display: flex;
    align-items: flex-start;
    gap: 0.5rem;
    padding: 0.35rem 0;
    border-bottom: 1px solid #f1f5f9;
    font-size: 0.8rem;
    line-height: 1.4;
}
.sb-field-item:last-child { border-bottom: none; }
.sb-field-dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    margin-top: 0.3rem;
    flex-shrink: 0;
}
.sb-field-dot-done  { background: var(--success); }
.sb-field-dot-req   { background: #cbd5e1; }
.sb-field-dot-opt   { background: #e2e8f0; }
.sb-field-name      { font-weight: 500; color: var(--text); }
.sb-field-val       { color: var(--muted); font-size: 0.74rem; margin-top: 0.05rem; }
.sb-field-opt-tag   { font-size: 0.68rem; color: #94a3b8; font-style: italic; }

/* Status chip */
.sb-status-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.3rem 0.8rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    margin: 0.75rem 0 1rem 0;
}
.chip-collecting { background: var(--warn-soft);   color: #92400e; }
.chip-review     { background: var(--info-soft);   color: #1e40af; }
.chip-done       { background: var(--success-soft); color: #065f46; }

/* Sidebar button override */
[data-testid="stSidebar"] .stButton > button {
    background: linear-gradient(135deg, var(--brand) 0%, var(--brand-dark) 100%) !important;
    color: #fff !important;
    border: none !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    padding: 0.5rem 1rem !important;
    width: 100% !important;
    cursor: pointer !important;
    box-shadow: 0 2px 8px rgba(99,102,241,.3) !important;
    transition: opacity .15s ease, transform .1s ease !important;
}
[data-testid="stSidebar"] .stButton > button:hover {
    opacity: 0.88 !important;
    transform: translateY(-1px) !important;
}

/* Sidebar expander */
[data-testid="stSidebar"] [data-testid="stExpander"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    overflow: hidden !important;
    margin-bottom: 0.6rem !important;
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    color: var(--text) !important;
    padding: 0.6rem 0.8rem !important;
}

/* ══════════════════════════════════════════════════════════════════════════
   HERO HEADER
══════════════════════════════════════════════════════════════════════════ */
.hero {
    text-align: center;
    padding: 2.2rem 1rem 1.6rem;
    position: relative;
}
.hero-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    background: var(--brand-soft);
    color: var(--brand-dark);
    border-radius: 999px;
    padding: 0.3rem 0.85rem;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: .02em;
    margin-bottom: 0.9rem;
    border: 1px solid rgba(99,102,241,.18);
}
.hero h1 {
    font-size: 2rem;
    font-weight: 800;
    color: var(--text);
    letter-spacing: -.035em;
    margin: 0 0 0.4rem 0;
    line-height: 1.15;
}
.hero h1 span {
    background: linear-gradient(135deg, var(--brand) 0%, var(--brand-light) 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}
.hero-sub {
    font-size: 0.92rem;
    color: var(--muted);
    font-weight: 400;
    margin: 0;
    line-height: 1.6;
}
.hero-divider {
    height: 1px;
    background: linear-gradient(90deg, transparent, var(--border) 20%, var(--border) 80%, transparent);
    margin: 1.4rem 0 0.6rem;
}

/* ══════════════════════════════════════════════════════════════════════════
   CHAT MESSAGES
══════════════════════════════════════════════════════════════════════════ */
[data-testid="stChatMessage"] {
    background: transparent !important;
    padding: 0.15rem 0 !important;
    border: none !important;
}

/* Assistant bubble */
[data-testid="stChatMessage"][data-testid*="assistant"],
div[data-testid="stChatMessageContent"] {
    font-size: 0.93rem !important;
    line-height: 1.65 !important;
}

/* Message content area */
[data-testid="stChatMessageContent"] p {
    margin-bottom: 0.5rem !important;
}
[data-testid="stChatMessageContent"] code {
    background: var(--brand-soft) !important;
    color: var(--brand-dark) !important;
    border-radius: 4px !important;
    padding: 0.1rem 0.4rem !important;
    font-size: 0.85em !important;
}
[data-testid="stChatMessageContent"] pre {
    background: #1e1e2e !important;
    border-radius: var(--radius-sm) !important;
    padding: 1rem !important;
    overflow-x: auto !important;
}
[data-testid="stChatMessageContent"] hr {
    border-color: var(--border) !important;
    margin: 0.75rem 0 !important;
}
[data-testid="stChatMessageContent"] h3 {
    font-size: 1rem !important;
    font-weight: 700 !important;
    color: var(--text) !important;
    margin: 0.75rem 0 0.35rem !important;
}
[data-testid="stChatMessageContent"] strong {
    color: var(--text) !important;
    font-weight: 600 !important;
}

/* ══════════════════════════════════════════════════════════════════════════
   CHAT INPUT
══════════════════════════════════════════════════════════════════════════ */
[data-testid="stChatInput"] {
    border-radius: var(--radius) !important;
    box-shadow: var(--shadow-md) !important;
    border: 1.5px solid var(--border) !important;
    background: var(--surface) !important;
    transition: border-color .2s ease, box-shadow .2s ease !important;
}
[data-testid="stChatInput"]:focus-within {
    border-color: var(--brand) !important;
    box-shadow: 0 0 0 3px rgba(99,102,241,.12), var(--shadow-md) !important;
}
[data-testid="stChatInput"] textarea {
    border: none !important;
    background: transparent !important;
    font-family: 'Inter', -apple-system, 'Segoe UI', system-ui, sans-serif !important;
    font-size: 0.93rem !important;
    color: var(--text) !important;
    caret-color: var(--brand) !important;
    padding: 0.65rem 0.75rem !important;
    resize: none !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: #94a3b8 !important;
}

/* Send button */
[data-testid="stChatInput"] button {
    background: var(--brand) !important;
    border-radius: 8px !important;
    border: none !important;
    color: white !important;
    margin: 4px !important;
}
[data-testid="stChatInput"] button:hover {
    background: var(--brand-dark) !important;
}

/* ══════════════════════════════════════════════════════════════════════════
   PROGRESS BAR (native Streamlit)
══════════════════════════════════════════════════════════════════════════ */
.stProgress > div > div > div {
    background: linear-gradient(90deg, var(--brand) 0%, var(--brand-light) 100%) !important;
    border-radius: 999px !important;
}
.stProgress > div > div {
    border-radius: 999px !important;
    background: var(--border) !important;
    height: 6px !important;
}

/* ══════════════════════════════════════════════════════════════════════════
   API WARNING CARD
══════════════════════════════════════════════════════════════════════════ */
.api-warn {
    background: #fff7ed;
    border: 1px solid #fed7aa;
    border-left: 4px solid var(--warn);
    border-radius: var(--radius-sm);
    padding: 1rem 1.1rem;
    font-size: 0.88rem;
    color: #9a3412;
    margin: 1rem 0;
    display: flex;
    gap: 0.6rem;
    align-items: flex-start;
}

/* ══════════════════════════════════════════════════════════════════════════
   POSTED JOBS PANEL
══════════════════════════════════════════════════════════════════════════ */
.job-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 1rem 1.1rem;
    margin-bottom: 0.75rem;
    box-shadow: var(--shadow);
    transition: box-shadow .2s ease, transform .15s ease;
}
.job-card:hover {
    box-shadow: var(--shadow-md);
    transform: translateY(-1px);
}
.job-card-title {
    font-size: 0.95rem;
    font-weight: 700;
    color: var(--text);
    margin-bottom: 0.15rem;
}
.job-card-company {
    font-size: 0.82rem;
    color: var(--muted);
    margin-bottom: 0.5rem;
}
.job-tag {
    display: inline-flex;
    align-items: center;
    gap: 0.2rem;
    padding: 0.18rem 0.55rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    margin-right: 0.3rem;
    margin-bottom: 0.2rem;
}
.tag-loc  { background: var(--info-soft);    color: #1e40af; }
.tag-mode { background: var(--brand-soft);   color: var(--brand-dark); }
.tag-sal  { background: var(--success-soft); color: #065f46; }
.tag-email{ background: #f1f5f9; color: var(--muted); }
.tag-skill{ background: #fdf4ff; color: #7e22ce; }

/* ══════════════════════════════════════════════════════════════════════════
   DIVIDER
══════════════════════════════════════════════════════════════════════════ */
.stDivider, hr {
    border-color: var(--border) !important;
    opacity: 1 !important;
}

/* ══════════════════════════════════════════════════════════════════════════
   EXPANDER
══════════════════════════════════════════════════════════════════════════ */
[data-testid="stExpander"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    background: var(--surface) !important;
    overflow: hidden !important;
    box-shadow: var(--shadow) !important;
}
[data-testid="stExpander"] summary {
    font-weight: 600 !important;
    font-size: 0.88rem !important;
    color: var(--text) !important;
    padding: 0.75rem 1rem !important;
}
[data-testid="stExpander"] summary:hover {
    background: var(--bg) !important;
}

/* ══════════════════════════════════════════════════════════════════════════
   SCROLLBAR
══════════════════════════════════════════════════════════════════════════ */
::-webkit-scrollbar       { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 999px; }
::-webkit-scrollbar-thumb:hover { background: #94a3b8; }
</style>
""",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Initialise session on first render
# ---------------------------------------------------------------------------
init_session()

# ---------------------------------------------------------------------------
# Sidebar — progress tracker & controls
# ---------------------------------------------------------------------------
with st.sidebar:
    # ── Brand block ───────────────────────────────────────────────────────
    st.markdown(
        """
<div class="sb-brand">
  <div class="sb-brand-icon">🤖</div>
  <div class="sb-brand-text">
    <div class="sb-brand-title">RecruitAI</div>
    <div class="sb-brand-sub">TalentForge · Hiring Assistant</div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

    # ── Progress bar ──────────────────────────────────────────────────────
    memory = get_memory()
    total_req = len(config.REQUIRED_FIELD_KEYS)
    collected_req = sum(
        1 for k in config.REQUIRED_FIELD_KEYS if memory.get(k) is not None
    )
    pct = int(collected_req / total_req * 100) if total_req else 0
    fill_w = f"{pct}%"

    st.markdown(
        f"""
<div class="sb-progress-wrap">
  <div class="sb-progress-label">Progress</div>
  <div class="sb-progress-row">
    <div class="sb-progress-bar-track">
      <div class="sb-progress-bar-fill" style="width:{fill_w}"></div>
    </div>
    <div class="sb-progress-pct">{pct}%</div>
  </div>
  <div style="font-size:.76rem;color:var(--muted)">{collected_req} of {total_req} required fields collected</div>
</div>
""",
        unsafe_allow_html=True,
    )

    # ── Status chip ───────────────────────────────────────────────────────
    if memory.submitted:
        chip_cls, chip_icon, chip_text = "chip-done", "✅", "Job Posted"
    elif is_awaiting_confirmation():
        chip_cls, chip_icon, chip_text = "chip-review", "🔍", "Awaiting Confirmation"
    else:
        chip_cls, chip_icon, chip_text = "chip-collecting", "✦", "Collecting Details"

    st.markdown(
        f'<div class="sb-status-chip {chip_cls}">{chip_icon} {chip_text}</div>',
        unsafe_allow_html=True,
    )

    # ── Field status list ─────────────────────────────────────────────────
    st.markdown(
        '<div class="sb-field-section-label">Required fields</div>',
        unsafe_allow_html=True,
    )
    for fd in config.JOB_FIELDS:
        if not fd.required:
            continue
        val = memory.get(fd.key)
        dot_cls = "sb-field-dot-done" if val else "sb-field-dot-req"
        short = (str(val)[:28] + "…" if len(str(val)) > 28 else str(val)) if val else ""
        val_html = f'<div class="sb-field-val">{short}</div>' if short else ""
        st.markdown(
            f"""<div class="sb-field-item">
  <div class="sb-field-dot {dot_cls}"></div>
  <div><div class="sb-field-name">{fd.label}</div>{val_html}</div>
</div>""",
            unsafe_allow_html=True,
        )

    # Optional fields — collapsed to save space
    opt_collected = [fd for fd in config.JOB_FIELDS if not fd.required and memory.get(fd.key)]
    if opt_collected:
        st.markdown(
            '<div class="sb-field-section-label">Optional · collected</div>',
            unsafe_allow_html=True,
        )
        for fd in opt_collected:
            val = memory.get(fd.key)
            short = (str(val)[:28] + "…" if len(str(val)) > 28 else str(val)) if val else ""
            st.markdown(
                f"""<div class="sb-field-item">
  <div class="sb-field-dot sb-field-dot-done"></div>
  <div>
    <div class="sb-field-name">{fd.label} <span class="sb-field-opt-tag">optional</span></div>
    <div class="sb-field-val">{short}</div>
  </div>
</div>""",
                unsafe_allow_html=True,
            )

    st.divider()

    # ── Controls ──────────────────────────────────────────────────────────
    if st.button("＋ Start New Job Posting", use_container_width=True):
        clear_history()
        st.rerun()

    with st.expander("ℹ️ About RecruitAI"):
        mode = config.CONNECTOR_MODE
        mode_desc = {
            "github": f"GitHub → `{config.GITHUB_REPO}`",
            "local":  f"Local → `{config.LOCAL_JOBS_FILE}`",
            "http":   f"HTTP → `{config.JOB_POST_API_URL}`",
        }.get(mode, mode)
        groq_ok = "✅ Set" if config.GROQ_API_KEY else "❌ Missing"
        gh_ok   = "✅ Set" if config.GITHUB_TOKEN  else "⚠️ Not set"
        st.markdown(
            "Chat with the agent to post a job — no forms needed!\n\n"
            f"**Model:** `{config.GROQ_MODEL}`\n\n"
            f"**Groq key:** {groq_ok}\n\n"
            f"**Connector:** `{mode}` — {mode_desc}\n\n"
            f"**GitHub token:** {gh_ok}\n\n"
            f"**Portal:** [{config.WEBSITE_BASE_URL}]({config.WEBSITE_BASE_URL})"
        )

    with st.expander(
        "🔑 GitHub Token",
        expanded=not bool(config.GITHUB_TOKEN),
    ):
        if config.GITHUB_TOKEN:
            st.success("Token is set. Jobs will publish live.")
        else:
            st.error("No GITHUB_TOKEN found in .env")
        st.markdown(
            "Need a token? Generate a **classic PAT** with `repo` scope at "
            "[github.com/settings/tokens/new](https://github.com/settings/tokens/new), "
            "then add it to `.env`:\n"
            "```\nGITHUB_TOKEN=ghp_YOUR_TOKEN\nCONNECTOR_MODE=github\n```"
        )

# ---------------------------------------------------------------------------
# Hero header
# ---------------------------------------------------------------------------
st.markdown(
    f"""
<div class="hero">
  <div class="hero-badge">✦ &nbsp;AI-Powered Hiring</div>
  <h1>Meet <span>RecruitAI</span></h1>
  <p class="hero-sub">{config.APP_SUBTITLE}</p>
  <div class="hero-divider"></div>
</div>
""",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Guard: Groq API key
# ---------------------------------------------------------------------------
if not config.GROQ_API_KEY:
    st.markdown(
        """
<div class="api-warn">
  <span style="font-size:1.1rem">⚠️</span>
  <div>
    <strong>Groq API key not found.</strong><br>
    Add <code>GROQ_API_KEY=gsk_...</code> to your <code>.env</code> file,
    then restart the app.
  </div>
</div>
""",
        unsafe_allow_html=True,
    )
    st.stop()

# ---------------------------------------------------------------------------
# Chat history
# ---------------------------------------------------------------------------
chat_container = st.container()
with chat_container:
    for msg in get_history():
        if msg["role"] == "system":
            continue
        avatar = config.AGENT_AVATAR if msg["role"] == "assistant" else config.USER_AVATAR
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

# ---------------------------------------------------------------------------
# Chat input
# ---------------------------------------------------------------------------
placeholder = (
    "Looks good? Type yes to post — or tell me what to change…"
    if is_awaiting_confirmation()
    else "Describe the role, e.g. 'Hiring a React dev at Acme, remote, 5+ yrs…'"
)

if user_input := st.chat_input(placeholder):
    with chat_container:
        with st.chat_message("user", avatar=config.USER_AVATAR):
            st.markdown(user_input)
    add_message("user", user_input)

    with chat_container:
        with st.chat_message("assistant", avatar=config.AGENT_AVATAR):
            response_placeholder = st.empty()
            full_response = ""

            # Show a spinner while collecting chunks (visible during slow GitHub API calls)
            with st.spinner(""):
                for chunk in process_message(user_input):
                    full_response += chunk
                    response_placeholder.markdown(full_response + "▌")

            response_placeholder.markdown(full_response)

    # Refresh sidebar progress
    st.rerun()

# ---------------------------------------------------------------------------
# Posted Jobs viewer (local mode only — GitHub jobs live on the portal)
# ---------------------------------------------------------------------------
_jobs_file = Path(config.LOCAL_JOBS_FILE)
if _jobs_file.exists():
    try:
        _posted = json.loads(_jobs_file.read_text(encoding="utf-8"))
    except Exception:
        _posted = []
    if isinstance(_posted, list) and _posted:
        st.divider()
        with st.expander(f"📋 Posted Jobs · {len(_posted)} listing{'s' if len(_posted) != 1 else ''}", expanded=False):
            for i, job in enumerate(reversed(_posted), 1):
                title      = job.get("job_title", "Untitled")
                company    = job.get("company_name", "Unknown")
                loc        = job.get("location", "")
                mode_j     = job.get("work_mode", "")
                salary_min = job.get("salary_min", 0)
                salary_max = job.get("salary_max", 0)
                skills     = job.get("skills_required", "")[:72]
                email      = job.get("contact_email", "")

                salary_str = (
                    f"₹{salary_min:,} – ₹{salary_max:,}"
                    if salary_min or salary_max else "Not disclosed"
                )

                loc_tag   = f'<span class="job-tag tag-loc">📍 {loc}</span>'   if loc    else ""
                mode_tag  = f'<span class="job-tag tag-mode">🖥 {mode_j}</span>' if mode_j else ""
                sal_tag   = f'<span class="job-tag tag-sal">💰 {salary_str}</span>'
                email_tag = f'<span class="job-tag tag-email">✉ {email}</span>' if email  else ""
                skill_tag = f'<span class="job-tag tag-skill">🛠 {skills}</span>' if skills else ""

                st.markdown(
                    f"""<div class="job-card">
  <div class="job-card-title">{title}</div>
  <div class="job-card-company">{company}</div>
  <div style="margin-top:.4rem">
    {loc_tag}{mode_tag}{sal_tag}{email_tag}
  </div>
  <div style="margin-top:.3rem">{skill_tag}</div>
</div>""",
                    unsafe_allow_html=True,
                )
