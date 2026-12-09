"""Background worker entrypoint for processing queued DevPilot agent tasks."""

import signal
import sys
import time
from pathlib import Path

# Allow running `python worker/main.py` from backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.services.task_runner import execute_task  # noqa: E402
from redis import Redis  # noqa: E402
from redis.exceptions import RedisError  # noqa: E402

TASK_QUEUE_KEY = "devpilot:tasks:queue"


def run_worker() -> None:
    """Poll Redis task queue and execute tasks through the LangGraph pipeline."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("worker.main")

    running = True

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal running
        logger.info("worker_shutdown_signal", signal=signum)
        running = False

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info("devpilot_worker_started", queue=TASK_QUEUE_KEY)
    client = Redis.from_url(settings.redis_url, decode_responses=True)

    try:
        while running:
            try:
                item = client.blpop(TASK_QUEUE_KEY, timeout=2)
                if item is None:
                    continue
                _queue, task_id = item
                logger.info("worker_received_task", task_id=task_id)
                with SessionLocal() as db:
                    execute_task(task_id, db=db, settings=settings)
            except RedisError as exc:
                logger.warning("worker_redis_unavailable", error=str(exc))
                time.sleep(3)
    finally:
        client.close()
        logger.info("devpilot_worker_stopped")


if __name__ == "__main__":
    run_worker()
