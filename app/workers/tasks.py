"""ARQ background tasks for document processing and RAG queries."""

import json
import logging
from typing import Any, Dict, List
from uuid import UUID
from datetime import datetime

from arq import Retry
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.core.database import AsyncSessionLocal
from app.core.redis_client import redis_client
from app.models.document import Document, DocumentStatus
from app.services.document_processor import DocumentProcessor
from app.services.embedding_service import embedding_service
from app.services.qdrant_service import qdrant_service
from app.services.llm_service import llm_service
from app.services.rag_service import rag_service

logger = logging.getLogger(__name__)


async def process_document_task(ctx: Dict[str, Any], document_id: str, user_id: str, filename: str, file_content: str) -> Dict[str, Any]:
    """
    Process uploaded document: parse, chunk, embed, and store in Qdrant.

    Args:
        ctx: ARQ context
        document_id: Document ID
        user_id: User ID
        filename: Original filename
        file_content: File content as hex string

    Returns:
        Dict with processing results

    Raises:
        Retry: For retryable errors
    """
    logger.info(f"Processing document {document_id} for user {user_id}")

    # Convert hex string back to bytes
    content_bytes = bytes.fromhex(file_content)

    # Create async session for database operations
    async with AsyncSessionLocal() as db:
        try:
            # Update document status to PROCESSING
            await db.execute(
                update(Document)
                .where(Document.id == UUID(document_id))
                .values(status=DocumentStatus.PROCESSING)
            )
            await db.commit()

            # Initialize services
            await embedding_service.initialize()
            await qdrant_service.initialize()

            # Process document
            processor = DocumentProcessor(chunk_size=512, chunk_overlap=50)
            chunks = await processor.process_document(content_bytes, filename)

            if not chunks:
                raise ValueError("No text extracted from document")

            # Generate embeddings
            texts = [chunk["text"] for chunk in chunks]
            embeddings = await embedding_service.get_embeddings(texts)

            # Store in Qdrant
            points_count = await qdrant_service.add_points(
                user_id=UUID(user_id),
                document_id=UUID(document_id),
                chunks=chunks,
                embeddings=embeddings,
            )

            # Update document status to COMPLETED
            await db.execute(
                update(Document)
                .where(Document.id == UUID(document_id))
                .values(
                    status=DocumentStatus.COMPLETED,
                    qdrant_points_count=points_count,
                )
            )
            await db.commit()

            logger.info(f"Document {document_id} processed: {points_count} vectors created")

            return {
                "status": "completed",
                "points_count": points_count,
                "chunks_count": len(chunks),
            }

        except Exception as e:
            logger.error(f"Error processing document {document_id}: {e}")

            # Update document status to FAILED
            await db.execute(
                update(Document)
                .where(Document.id == UUID(document_id))
                .values(
                    status=DocumentStatus.FAILED,
                    error_message=str(e),
                )
            )
            await db.commit()

            # Retry for certain errors
            if "timeout" in str(e).lower() or "connection" in str(e).lower():
                raise Retry(defer=5, max_retries=3) from e

            raise


async def complex_rag_query_task(ctx: Dict[str, Any], user_id: str, query: str, history_limit: int = 5) -> Dict[str, Any]:
    """
    Complex RAG query with multiple iterations and reranking.

    Args:
        ctx: ARQ context
        user_id: User ID
        query: User query
        history_limit: Number of history messages to include

    Returns:
        Dict with answer and sources
    """
    logger.info(f"Processing complex RAG query for user {user_id}: {query[:50]}...")

    try:
        # Initialize services
        await rag_service.initialize()
        await llm_service.initialize()

        # Get chat history from Redis
        redis = await redis_client.get_redis()
        history_key = f"chat:history:{user_id}"
        history_messages = await redis.lrange(history_key, 0, history_limit - 1)

        history = []
        for msg in reversed(history_messages):
            try:
                history.append(json.loads(msg))
            except json.JSONDecodeError:
                continue

        formatted_history = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in history
        ]

        # First pass: search for relevant documents
        search_results = await rag_service.search(
            user_id=UUID(user_id),
            query=query,
            top_k=10,  # Get more results for reranking
        )

        # Rerank results (simple scoring based on score and relevance)
        reranked_results = sorted(search_results, key=lambda x: x["score"], reverse=True)
        top_results = reranked_results[:5]  # Keep top 5 after reranking

        # Build context from top results
        context_parts = []
        sources = []

        for i, result in enumerate(top_results, 1):
            context_parts.append(f"[Документ {i}]:\n{result['text']}")
            sources.append({
                "source_id": i,
                "score": result["score"],
                "document_id": result["document_id"],
                "metadata": result["metadata"],
            })

        context = "\n\n".join(context_parts) if context_parts else "Информация по запросу не найдена."

        # Generate response with LLM
        answer = await llm_service.generate_response(
            query=query,
            context=context,
            history=formatted_history,
        )

        # Save to Redis cache with 1 hour TTL
        cache_key = f"rag:result:{user_id}:{hash(query)}"
        result_data = {
            "answer": answer,
            "sources": sources,
            "timestamp": datetime.now().isoformat(),
        }
        await redis.setex(cache_key, 3600, json.dumps(result_data))

        # Save to chat history
        user_message = {"role": "user", "content": query, "timestamp": datetime.now().timestamp()}
        assistant_message = {"role": "assistant", "content": answer, "timestamp": datetime.now().timestamp()}

        await redis.lpush(history_key, json.dumps(assistant_message))
        await redis.lpush(history_key, json.dumps(user_message))
        await redis.ltrim(history_key, 0, 19)  # Keep last 20 messages

        logger.info(f"Complex RAG query completed for user {user_id}")

        return {
            "answer": answer,
            "sources": sources,
            "context_used": bool(context_parts),
        }

    except Exception as e:
        logger.error(f"Error in complex RAG query: {e}")
        raise


async def cleanup_expired_tasks(ctx: Dict[str, Any]) -> Dict[str, Any]:
    """
    Cleanup expired tasks from Redis.

    Args:
        ctx: ARQ context

    Returns:
        Dict with cleanup results
    """
    redis = await redis_client.get_redis()

    # Find and delete old task results
    pattern = "rag:result:*"
    keys = await redis.keys(pattern)

    deleted_count = 0
    for key in keys:
        ttl = await redis.ttl(key)
        if ttl <= 0:
            await redis.delete(key)
            deleted_count += 1

    logger.info(f"Cleaned up {deleted_count} expired tasks")

    return {"deleted_count": deleted_count}