# MailPilot AI

MailPilot AI is a modular FastAPI + React application that connects to Gmail, adds explainable AI understanding, drafts replies, searches historical mail with retrieval-augmented generation, and runs human-approved LangGraph workflows. Gmail remains the source of truth; PostgreSQL stores metadata and preferences, while Qdrant stores user-filtered email chunks.

## Architecture

```text
React/Vite dashboard
        │ secure cookie + REST
        ▼
FastAPI modular monolith ── Google OAuth / Gmail / Calendar
        │
        ├── PostgreSQL: users, metadata, rules, tasks, approvals
        ├── LangGraph PostgreSQL checkpointer: resumable workflows
        ├── Groq GPT-OSS 20B through LangChain: structured AI output
        └── local all-MiniLM-L6-v2 embeddings ── Qdrant cosine search
```

The workflow is `fetch context → Understanding Agent → Decision Agent → conditional route → Action Agent → deterministic validation → interrupt for approval → execute allowlisted tool → save`. Incoming email and retrieved text are treated as untrusted data. The LLM can propose actions but cannot grant itself permission.

Four memory layers are intentionally separate: graph state for one run, PostgreSQL checkpoints for resumability, PostgreSQL preferences for durable personalization, and Qdrant vectors for semantic email memory.

## Local setup (Windows PowerShell)

Prerequisites: Python 3.12, Node.js 22+, Docker Desktop, and Google/Groq credentials.

```powershell
docker compose up -d postgres qdrant
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
Set-Location backend
..\backend\.venv\Scripts\python -m alembic upgrade head
..\backend\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. API docs are at `http://localhost:8000/docs`.

## Required configuration

Copy both `.env.example` files. Set strong `APP_SECRET_KEY`, a Fernet `TOKEN_ENCRYPTION_KEY`, `GROQ_API_KEY`, `GOOGLE_CLIENT_ID`, and `GOOGLE_CLIENT_SECRET`. The remaining variables document PostgreSQL, checkpoint, Qdrant, model, scheduler, concurrency, sync, and frontend URLs. Never put secrets in `VITE_*` values.

Generate a Fernet key:

```powershell
py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Google Cloud setup

1. Create a Google Cloud project and configure the OAuth consent screen.
2. Enable **Gmail API** and **Google Calendar API**.
3. Create an OAuth 2.0 **Web application** client.
4. Add `http://localhost:8000/api/auth/google/callback` as an authorized redirect URI and `http://localhost:5173` as a JavaScript origin.
5. Add test users while the consent screen is in testing. Request the Gmail modify/compose scopes and optional Calendar scopes listed in `services/google_auth.py`.
6. Google may require verification before external production use of sensitive Gmail scopes. Review Google API Services User Data Policy and limited-use requirements before deployment.

The app separately asks the user to opt in before sending email content to Groq. Use synthetic mail and a dedicated test account during development.

## Docker Compose

After creating `backend/.env`, run `docker compose up --build`. PostgreSQL is on 5432, Qdrant on 6333, the API on 8000, and the frontend on 5173.

## Tests

```powershell
Set-Location backend
..\backend\.venv\Scripts\python -m pytest -q
Set-Location ..\frontend
npm run build
```

Tests cover encryption, HTML sanitization, automation allowlists, priority policy, graph routing, and mandatory Qdrant user filtering. External Google, Groq, and Qdrant calls are mocked in automated tests.

## Security and limitations

- OAuth tokens are Fernet-encrypted and never returned to the browser. Sessions use HTTP-only signed cookies; set `SESSION_COOKIE_SECURE=true` behind HTTPS.
- Every query is scoped to the authenticated user; Qdrant retrieval always includes a `user_id` filter.
- Sending and compose endpoints require explicit confirmation. Calendar creation is proposal-only until resumed from an approval workflow.
- Background jobs run in one API process. Use exactly one scheduler-enabled process; disable it in additional replicas.
- External integrations cannot be verified without project credentials. Gmail attachments are represented in metadata; a download handler and full incremental History API reconciliation are the main remaining integration gaps.
- Local embedding-model startup is CPU/memory intensive. Production deployment needs HTTPS, managed secrets, backups, monitoring, Google verification, and provider-policy review.

## Major API groups

The OpenAPI page documents authentication, dashboard, email sync/read/summarize/reply/archive, RAG conversations, automation CRUD/history, approvals, tasks/follow-ups, Calendar availability, settings, memory deletion, and notifications under `/api`.

