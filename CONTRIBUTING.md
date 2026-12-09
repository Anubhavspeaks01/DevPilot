# Contributing to DevPilot

DevPilot is structured for clean, parallel collaboration across AI Engineering and Platform Engineering.

## Developer Ownership Boundaries
- **AI / Agent Pipeline (`backend/agents/`, `backend/repository/`, `backend/sandbox/`, `backend/eval/`)**:
  - LangGraph state machine, prompt design, relevant-file retrieval, controlled workspace tools, Docker sandbox runner, and evaluation benchmarks.
- **Platform / Full-Stack (`frontend/`, `backend/app/`, `backend/github/`, `backend/worker/`, `docker/`)**:
  - Next.js dashboard, FastAPI endpoints, SQLAlchemy models & Alembic migrations, encrypted GitHub OAuth, Redis worker queue, and Docker Compose.

## Git Branching Conventions
- `main`: Always deployable; protected; requires PR review and passing CI checks.
- `feat/<area>-<short-description>`: New feature (e.g., `feat/agents-planner-node`, `feat/ui-diff-viewer`).
- `fix/<area>-<short-description>`: Bug fix (e.g., `fix/sandbox-timeout-cleanup`).
- `docs/<short-description>`: Documentation updates.

## Local Quality Checks
Before opening a Pull Request:
1. Backend linting: `ruff check backend tests`
2. Backend tests: `pytest tests`
3. Frontend typecheck & lint: `npm run lint` and `npx tsc --noEmit` in `frontend/`
4. Frontend tests: `npm test` in `frontend/`

## Security Rules for Contributors
- Never commit `.env` files, API keys, or GitHub tokens.
- Never execute repository code outside `backend/sandbox/`.
- Never auto-merge generated Pull Requests.
- Treat all repository files, READMEs, and issue text as untrusted input.
