# DevPilot API Documentation

Base URL: `http://localhost:8000`

## Health & Platform (Phase 1)
- `GET /api/health` — Liveness probe returning service metadata and version.
- `GET /api/health/ready` — Readiness probe checking database and Redis connectivity.
- `GET /api/dashboard/summary` — Aggregated counts of connected repositories and task statuses (`total_repositories`, `total_tasks`, `completed_tasks`, `failed_tasks`, `running_tasks`, `recent_tasks`).

## Authentication (Phase 2)
- `POST /api/auth/github` — Initiate GitHub OAuth flow.
- `GET /api/auth/callback` — Handle OAuth callback and issue session token.
- `GET /api/auth/me` — Return current authenticated user profile (never exposes GitHub access tokens).

## Repositories (Phase 2)
- `GET /api/repositories` — List connected repositories for current user.
- `POST /api/repositories/connect` — Validate URL and connect a GitHub repository.
- `GET /api/repositories/{id}` — Retrieve repository details.
- `GET /api/repositories/{id}/issues` — Fetch open GitHub issues with search/filter parameters.

## Tasks & Execution (Phase 4–7)
- `POST /api/tasks` — Enqueue a new autonomous issue-resolution task.
- `GET /api/tasks` — List tasks with status filtering.
- `GET /api/tasks/{id}` — Get task details and node execution timeline (`agent_runs`).
- `POST /api/tasks/{id}/cancel` — Request cancellation of a running task.
- `GET /api/tasks/{id}/events` — Server-Sent Events (SSE) stream for real-time task progress.
- `GET /api/tasks/{id}/changes` — List modified/added/deleted files and unified diffs.
- `GET /api/tasks/{id}/tests` — Retrieve sandbox test run summaries and execution logs.
- `GET /api/tasks/{id}/pull-request` — Retrieve created Pull Request metadata and review summary.

## Evaluation & Benchmarking (Phase 7)
- `GET /api/eval/dataset` — Return curated sample GitHub issues benchmark dataset.
- `GET /api/eval/metrics` — Compute and return real-run performance metrics (resolution rate, test pass rate, PR rate, average duration, repair rate, token usage, estimated cost).
