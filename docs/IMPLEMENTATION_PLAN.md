# DevPilot Implementation Plan

## Vision & Scope
Build **DevPilot**, an Autonomous AI Software Engineering Agent that connects to GitHub repositories, analyzes issues, plans implementations, edits code with controlled tools, executes tests inside isolated Docker containers, performs bounded self-repair and AI-assisted code review, and opens human-reviewable Pull Requests.

## Incremental Delivery Phases

### Phase 1: Foundation, Project Structure, Database, Docker & Initial Dashboard (Current)
- Define architecture, API contract, and developer contribution guidelines.
- Create modular monolith layout (`backend/`, `frontend/`, `docker/`, `tests/`, `docs/`).
- Implement FastAPI backend with Pydantic v2 configuration, structured logging, error handlers, OpenTelemetry-ready middleware, and `/api/health` + `/api/health/ready` endpoints.
- Implement SQLAlchemy 2.0 ORM models (`users`, `repositories`, `tasks`, `agent_runs`, `code_changes`, `test_results`, `pull_requests`) and Alembic migration setup.
- Configure `docker-compose.yml` (PostgreSQL 16, Redis 7, Backend API, Background Worker, Frontend) with Apple Silicon (`arm64`) compatibility.
- Build Next.js + TypeScript + Tailwind CSS frontend with dark-first adaptive theming (`dark` default, `light` and `system` support), Landing Page (`/`), and initial Dashboard (`/dashboard`) wired to live backend health/stats endpoints.
- Add backend unit/integration tests (`pytest`) and frontend component/page tests (`vitest`) + `ruff` lint checks.

### Phase 2: GitHub OAuth & Repository / Issue Management
- Implement GitHub OAuth flow (`POST /api/auth/github`, `GET /api/auth/callback`, `GET /api/auth/me`) with Fernet-encrypted token storage at rest.
- Implement repository connection & validation (`GET /api/repositories`, `POST /api/repositories/connect`, `GET /api/repositories/{id}`).
- Fetch and filter open GitHub issues (`GET /api/repositories/{id}/issues`) with clearly labeled local demo mode when GitHub credentials are absent.
- Build Repository Management UI (`/repositories`) and Settings UI (`/settings`).

### Phase 3: Repository Cloning & Codebase Analyzer
- Implement safe `git clone` with URL allowlisting, shallow depth option, and workspace isolation.
- Implement `file_tree.py`, `code_search.py`, and `analyzer.py` (language detection, framework/dependency parsing, entry points, test directory detection, import graph analysis, and keyword/import-based relevant-file retrieval).
- Sanitize repository content and issue payloads as untrusted input to mitigate prompt injection.

### Phase 4: LangGraph Workflow, Planner & Coding Agents
- Define `AgentState` and LangGraph state machine (`backend/agents/graph.py`).
- Implement `PlannerAgent` with structured JSON output (problem description, root cause hypothesis, implementation steps, target files, test plan, risks).
- Implement `CodingAgent` with strictly scoped workspace tools (`list_files`, `read_file`, `search_code`, `write_file`, `edit_file`, `inspect_diff`) blocking path traversal.
- Support OpenAI-compatible and Gemini LLM providers.

### Phase 5: Isolated Docker Sandbox & Self-Repair Loop
- Build `docker/sandbox.Dockerfile` running as non-root user with no network (`--network=none`), dropped capabilities, read-only root filesystem where applicable, CPU/memory limits, timeout enforcement, and zero Docker socket mounts.
- Implement `TestAgent` (framework detection, pytest/test runner execution, stdout/stderr capture, structured pass/fail parsing).
- Implement bounded self-repair loop (max 3 attempts) routing test failure diagnostics back to `CodingAgent`.

### Phase 6: Code Review Agent & GitHub PR Agent
- Implement `CodeReviewAgent` returning structured JSON (`approved`, `issues`, `severity`, `summary`, `suggestions`) plus deterministic static checks.
- Implement `GitHubPRAgent` to create feature branch, commit, push, and open a PR with test report, diff summary, and review summary. Never auto-merge.
- Build Task Execution timeline (`/tasks/[id]`), Code Changes diff viewer (`/tasks/[id]/changes`), and PR Details page (`/tasks/[id]/pull-request`).

### Phase 7: Real-Time SSE Streaming, Evaluation Module & Hardening
- Implement Redis pub/sub -> FastAPI SSE endpoint (`GET /api/tasks/{id}/events`) and task cancellation (`POST /api/tasks/{id}/cancel`).
- Implement `backend/eval/` benchmarking suite tracking issue resolution rate, test pass rate, PR creation rate, execution time, repair success rate, token usage, and estimated cost across curated sample issues.
- Full integration tests, OpenTelemetry exporter wiring, and production isolation guide (gVisor / Firecracker).
