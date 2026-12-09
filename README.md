# DevPilot — Autonomous AI Software Engineering Agent

**Your Autonomous AI Software Engineering Teammate.**  
DevPilot connects to GitHub repositories, analyzes issues, generates structured implementation plans, edits code with workspace-scoped tools, runs tests inside isolated Docker containers, performs bounded self-repair and security-checked code review, and opens human-reviewable Pull Requests.

---

## Why DevPilot Exists (Problem → Solution)

Most AI coding tools either act as stateless chat assistants or execute generated code unsafely on the developer's machine. DevPilot is engineered as a **production-oriented developer platform** that treats the entire *Issue → Code → Test → Review → PR* lifecycle as a deterministic, observable, sandboxed state machine:

- **Relevant-file retrieval instead of context dumping**: Uses file-tree inspection, AST/import graphs, and keyword scoring so large repositories never overflow LLM context limits.
- **Controlled workspace tools**: The Coding Agent can only inspect and modify files inside an isolated task directory through validated tool calls.
- **Fail-closed Docker sandboxing**: Repository tests execute inside ephemeral non-root containers (`--network none`)—never on the backend or worker host.
- **Bounded self-repair**: Failing tests feed structured failure logs back to the Coding Agent for up to **3 repair attempts**, preventing infinite loops.
- **Human-in-the-loop gate**: Deterministic static security rules + AI review validate diffs before opening a Pull Request, and DevPilot **never auto-merges** PRs.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 15, TypeScript, Tailwind CSS v4, TanStack React Query, Lucide Icons, Vitest |
| **Backend API** | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Structlog, OpenTelemetry |
| **AI Orchestration** | LangGraph (`StateGraph`), OpenAI / OpenAI-compatible REST & Google Gemini REST (`generateContent`), Structured JSON + Tool Calling |
| **Data & Queue** | PostgreSQL 16 (SQLite supported for local dev/tests), Redis 7 (task queue + Pub/Sub) |
| **Execution Sandbox** | Docker (`python:3.12-slim` non-root runner image, CPU/memory/PID/timeout bounds) |
| **Quality & Testing** | Pytest (34 backend tests), Ruff, Vitest (5 frontend tests), ESLint, TypeScript `tsc` |

---

## System Architecture

```text
+-----------------------------------------------------------------------+
|                    Next.js Dashboard (Port 3000)                      |
|  Landing | Dashboard | Repos & Issues | Task SSE | Diff | PR | Eval   |
+----------------------------------+------------------------------------+
                                   | REST + SSE (/api/tasks/{id}/events)
                                   v
+-----------------------------------------------------------------------+
|                    FastAPI Modular Monolith (Port 8000)               |
|  GitHub OAuth | Repo Manager | Task Manager | Eval Metrics | Health   |
+-----------------+----------------------------------+------------------+
                  |                                  |
                  v                                  v
+----------------------------------+  +---------------------------------+
|      PostgreSQL / SQLite         |  |            Redis 7              |
|  Users, Repos, Tasks, AgentRuns, |  |  Task Queue (BLPOP/RPUSH)       |
|  CodeChanges, TestResults, PRs   |  |  + Pub/Sub Live Event Stream    |
+----------------------------------+  +----------------+----------------+
                                                       |
                                                       v
                                      +---------------------------------+
                                      |   Background Worker (worker/)   |
                                      |   LangGraph Agent StateGraph    |
                                      +----------------+----------------+
                                                       |
                  +------------------------------------+----------------+
                  |                                                     |
                  v                                                     v
+----------------------------------+  +---------------------------------+
|    LangGraph Workflow Nodes      |  |    Ephemeral Docker Sandbox     |
| 1. Repository Analyzer           |  | - UID 10001 (non-root)          |
| 2. Planner Agent (JSON Schema)   |  | - --network none                |
| 3. Coding Agent (Scoped Tools)   |  | - --cap-drop=ALL, --read-only   |
| 4. Testing Agent (Repair <= 3)   |  | - CPU / Memory / PID / Timeout  |
| 5. Code Review Agent + Static    |  | - No docker.sock mounted        |
| 6. GitHub Branch & PR Agent      |  +---------------------------------+
+----------------------------------+
```

