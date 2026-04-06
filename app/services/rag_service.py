from typing import List, Dict, Any, Optional
from uuid import UUID
import logging
from app.services.embedding_service import embedding_service
from app.services.qdrant_service import qdrant_service
from app.services.llm_service import llm_service

logger = logging.getLogger(__name__)


class RAGService:
    """
    Основной RAG сервис, объединяющий все компоненты:
    - Векторизация документов
    - Поиск по векторной БД
    - Генерация ответов через LLM
    """

    def __init__(self):
        self.initialized = False

    async def initialize(self):
        """Инициализация всех сервисов"""
        if self.initialized:
            return

        await embedding_service.initialize()
        await qdrant_service.initialize()
        await llm_service.initialize()

        self.initialized = True
        logger.info("RAG Service initialized")

    async def add_document(
            self,
            user_id: UUID,
            document_id: UUID,
            chunks: List[Dict[str, Any]]
    ) -> int:
        """
        Добавление документа в векторную БД

        Args:
            user_id: ID пользователя
            document_id: ID документа
            chunks: Список чанков документа

        Returns:
            int: Количество добавленных векторов
        """
        # Извлекаем тексты из чанков
        texts = [chunk["text"] for chunk in chunks]

        # Генерируем эмбеддинги
        embeddings = await embedding_service.get_embeddings(texts)

        # Добавляем в Qdrant
        points_count = await qdrant_service.add_points(
            user_id=user_id,
            document_id=document_id,
            chunks=chunks,
            embeddings=embeddings
        )

        return points_count

    async def search(
            self,
            user_id: UUID,
            query: str,
            top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Поиск релевантных чанков по запросу

        Args:
            user_id: ID пользователя
            query: Поисковый запрос
            top_k: Количество результатов

        Returns:
            List[Dict]: Список найденных чанков
        """
        # Генерируем эмбеддинг для запроса
        query_embedding = await embedding_service.get_embedding(query)

        # Ищем в Qdrant
        results = await qdrant_service.search(
            user_id=user_id,
            query_embedding=query_embedding,
            top_k=top_k
        )

        return results

    async def chat(
            self,
            user_id: UUID,
            query: str,
            history: Optional[List[Dict[str, str]]] = None,
            top_k: int = 5
    ) -> Dict[str, Any]:
        """
        Полный RAG-чат: поиск + генерация ответа

        Args:
            user_id: ID пользователя
            query: Запрос пользователя
            history: История диалога
            top_k: Количество используемых источников

        Returns:
            Dict: С ответом и источниками
        """
        # Ищем релевантные документы
        search_results = await self.search(user_id, query, top_k)

        # Формируем контекст из найденных результатов
        context_parts = []
        sources = []

        for i, result in enumerate(search_results, 1):
            context_parts.append(f"[Источник {i}]:\n{result['text']}")
            sources.append({
                "source_id": i,
                "score": result['score'],
                "document_id": result['document_id'],
                "metadata": result['metadata']
            })

        context = "\n\n".join(
            context_parts) if context_parts else "Информация по запросу не найдена в документах компании."

        # Генерируем ответ через LLM
        answer = await llm_service.generate_response(
            query=query,
            context=context,
            history=history
        )

        return {
            "answer": answer,
            "sources": sources,
            "context_used": bool(context_parts)
        }

    async def delete_document(self, user_id: UUID, document_id: UUID) -> int:
        """
        Удаление документа из векторной БД

        Args:
            user_id: ID пользователя
            document_id: ID документа

        Returns:
            int: Количество удаленных точек
        """
        return await qdrant_service.delete_document_points(user_id, document_id)


# Создаем глобальный экземпляр
rag_service = RAGService()