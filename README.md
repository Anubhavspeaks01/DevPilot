# DevPilot — Autonomous AI Software Engineering Agent

**Your Autonomous AI Software Engineering Teammate.**  
DevPilot connects to GitHub repositories, analyzes issues, generates structured implementation plans, edits code with scoped tools, executes tests inside an isolated Docker sandbox, performs bounded self-repair and AI-assisted code review, and opens human-reviewable Pull Requests.

---

## Current Status: All Phases (1–7) Complete

### Implemented Platform Capabilities
- **Project Architecture & Documentation**:
  - [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)
  - [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
  - [docs/API.md](docs/API.md)
  - [docs/SANDBOX_SECURITY.md](docs/SANDBOX_SECURITY.md)
  - [CONTRIBUTING.md](CONTRIBUTING.md)
- **FastAPI Modular Monolith (`backend/`)**:
  - Typed settings, redacted structured JSON logging, Fernet token encryption at rest, signed session tokens, OpenTelemetry tracer initialization, and consistent JSON exception handlers.
  - SQLAlchemy 2.0 domain models & Alembic initial migration (`0001_initial_schema`).
  - GitHub OAuth & Local Demo Mode (`POST /api/auth/github`, `GET /api/auth/callback`, `GET /api/auth/me`).
  - Repository & issue management (`GET /api/repositories`, `POST /api/repositories/connect`, `GET /api/repositories/{id}`, `GET /api/repositories/{id}/issues`).
  - Task orchestration & real-time SSE (`POST /api/tasks`, `GET /api/tasks`, `GET /api/tasks/{id}`, `POST /api/tasks/{id}/cancel`, `GET /api/tasks/{id}/events`, `GET /api/tasks/{id}/changes`, `GET /api/tasks/{id}/tests`, `GET /api/tasks/{id}/pull-request`).
  - Evaluation & Benchmarking (`GET /api/eval/dataset`, `GET /api/eval/metrics`) computing metrics strictly from actual database runs.
  - Health, readiness, and live dashboard summary (`GET /api/health`, `GET /api/health/ready`, `GET /api/dashboard/summary`).
- **End-to-End Autonomous Pipeline (`backend/repository/`, `backend/agents/`, `backend/sandbox/`, `backend/github/`, `backend/eval/`)**:
  - Safe cloning, AST/import graph analysis, relevant-file retrieval, and prompt-injection delimiters.
  - LangGraph `StateGraph`: `analyze_repository -> plan_implementation -> generate_code -> run_tests (repair <= 3) -> review_code -> create_pull_request`.
  - Ephemeral non-root Docker sandbox (`--network none`, `--cap-drop=ALL`, `--read-only`, CPU/memory/PID bounds, timeout cleanup, fail-closed host protection).
  - `CodeReviewAgent` with deterministic static security checks + structured AI review.
  - `GitBranchManager` and `GitHubPullRequestClient` (human approval always required; never auto-merges).
  - `task_runner.py` & Redis worker (`backend/worker/main.py`) persisting all runs, diffs, test reports, token usage, and PRs.
- **Next.js Frontend (`frontend/`)**:
  - Landing Page (`/`), Dashboard (`/dashboard`), Repositories & Issues (`/repositories`), Task Execution Timeline with Live SSE (`/tasks/[id]`), Code Changes Diff Viewer (`/tasks/[id]/changes`), Pull Request Details (`/tasks/[id]/pull-request`), Evaluation & Benchmarks (`/evaluation`), and Settings (`/settings`).

---

## Local Development Setup

### Option A: Full Stack with Docker Compose (Recommended)
1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL, Redis, FastAPI backend, Redis worker, and Next.js frontend:
   ```bash
   docker compose up --build
   # Or on systems with standalone docker-compose:
   docker-compose up --build
   ```
3. Open:
   - Frontend: `http://localhost:3000`
   - Dashboard: `http://localhost:3000/dashboard`
   - Backend Swagger Docs: `http://localhost:8000/docs`
   - Health Check: `http://localhost:8000/api/health`

### Option B: Running Backend & Frontend Directly (Local Dev)

#### Backend (`backend/`)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn main:app --reload --port 8000
```

#### Frontend (`frontend/`)
```bash
cd frontend
npm install
npm run dev
```

---

## Running Tests & Quality Checks

### Backend
```bash
ruff check backend tests
pytest tests
```

### Frontend
```bash
cd frontend
npm run lint
npx tsc --noEmit
npm test
```