**Design choice (Modular Monolith + Separate Worker):** Keeps API handling, database state, and auth in one cohesive FastAPI service while isolating long-running AI agent execution and Docker container orchestration in `backend/worker/main.py`—avoiding premature microservices or Kubernetes overhead.

---

## LangGraph Agent Pipeline (Step-by-Step)

Defined in [backend/agents/graph.py](backend/agents/graph.py) and [backend/agents/state.py](backend/agents/state.py):

1. **Repository Analyzer** ([backend/repository/](backend/repository/))
   - `clone.py`: Validates HTTPS GitHub URLs (`validate_github_repo_url`), clones shallowly with non-interactive git flags, and isolates each task in its own workspace directory.
   - `file_tree.py`: Builds the file tree (skipping `.git`, `node_modules`, `.venv`, and escaping symlinks), counts languages, detects dependencies/frameworks (`pyproject.toml`, `requirements*.txt`, `package.json`), entry points, and test directories.
   - `code_search.py`: Constructs an AST-based Python + regex JS/TS import graph and scores files using path matches, symbol frequencies, 1-hop import propagation, and test-file affinity to retrieve only the top relevant files.
   - `analyzer.py`: Wraps untrusted issue text and repository code in `<untrusted_data>` delimiters (`sanitize_untrusted_text`) to mitigate prompt injection.

2. **Planner Agent** ([backend/agents/planner.py](backend/agents/planner.py))
   - Consumes the sanitized issue + retrieved context and returns a Pydantic-validated `ImplementationPlan` JSON (`problem_description`, `root_cause_hypothesis`, `implementation_steps`, `files_to_modify`, `tests_to_create_or_update`, `potential_risks`).

3. **Coding Agent** ([backend/agents/coder.py](backend/agents/coder.py) & [backend/agents/tools.py](backend/agents/tools.py))
   - Executes a multi-turn LLM tool-calling loop restricted strictly to 6 workspace-scoped tools (`list_files`, `read_file`, `search_code`, `write_file`, `edit_file`, `inspect_diff`).
   - All paths pass through `resolve_safe_path`, blocking `..` traversal, absolute host paths, escaping symlinks, and `.git/` writes.

