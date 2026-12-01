# ✈️ Travel Agent (`travel-agent`): Autonomous Global Mobility & Sponsorship Radar

[![Travel Agent Workflow](https://github.com/riyankhamdani/travel-agent/actions/workflows/agent.yml/badge.svg)](https://github.com/riyankhamdani/travel-agent/actions)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An autonomous, serverless opportunity-discovery pipeline engineered to surface fully-funded international travel programs, cultural exchanges, global summits, tech conference speaker grants, sponsored hackathons, and airline error fares. It filters out pay-to-participate schemes, drafts tailored 1-tap copyable application pitches with Gemini AI, and delivers structured execution checklists straight to Telegram.

Powered by Google Gemini API (`google-genai` SDK), Tavily Search API, and scheduled GitHub Actions workflows.

---

## 🏗️ Architecture & Pipeline Flow

The agent runs on a scheduled serverless cron, querying global mobility and sponsorship opportunities via Tavily, deduplicating URLs against git-persisted state, drafting tailored application essays with Gemini, and dispatching curated briefings to Telegram.

```mermaid
flowchart LR
    A[Cron Trigger<br/>GitHub Actions] --> B[Opportunity Scout<br/>Tavily Search API]
    B --> C[Deduplication & Cooldown<br/>seen_alerts.json State]
    C --> D[Eligibility Filter &<br/>Pitch Drafting<br/>Gemini API]
    D --> E[Briefing Formatting<br/>Telegram Bot API]
    E --> F[Instant Telegram Alert]
    E --> G[State Persistence<br/>Git Auto-Commit]
```

---

## 🎯 Key Engineering Highlights

- **Inclusive Opportunity Intelligence (Tavily Integration):** Scans live global announcements across both general and technical tracks—covering fully-funded summits, cultural exchanges, international volunteering, press/creator trips, speaker travel grants, and airline error fares.
- **Anti-Paywall & Deadline Filtering:** Automatically discards expired deadlines and high-fee "self-funded / pay-to-volunteer" programs while generating ready-to-copy motivational essays or CFP abstracts tailored to each event.
- **Resilient Multi-Model Fallback:** Dynamically discovers and switches across active Gemini models (`gemini-2.5-flash`, `gemini-2.5-flash-lite`, etc.) with exponential backoff to guarantee uninterrupted execution under free-tier rate limits.
- **GitOps State Ledger & Application Tracker:** Commits `seen_alerts.json` (with 7-day URL cooldown) and `travel_tracker.json` back to repository state on every cron cycle to prevent duplicate alerts and track active submissions.

---

## 🛠️ Tech Stack

- **Runtime:** Python 3.11+
- **Orchestration:** GitHub Actions Cron Workflows
- **Search & Discovery:** Tavily Search API
- **Synthesis & Pitch Generation:** Google GenAI SDK (`google-genai`)
- **Messaging Delivery:** Telegram Bot API (`requests` with auto-chunking)
- **State Store:** Git-persisted JSON state (`seen_alerts.json`, `travel_tracker.json`)

---

## ⚙️ Environment Configuration

Configure the following secrets in your repository settings (**Settings → Secrets and variables → Actions**):

| Variable | Description |
| :--- | :--- |
| `GEMINI_API_KEY` | Google AI Studio API Token |
| `TAVILY_API_KEY` | Tavily Search API Token |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token from `@BotFather` |
| `TELEGRAM_CHAT_ID` | Personal chat ID for direct travel briefings |
| `TELEGRAM_CHANNEL_ID` | *(Optional)* Target channel username or ID |

---

## 🚀 Local Execution

```bash
# Clone the repository
git clone [https://github.com/riyankhamdani/travel-agent.git](https://github.com/riyankhamdani/travel-agent.git)
cd travel-agent

# Install dependencies
pip install -r requirements.txt

# Run the radar
python agent.py
```
