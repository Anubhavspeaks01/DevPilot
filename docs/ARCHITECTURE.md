# DevPilot System Architecture

## 1. Architectural Style
DevPilot uses a **modular monolith** backed by a separate **background worker** and an isolated **Docker test sandbox**. This avoids premature microservices or Kubernetes complexity while preserving strict module boundaries for two-developer parallel work.

```
+-------------------------------------------------------------------+
|                     Next.js Frontend (Port 3000)                  |
|  Landing | Dashboard | Repositories | Task Timeline | Diff | PR   |
+---------------------------------+---------------------------------+
                                  | REST + SSE (EventSource)
                                  v
+-------------------------------------------------------------------+
|                     FastAPI Backend (Port 8000)                   |
|  Auth & GitHub | Repo Manager | Task Manager | SSE Event Stream   |
+----------------+----------------------------------+---------------+
                 |                                  |
                 v                                  v
+--------------------------------+   +------------------------------+
|     PostgreSQL 16 (5432)       |   |       Redis 7 (6379)         |
|  Users, Repos, Tasks, Runs,    |   |  Task Queue + Pub/Sub Events |
|  CodeChanges, Tests, PRs       |   +--------------+---------------+
+--------------------------------+                  |
                                                    v
                                     +------------------------------+
                                     |      Background Worker       |
                                     |  LangGraph Agent Pipeline    |
                                     +--------------+---------------+
                                                    |
                 +----------------------------------+--------------------+
                 |                                                       |
                 v                                                       v
+--------------------------------+                      +---------------------------------+
|  LangGraph Workflow Nodes      |                      |  Docker Sandbox (Ephemeral)     |
|  1. Repository Analyzer        |                      |  - Non-root UID 10001           |
|  2. Planner Agent              |  --- Runs tests ---> |  - --network=none               |
|  3. Coding Agent (scoped tools)|                      |  - CPU/Memory/PID limits        |
|  4. Testing Agent (repair<=3)  |                      |  - Timeout enforced             |
|  5. Code Review Agent          |                      |  - No Docker socket mounted     |
|  6. GitHub PR Agent            |                      +---------------------------------+
+--------------------------------+
```

## 2. Module Boundaries (2-Developer Ownership)
- **Developer 1 (AI & Execution Engine)**:
  - `backend/repository/`: Cloning, file tree, dependency/import analysis, relevant-file retrieval.
  - `backend/agents/`: LangGraph state, graph orchestration, Planner, Coding, Testing, Reviewer agents.
  - `backend/sandbox/`: Ephemeral Docker container lifecycle and test output parsers.
  - `backend/eval/`: Benchmarking datasets and telemetry-backed agent metrics.
- **Developer 2 (Platform, API, Data & UI)**:
  - `frontend/`: Next.js App Router pages, UI components, React Query hooks, SSE stream consumer.
  - `backend/app/`: FastAPI routers, auth middleware, Pydantic schemas, SQLAlchemy models, Alembic migrations.
  - `backend/github/`: OAuth integration, repository & issue fetching, branch/commit/PR REST client.
  - `backend/worker/` & `docker/`: Redis queue worker, Docker Compose, production deployment docs.

## 3. Security Model
1. **Execution Isolation**: Repository code and test suites never run directly on the FastAPI host or worker process; tests execute inside an ephemeral non-root Docker container with `--network=none`, bounded CPU/RAM, read-only rootfs, and strict timeouts.
2. **Production Sandboxing Path**: For multi-tenant production deployments, replace the standard `runc` Docker runtime with **gVisor (`runsc`)** or **Firecracker** microVMs (AWS Nitro / Kata Containers) for kernel-level isolation.
3. **Token Protection**: GitHub OAuth access tokens are encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`) and redacted from all structured logs and API responses.
4. **Prompt Injection Defense**: Repository source files, READMEs, and GitHub issue descriptions are wrapped as untrusted data delimiters in LLM prompts and never granted shell execution privileges.
5. **Tool Sandboxing**: Coding Agent file tools (`list_files`, `read_file`, `search_code`, `write_file`, `edit_file`, `inspect_diff`) normalize and verify paths against the cloned task workspace root, rejecting symlinks or `..` traversal outside the workspace.
6. **Human-in-the-Loop**: DevPilot opens Pull Requests with full test and review evidence, and **never** automatically merges PRs.

## 4. Database Schema Overview
- `users`: Authenticated developer accounts (`id`, `email`, `github_id`, `github_login`, `encrypted_access_token`, `created_at`).
- `repositories`: Connected GitHub repos (`id`, `user_id`, `github_repo_id`, `name`, `full_name`, `repository_url`, `default_branch`, `created_at`).
- `tasks`: Issue resolution jobs (`id`, `repository_id`, `issue_number`, `issue_title`, `issue_description`, `status`, `error_message`, `cancelled`, `created_at`, `updated_at`).
- `agent_runs`: Per-node execution trace (`id`, `task_id`, `node_name`, `status`, `input_summary`, `output_summary`, `started_at`, `completed_at`).
- `code_changes`: Diffs produced by the Coding Agent (`id`, `task_id`, `file_path`, `diff`, `change_type`, `summary`, `created_at`).
- `test_results`: Sandbox test runs (`id`, `task_id`, `attempt`, `total_tests`, `passed`, `failed`, `execution_logs`, `created_at`).
- `pull_requests`: Opened GitHub PR metadata (`id`, `task_id`, `pr_number`, `pr_url`, `branch_name`, `title`, `status`, `review_approved`, `review_summary`, `created_at`).
