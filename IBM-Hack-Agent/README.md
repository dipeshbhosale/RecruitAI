# RecruitAI — AI-powered Job Posting Agent

An intelligent HR assistant that lets recruiters post jobs by simply chatting — no forms required.

---

## ✨ Features

- **Conversational job posting** — just describe the role and the agent collects all required details
- **Smart slot-filling** — remembers what's already been said and only asks for missing information
- **Real-time streaming** — responses appear word-by-word like ChatGPT
- **Live progress sidebar** — see exactly which fields have been collected at a glance
- **Validation before submission** — catches errors before the job goes live
- **One-click portal integration** — automatically POSTs the job to the existing website

---

## 🗂️ Project Structure

```
IBM-Hack-Agent/
├── app.py                  ← Streamlit entry point (chat UI)
├── agent.py                ← LLM orchestration + conversation flow
├── chat_manager.py         ← Chat history & session state management
├── memory.py               ← Conversation memory & slot tracking
├── job_parser.py           ← Extract structured job fields via function calling
├── job_validator.py        ← Pre-submission validation
├── website_connector.py    ← HTTP POST to the existing job portal
├── utils.py                ← Shared helpers (formatting, date parsing, etc.)
├── config.py               ← All constants, field definitions, prompts
├── requirements.txt
├── .env.example
└── README.md
```

---

## 🚀 Quick Start

### 1. Clone & install dependencies

```bash
git clone https://github.com/dipeshbhosale/IBM-Hack-Agent.git
cd IBM-Hack-Agent
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
# Edit .env and add your OpenAI API key
```

### 3. Run the agent

```bash
streamlit run app.py
```

Open http://localhost:8501 in your browser.

---

## 🔑 Required Environment Variables

| Variable | Description | Default |
|---|---|---|
| `OPENAI_API_KEY` | Your OpenAI API key | *(required)* |
| `OPENAI_MODEL` | OpenAI model to use | `gpt-4o-mini` |
| `WEBSITE_BASE_URL` | Base URL of the job portal | Streamlit Cloud URL |
| `JOB_POST_API_URL` | Full endpoint for job creation | `{BASE_URL}/api/jobs` |
| `API_AUTH_TOKEN` | Bearer token for portal API (optional) | *(empty)* |

---

## 🧱 Architecture Overview

```
User Message
     │
     ▼
 app.py  ──────────────────────────────────────────────
 (Streamlit UI)                                        │
     │                                                 │
     ▼                                                 │
 agent.py                                              │
 (Orchestrator)                                        │
     │                                                 │
     ├─→ job_parser.py   (OpenAI function calling)     │
     │      └─→ Updates ConversationMemory             │
     │                                                 │
     ├─→ job_validator.py (completeness & sanity)      │
     │                                                 │
     ├─→ website_connector.py (HTTP POST to portal)    │
     │                                                 │
     └─→ OpenAI Chat API (streaming reply)             │
                                                       │
 chat_manager.py ◄─────────────────────────────────────
 (session_state: history + memory)
```

---

## 💬 Example Conversation

```
RecruitAI: Hi! I'm RecruitAI. What position are you looking to fill?

Recruiter:  We need a Senior Backend Engineer at TechCorp, remote, full-time.

RecruitAI: Got it! A Senior Backend Engineer at TechCorp (Remote, Full-time).
           What location should we list, and how many years of experience are required?

Recruiter:  Based in London. At least 5 years experience.

RecruitAI: Perfect. What's the salary range for this role?

...

RecruitAI: ✅ Here's a summary of your job posting:
           [shows all fields]
           Does everything look correct? Reply yes to post it.

Recruiter:  yes

RecruitAI: 🎉 Job posted successfully! The listing is now live.
```

---

## 🔌 Integrating with the Job Portal

The agent posts jobs via `website_connector.py`. Update `JOB_POST_API_URL` in your `.env`
to point to the actual API endpoint of the portal backend.

If the portal uses Supabase, Firebase, or a custom DB directly, modify the
`WebsiteConnector.submit_job()` method in `website_connector.py` accordingly.

---

## 🛠️ Deploying to Streamlit Cloud

1. Push this repo to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io) → New app → select this repo.
3. Set `app.py` as the entry point.
4. Add your secrets under **Settings → Secrets** (same key names as `.env`).

---

## 📄 License

MIT