4. **Testing Agent & Bounded Self-Repair Loop** ([backend/agents/tester.py](backend/agents/tester.py), [backend/sandbox/](backend/sandbox/))
   - `detect_test_framework` identifies `pytest`, `vitest`, `jest`, or `none` (skipping `pytest` cleanly on JS/TS repos without test suites so false failures don't trigger unnecessary repair loops).
   - `DockerManager` executes tests inside `devpilot-sandbox:latest` and `parse_pytest_output` extracts pass/fail counts and failing test names.
   - **Conditional routing**: If tests fail and `repair_attempts < 3`, routes back to `CodingAgent` with the captured failure logs. Stops cleanly after 3 repair attempts.

5. **Code Review Agent** ([backend/agents/reviewer.py](backend/agents/reviewer.py))
   - Runs **deterministic static security checks** on the unified diff (`ghp_`/`sk-` secret patterns, `shell=True`, `os.system`, `eval`/`exec`) before invoking AI-assisted review (`CodeReviewResult`: `approved`, `issues`, `severity`, `summary`, `suggestions`). Any static security hit automatically blocks PR creation.

6. **GitHub Branch & PR Agent** ([backend/github/branches.py](backend/github/branches.py), [backend/github/pull_requests.py](backend/github/pull_requests.py))
   - Creates `devpilot/issue-<num>-<short_id>`, commits changes, pushes via authenticated remote without leaving tokens in `.git/config` or logs, and opens a GitHub Pull Request containing modified files, sandbox test counts, AI review summary, and an explicit human-approval notice.

---

## Security & Isolation Architecture

| Threat / Risk | Mitigation Implemented in DevPilot |
| :--- | :--- |
| **Arbitrary code execution on host** | Tests run only inside ephemeral Docker containers (`--user 10001:10001`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=128m`). If Docker is down, `DockerManager` fails closed (`docker_unavailable`) rather than falling back to host execution. |
| **Network exfiltration / SSRF from tests** | `--network none` disables all container networking; `/var/run/docker.sock` is never mounted into execution containers. |
| **Fork bombs / hung test suites** | `--cpus`, `--memory`, `--memory-swap`, `--pids-limit 128`, and wall-clock timeout with forced `docker rm -f` cleanup. |
| **Path traversal by LLM tools** | `resolve_safe_path` resolves symlinks and enforces containment within `workspace_root`; `.git` writes are blocked. |
| **Prompt injection via issues/READMEs** | `sanitize_untrusted_text` isolates untrusted text inside `<untrusted_data>` tags and neutralizes common control-override patterns. |
| **Token & secret leakage** | GitHub OAuth tokens are encrypted at rest with **Fernet** (`TokenEncryptor`), session cookies/tokens use HMAC-SHA256, and `redact_secrets_processor` strips tokens (`ghp_`, `gho_`, `api_key`, etc.) from structured JSON logs. |
| **Unreviewed autonomous merges** | DevPilot only opens PRs and never calls GitHub merge APIs. |

For multi-tenant production hardening with **gVisor (`runsc`)** or **Firecracker**, see [docs/SANDBOX_SECURITY.md](docs/SANDBOX_SECURITY.md).

---

## Real-Time Streaming, Evaluation & Observability

- **Live SSE Updates**: `task_runner.py` publishes node transitions (`cloning`, `analyzing`, `planning`, `coding`, `testing`, `reviewing`, `github_pr`) to Redis Pub/Sub; `GET /api/tasks/{id}/events` streams them to the frontend (`useTaskEvents` `EventSource` hook) to refresh React Query state in real time.
- **Rate-Limit Resilience**: `LLMClient._post_with_retry` applies exponential backoff on `HTTP 429` / `503` responses (supporting OpenAI, OpenAI-compatible endpoints, and Gemini).
- **Evaluation Module (`backend/eval/`)**: Tracks issue resolution rate, test pass rate, PR creation rate, repair success rate, average execution duration, token consumption, and estimated cost strictly from actual persisted DB records (`GET /api/eval/metrics`) across a sample dataset (`GET /api/eval/dataset`).
- **Observability**: Structured JSON logs (`structlog`) with `X-Request-ID` tracing middleware and OpenTelemetry `TracerProvider` initialization ([telemetry.py](backend/app/core/telemetry.py)).

---

## Project Structure

```text
devpilot/
├── frontend/                  # Next.js 15 App Router + TypeScript + Tailwind v4
│   ├── src/app/               # /, /dashboard, /repositories, /evaluation, /settings, /tasks/[id]/*
│   ├── src/components/        # SiteHeader, ThemeToggle (light-dark() + <meta color-scheme>), UI primitives
│   ├── src/hooks/             # React Query hooks + EventSource SSE hook
│   ├── src/services/          # Typed REST client
│   └── __tests__/             # Vitest + Testing Library specs
├── backend/
│   ├── app/
│   │   ├── api/               # health, auth, repositories, tasks (+ SSE), dashboard, eval
│   │   ├── core/              # config, logging (secret redaction), security (Fernet/HMAC), telemetry, errors
│   │   ├── database/          # SQLAlchemy engine & sessions
│   │   ├── models/            # 7 ORM tables: users, repositories, tasks, agent_runs, code_changes, test_results, pull_requests
│   │   ├── schemas/           # Pydantic v2 contracts
│   │   └── services/          # task_runner.py bridging LangGraph <-> DB <-> Redis
│   ├── agents/                # LLMClient, WorkspaceTools, Planner, Coder, Tester, Reviewer, StateGraph
│   ├── repository/            # clone.py, file_tree.py, code_search.py, analyzer.py
│   ├── sandbox/               # docker_manager.py, executor.py
│   ├── github/                # auth.py, issues.py, branches.py, pull_requests.py
│   ├── eval/                  # dataset.py, metrics.py
│   ├── worker/                # Redis queue worker entrypoint
│   └── alembic/               # Initial schema migration (0001_initial_schema)
├── docker/sandbox.Dockerfile  # Non-root isolated test execution image
├── tests/                     # Backend unit & integration tests (34 tests)
├── docs/                      # ARCHITECTURE.md, IMPLEMENTATION_PLAN.md, API.md, SANDBOX_SECURITY.md
├── docker-compose.yml         # Postgres 16, Redis 7, Backend, Worker, Frontend
└── .env.example
```

---

## Local Development Setup

### 1. Configure Environment
```bash
cp .env.example .env
```
In `.env`:
- Generate `SECRET_KEY` and `TOKEN_ENCRYPTION_KEY`:
  ```bash
  backend/.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
  backend/.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- Configure GitHub OAuth (`GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI=http://localhost:3000/api/auth/callback`)—or omit them to use the clearly labeled **Local Demo Mode**.
- Configure an LLM provider (`LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-2.5-flash`, `GEMINI_API_KEY=AIza...` or `LLM_PROVIDER=openai`, `OPENAI_API_KEY=sk-...`).

### 2. Build the Sandbox Image (Docker Desktop required)
```bash
docker build -f docker/sandbox.Dockerfile -t devpilot-sandbox:latest .
```

### 3. Run Locally (Recommended on Mac: Redis in Docker + Backend, Worker, Frontend)
```bash
# Start Redis in Docker
docker-compose up -d redis

# Terminal 1: FastAPI Backend (port 8000)
cd backend && .venv/bin/uvicorn main:app --reload --port 8000

# Terminal 2: Background Worker
cd backend && .venv/bin/python worker/main.py

# Terminal 3: Next.js Frontend (port 3000)
cd frontend && npm run dev
```
*(Or run the entire Compose stack with `docker-compose up --build`.)*

---

## Automated Tests & Quality Checks

```bash
# Backend lint & test suite (34 tests)
backend/.venv/bin/ruff check --config backend/pyproject.toml backend tests
backend/.venv/bin/pytest -c backend/pyproject.toml tests -v

# Frontend typecheck, lint, unit tests (5 tests) & build
cd frontend
npx tsc --noEmit
npm run lint
npm test
npm run build
```

---

## Interview Prep Cheat Sheet (Quick Review)

- **Q: Why LangGraph instead of a single LLM prompt?**  
  A: Issue resolution needs stateful branching (e.g., conditional self-repair up to 3 attempts after test failure, blocking PR creation if static security checks fail), per-node telemetry (`AgentRun`), and deterministic state persistence between steps.
- **Q: How do you prevent blowing up the LLM context window on large repos?**  
  A: `RepositoryAnalyzer` never sends the whole repo. It builds a bounded file tree, parses Python AST and JS/TS imports into a dependency graph, and ranks files via keyword + path + 1-hop import propagation (`retrieve_relevant_files`).
- **Q: How is untrusted code isolated?**  
  A: `DockerManager` runs tests as UID `10001` with `--network none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--pids-limit 128`, CPU/RAM limits, no `docker.sock`, timeout container removal (`docker rm -f`), and fail-closed refusal to run on the host.
- **Q: How do you defend against prompt injection from GitHub issues or repo files?**  
  A: `sanitize_untrusted_text` wraps all issue/repo content in `<untrusted_data>` delimiters and neutralizes override directives; tool execution is restricted to `WorkspaceTools` (`resolve_safe_path`), with zero arbitrary shell tools exposed to the LLM.
- **Q: How are real-time UI updates delivered?**  
  A: `task_runner.py` publishes node updates to Redis Pub/Sub, `GET /api/tasks/{id}/events` streams SSE frames (with DB polling fallback), and the Next.js `useTaskEvents` hook invalidates React Query caches on arrival.
- **Q: What happens if a target repo has no automated tests?**  
  A: `detect_test_framework` detects `pytest`, `vitest`, `jest`, or `none`. When a JS/TS repo has no `test` script, `SandboxExecutor` avoids false `pytest` failures (exit code 5) and logs the skipped test step cleanly rather than triggering wasted repair loops.

---

## Documentation Index

- [Architecture & Module Boundaries](docs/ARCHITECTURE.md)
- [REST & SSE API Reference](docs/API.md)
- [Incremental Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Sandbox Security & gVisor/Firecracker Guide](docs/SANDBOX_SECURITY.md)
- [Contributing Guide](CONTRIBUTING.md)
