"""Chat and RAG endpoints."""

import json
import logging
from typing import List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from redis.asyncio import Redis

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    AsyncChatRequest,
    TaskResponse,
    TaskStatusResponse,
    ChatHistoryResponse,
    ChatHistoryMessage,
)
from app.api.deps import get_current_user, get_rag_service
from app.core.redis_client import get_redis
from app.models.user import User
from app.services.rag_service import RAGService
from app.workers.tasks import complex_rag_query_task

logger = logging.getLogger(__name__)
router = APIRouter()


class ChatHistoryManager:
    """Manager for chat history in Redis."""

    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self.max_history = 20

    def _get_history_key(self, user_id: UUID) -> str:
        """Get Redis key for user chat history."""
        return f"chat:history:{user_id}"

    async def add_message(
        self, user_id: UUID, role: str, content: str
    ) -> None:
        """
        Add a message to chat history.

        Args:
            user_id: User ID
            role: Message role (user/assistant)
            content: Message content
        """
        import time

        key = self._get_history_key(user_id)
        message = {
            "role": role,
            "content": content,
            "timestamp": time.time(),
        }

        # Add message to the left (newest first)
        await self.redis.lpush(key, json.dumps(message))

        # Keep only last N messages
        await self.redis.ltrim(key, 0, self.max_history - 1)

    async def get_history(
        self, user_id: UUID, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get chat history for user.

        Args:
            user_id: User ID
            limit: Maximum number of messages to return

        Returns:
            List of messages in chronological order (oldest first)
        """
        key = self._get_history_key(user_id)
        messages = await self.redis.lrange(key, 0, limit - 1)

        # Parse JSON and reverse to get chronological order
        history = []
        for msg in reversed(messages):
            try:
                history.append(json.loads(msg))
            except json.JSONDecodeError:
                logger.error(f"Failed to parse message: {msg}")

        return history

    async def clear_history(self, user_id: UUID) -> None:
        """Clear chat history for user."""
        key = self._get_history_key(user_id)
        await self.redis.delete(key)


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Synchronous RAG chat",
)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
    rag: RAGService = Depends(get_rag_service),
) -> ChatResponse:
    """
    Synchronous RAG chat request.

    Args:
        request: Chat request with query
        current_user: Current authenticated user
        redis: Redis client
        rag: RAG service instance

    Returns:
        ChatResponse: Generated answer with sources
    """
    # Get chat history
    history_manager = ChatHistoryManager(redis)
    history = await history_manager.get_history(
        current_user.id, request.history_limit
    )

    # Convert history to format expected by RAG
    formatted_history = [
        {"role": msg["role"], "content": msg["content"]}
        for msg in history
    ]

    # Generate response
    result = await rag.chat(
        user_id=current_user.id,
        query=request.query,
        history=formatted_history,
        top_k=5,
    )

    # Save to history
    await history_manager.add_message(
        current_user.id, "user", request.query
    )
    await history_manager.add_message(
        current_user.id, "assistant", result["answer"]
    )

    return ChatResponse(
        answer=result["answer"],
        sources=result["sources"],
    )


@router.post(
    "/chat/async",
    response_model=TaskResponse,
    summary="Asynchronous RAG chat",
)
async def async_chat(
    request: AsyncChatRequest,
    current_user: User = Depends(get_current_user),
) -> TaskResponse:
    """
    Asynchronous RAG chat request for complex queries.

    Args:
        request: Async chat request
        current_user: Current authenticated user

    Returns:
        TaskResponse: Task ID for polling
    """
    # Queue complex RAG task
    task = await complex_rag_query_task.kiq(
        user_id=str(current_user.id),
        query=request.query,
        history_limit=request.history_limit,
    )

    logger.info(
        f"Async chat task {task.job_id} queued for user {current_user.id}"
    )

    return TaskResponse(task_id=task.job_id)


@router.get(
    "/chat/tasks/{task_id}",
    response_model=TaskStatusResponse,
    summary="Get async task status",
)
async def get_task_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> TaskStatusResponse:
    """
    Get status of async RAG task.

    Args:
        task_id: Task ID
        current_user: Current authenticated user
        redis: Redis client

    Returns:
        TaskStatusResponse: Task status and result if completed
    """
    from arq.connections import ArqRedis

    # Create ARQ redis connection
    arq_redis = ArqRedis.from_url(await redis.connection_pool.connection_kwargs)

    # Get job status
    job = await arq_redis.get_job(task_id)

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )

    # Determine job status
    if job.status == "complete":
        result = job.result
        return TaskStatusResponse(
            task_id=task_id,
            status="completed",
            result=ChatResponse(**result) if result else None,
        )
    elif job.status == "failed":
        return TaskStatusResponse(
            task_id=task_id,
            status="failed",
            error=str(job.result) if job.result else "Unknown error",
        )
    else:
        return TaskStatusResponse(
            task_id=task_id,
            status="processing",
        )


@router.get(
    "/chat/history",
    response_model=ChatHistoryResponse,
    summary="Get chat history",
)
async def get_chat_history(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> ChatHistoryResponse:
    """
    Get user's chat history.

    Args:
        limit: Maximum number of messages to return
        current_user: Current authenticated user
        redis: Redis client

    Returns:
        ChatHistoryResponse: Chat history messages
    """
    from datetime import datetime

    history_manager = ChatHistoryManager(redis)
    history = await history_manager.get_history(current_user.id, limit)

    messages = []
    for msg in history:
        messages.append(
            ChatHistoryMessage(
                role=msg["role"],
                content=msg["content"],
                timestamp=datetime.fromtimestamp(msg["timestamp"]),
            )
        )

    return ChatHistoryResponse(messages=messages)


@router.delete(
    "/chat/history",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear chat history",
)
async def clear_chat_history(
    current_user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> None:
    """
    Clear user's chat history.

    Args:
        current_user: Current authenticated user
        redis: Redis client
    """
    history_manager = ChatHistoryManager(redis)
    await history_manager.clear_history(current_user.id)
    logger.info(f"Chat history cleared for user {current_user.id}")