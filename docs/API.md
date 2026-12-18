# DevPilot API Reference

Base URL: `http://localhost:8000`

## Health & Platform
- `GET /api/health` — Liveness probe returning service metadata and integration flags (`github_configured`, `llm_configured`).
- `GET /api/health/ready` — Readiness probe verifying database and Redis connectivity.
- `GET /api/dashboard/summary` — Aggregated counts of connected repositories and task states (`total_repositories`, `total_tasks`, `completed_tasks`, `failed_tasks`, `running_tasks`, `recent_tasks`).

## Authentication
- `POST /api/auth/github` — Initiate GitHub OAuth flow or issue a local demo session.
- `GET /api/auth/callback` — Exchange OAuth code, encrypt GitHub access token at rest, and issue a session token.
- `GET /api/auth/me` — Return the authenticated user profile (never exposes access tokens).

## Repositories & Issues
- `GET /api/repositories` — List connected repositories for the authenticated user.
- `POST /api/repositories/connect` — Validate GitHub HTTPS URL and connect a repository (or demo repo).
- `GET /api/repositories/{id}` — Retrieve repository details.
- `GET /api/repositories/{id}/issues` — Fetch and filter repository issues (`q`, `label`, `state`).

## Tasks & Execution
- `POST /api/tasks` — Create and enqueue an autonomous issue-resolution task.
- `GET /api/tasks` — List tasks for the current user's repositories.
- `GET /api/tasks/{id}` — Get task details and node execution timeline (`agent_runs`).
- `POST /api/tasks/{id}/cancel` — Request cancellation of a pending or running task.
- `GET /api/tasks/{id}/events` — Server-Sent Events (SSE) stream for real-time task updates.
- `GET /api/tasks/{id}/changes` — List modified, added, and deleted files with unified diffs.
- `GET /api/tasks/{id}/tests` — Retrieve sandbox test run summaries and execution logs.
- `GET /api/tasks/{id}/pull-request` — Retrieve Pull Request metadata and code review summary.

## Evaluation
- `GET /api/eval/dataset` — List curated sample issues used for benchmarking.
- `GET /api/eval/metrics` — Compute agent metrics (resolution rate, test pass rate, PR rate, average duration, repair success rate, token usage, estimated cost) strictly from persisted runs.
