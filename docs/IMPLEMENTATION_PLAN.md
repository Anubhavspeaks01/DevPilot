# DevPilot Roadmap & Milestones

## Core Scope
Build an autonomous GitHub issue-to-PR platform that connects to repositories, analyzes issues, plans implementations, edits code with controlled tools, runs tests inside isolated Docker containers, performs bounded self-repair and code review, and opens human-reviewable Pull Requests.

## Delivered Milestones

- [x] **Foundation & Infrastructure**: Modular monolith layout (`backend/`, `frontend/`, `docker/`, `tests/`, `docs/`), FastAPI health/readiness endpoints, SQLAlchemy 2.0 ORM models + Alembic initial migration, Docker Compose stack, and Next.js dashboard shell.
- [x] **GitHub OAuth & Repository Management**: OAuth flow with Fernet-encrypted token storage, HTTPS repository URL validation, open issue search/filtering, and local demo mode fallback.
- [x] **Repository Cloning & Codebase Analyzer**: Safe shallow `git clone`, file-tree & framework detection, Python AST + JS/TS import graph analysis, ranked relevant-file retrieval, and `<untrusted_data>` prompt-injection sanitization.
- [x] **LangGraph Workflow & Agents**: `StateGraph` orchestration, structured JSON `PlannerAgent`, `CodingAgent` with 6 workspace-scoped tools (`list_files`, `read_file`, `search_code`, `write_file`, `edit_file`, `inspect_diff`), and OpenAI-compatible / Gemini REST clients.
- [x] **Isolated Docker Sandbox & Self-Repair**: Non-root `devpilot-sandbox` runner (`--network none`, dropped capabilities, read-only rootfs, resource/timeout limits), framework detection (`pytest`, `vitest`, `jest`, or `none`), and bounded 3-attempt repair loop.
- [x] **Code Review & Pull Request Automation**: Deterministic static security rules + AI review, feature branch creation/commit/push, PR opening (never auto-merged), and Task Timeline / Diff Viewer / PR Details UI.
- [x] **Real-Time SSE & Evaluation**: Redis Pub/Sub SSE streaming (`/api/tasks/{id}/events`), task cancellation, real-run benchmark metrics (`/api/eval/metrics`), and automated backend/frontend test suites.

## Next Improvements
- Per-user multi-tenant scoping on dashboard summary and evaluation metrics endpoints.
- Bring-your-own-key (BYOK) encrypted LLM provider configuration from the Settings UI.
- Automatic workspace cleanup after terminal task states and Node.js test runtime inside the sandbox image.
