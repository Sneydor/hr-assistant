"""ARQ worker for background task processing."""

import asyncio
import logging
from typing import Dict, Any

from arq import create_pool, Worker
from arq.connections import RedisSettings

from app.core.config import settings
from app.workers.tasks import (
    process_document_task,
    complex_rag_query_task,
    cleanup_expired_tasks,
)

logger = logging.getLogger(__name__)

# Define worker functions
WORKER_FUNCTIONS = [
    process_document_task,
    complex_rag_query_task,
    cleanup_expired_tasks,
]


async def startup(ctx: Dict[str, Any]) -> None:
    """
    Worker startup hook.

    Args:
        ctx: Worker context
    """
    logger.info("Worker starting up...")
    ctx["startup_time"] = asyncio.get_event_loop().time()


async def shutdown(ctx: Dict[str, Any]) -> None:
    """
    Worker shutdown hook.

    Args:
        ctx: Worker context
    """
    logger.info("Worker shutting down...")


async def health_check(ctx: Dict[str, Any]) -> bool:
    """
    Worker health check.

    Args:
        ctx: Worker context

    Returns:
        bool: True if healthy
    """
    return True


class WorkerSettings:
    """ARQ worker settings."""

    # Redis connection settings
    redis_settings = RedisSettings.from_url(settings.redis_url)

    # Worker functions
    functions = WORKER_FUNCTIONS

    # Worker configuration
    max_jobs = 10  # Maximum concurrent jobs
    job_timeout = 300  # 5 minutes timeout
    keep_result = 3600  # Keep results for 1 hour
    poll_delay = 1  # Poll every second
    queue_name = "arq:queue"

    # Health check
    health_check_success_s = health_check

    # Hooks
    on_startup = startup
    on_shutdown = shutdown


async def start_worker() -> None:
    """Start ARQ worker."""
    logger.info("Starting ARQ worker...")
    worker = Worker(WorkerSettings)
    await worker.run()


def main() -> None:
    """Entry point for worker script."""
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Run worker
    asyncio.run(start_worker())


if __name__ == "__main__":
    main()