"""Script to send test tasks to ARQ queue."""

import asyncio
import logging
from arq import create_pool
from arq.connections import RedisSettings

from app.core.config import settings
from app.workers.tasks import process_document_task, complex_rag_query_task

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def send_test_document_task():
    """Send test document processing task."""
    redis_settings = RedisSettings.from_url(settings.redis_url)
    pool = await create_pool(redis_settings)

    # Create test document content
    test_content = b"This is a test document content for HR Assistant."

    # Send task
    job = await pool.enqueue_job(
        "process_document_task",
        document_id="123e4567-e89b-12d3-a456-426614174000",
        user_id="123e4567-e89b-12d3-a456-426614174001",
        filename="test.txt",
        file_content=test_content.hex(),
    )

    logger.info(f"Task sent with job_id: {job.job_id}")

    # Wait for result
    result = await job.result(timeout=60)
    logger.info(f"Task result: {result}")

    await pool.close()


async def send_test_rag_task():
    """Send test RAG query task."""
    redis_settings = RedisSettings.from_url(settings.redis_url)
    pool = await create_pool(redis_settings)

    # Send task
    job = await pool.enqueue_job(
        "complex_rag_query_task",
        user_id="123e4567-e89b-12d3-a456-426614174001",
        query="What are the company policies?",
        history_limit=5,
    )

    logger.info(f"RAG task sent with job_id: {job.job_id}")

    # Wait for result
    result = await job.result(timeout=120)
    logger.info(f"RAG task result: {result}")

    await pool.close()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "document":
        asyncio.run(send_test_document_task())
    else:
        asyncio.run(send_test_rag_task())