# DevPilot

An autonomous GitHub issue-to-PR platform built with **FastAPI**, **LangGraph**, **Next.js**, **Redis**, and **Docker**.

DevPilot connects to a GitHub repository via OAuth, retrieves files relevant to a selected issue, plans and implements changes using workspace-scoped tools, runs the repository's test suite inside an isolated container, runs static security checks + code review, and opens a review-ready Pull Request (never auto-merged).

---

## Architecture

```text
Next.js Frontend (:3000)
   │  REST + Server-Sent Events (/api/tasks/{id}/events)
   ▼
FastAPI Backend (:8000) ──────────► PostgreSQL / SQLite
   │
   │  Redis Queue + Pub/Sub (:6379)
   ▼
Background Worker (backend/worker/main.py)
   │
   └─► LangGraph StateGraph
         1. Repository Analyzer  (clone, AST/import graph, keyword retrieval)
         2. Planner Agent        (structured JSON implementation plan)
         3. Coding Agent         (scoped tools: read/search/edit/write/diff)
         4. Testing Agent        (isolated Docker container, up to 3 repair loops)
         5. Code Review Agent    (static security scan + structured diff review)
         6. GitHub PR Agent      (branch, commit, push, open PR)
```

### Design Decisions
- **Modular monolith + Redis worker:** Keeping auth, repository APIs, and task tracking in one FastAPI app avoids unnecessary service sprawl while still offloading long-running git/LLM/Docker jobs to `worker/main.py`.
- **Selective context retrieval:** Instead of stuffing an entire repo into prompts, `backend/repository/code_search.py` combines file-path matching, symbol frequency, Python AST / JS-TS import propagation, and test-file affinity to fetch only relevant files.
- **Provider flexibility:** `backend/agents/llm.py` supports OpenAI, OpenAI-compatible endpoints, and Google Gemini (`generateContent`) with exponential backoff on `429`/`503` responses.
- **No-test-suite handling:** For frontend or static repos without a configured test script (`package.json` missing `test`), `SandboxExecutor` skips `pytest` cleanly rather than triggering false repair loops.

---

## Security & Isolation

- **Containerized test execution (`backend/sandbox/docker_manager.py`):** Tests run in ephemeral `devpilot-sandbox:latest` containers as non-root UID `10001` with `--network none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--pids-limit 128`, CPU/RAM limits, no mounted Docker socket, and automatic `docker rm -f` on timeout. If Docker is unavailable, execution fails closed rather than running untrusted code on the host.
- **Workspace tool containment (`backend/agents/tools.py`):** All agent file operations validate paths through `resolve_safe_path`, blocking `..` traversal, escaping symlinks, absolute paths, and `.git/` writes.
- **Prompt-injection boundaries (`backend/repository/analyzer.py`):** Issue titles, descriptions, and repository files are wrapped in `<untrusted_data>` delimiters with directive filtering.
- **Credential & log hygiene (`backend/app/core/security.py`, `logging.py`):** GitHub OAuth tokens are encrypted at rest using Fernet (`TOKEN_ENCRYPTION_KEY`), sessions use HMAC-SHA256 tokens, and `structlog` processors redact tokens and secret keys from logs.
- **Static diff checks (`backend/agents/reviewer.py`):** Hardcoded token patterns, `shell=True`, `os.system`, and `eval`/`exec` in generated diffs block PR creation before AI review runs.

Production hardening notes for **gVisor (`runsc`)** and **Firecracker** are documented in [docs/SANDBOX_SECURITY.md](docs/SANDBOX_SECURITY.md).

---

## Tech Stack

- **Frontend:** Next.js 15, TypeScript, Tailwind CSS v4, TanStack React Query, Lucide Icons, Vitest
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Structlog, OpenTelemetry
- **AI / Agents:** LangGraph, OpenAI-compatible & Gemini REST clients
- **Infra:** PostgreSQL 16 (with SQLite support for local dev/tests), Redis 7, Docker & Docker Compose

---

## Quick Start

### 1. Configure `.env`
```bash
cp .env.example .env
```
Generate `SECRET_KEY` and `TOKEN_ENCRYPTION_KEY`:
```bash
backend/.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
backend/.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```
Set either:
- GitHub OAuth (`GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI=http://localhost:3000/api/auth/callback`) — or leave blank to use **Local Demo Mode**.
- An LLM provider (`LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-2.5-flash`, `GEMINI_API_KEY=...` or `LLM_PROVIDER=openai`, `OPENAI_API_KEY=...`).

### 2. Build the Sandbox Image
```bash
docker build -f docker/sandbox.Dockerfile -t devpilot-sandbox:latest .
```

### 3. Run Locally
```bash
# Start Redis
docker-compose up -d redis

# Terminal 1: FastAPI API
cd backend && .venv/bin/uvicorn main:app --reload --port 8000

# Terminal 2: Background worker
cd backend && .venv/bin/python worker/main.py

# Terminal 3: Next.js dashboard
cd frontend && npm run dev
```
Open `http://localhost:3000` (Swagger API docs at `http://localhost:8000/docs`).

To run the full stack via Compose instead:
```bash
docker-compose up --build
```

---

## Running Tests & Linters

```bash
# Backend (Ruff + Pytest)
backend/.venv/bin/ruff check --config backend/pyproject.toml backend tests
backend/.venv/bin/pytest -c backend/pyproject.toml tests -v

# Frontend (TypeScript + ESLint + Vitest + Next build)
cd frontend
npx tsc --noEmit
npm run lint
npm test
npm run build
```

---

## Docs

- [System Architecture](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Sandbox Security & Production Isolation](docs/SANDBOX_SECURITY.md)
- [Roadmap & Milestones](docs/IMPLEMENTATION_PLAN.md)
- [Contributing](CONTRIBUTING.md)
