from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, PointStruct
from typing import List, Dict, Any, Optional
from uuid import UUID, uuid4
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


class QdrantService:
    """
    Сервис для работы с векторной БД Qdrant
    Хранит эмбеддинги документов и обеспечивает поиск
    """

    def __init__(self):
        self.client = None
        self.collection_name = "company_knowledge"
        self.vector_size = 384  # Размерность для all-MiniLM-L6-v2 (для OpenAI - 1536)

    async def initialize(self):
        """Инициализация подключения к Qdrant и создание коллекции"""
        # Подключаемся к Qdrant
        self.client = QdrantClient(
            url=settings.qdrant_url,
            timeout=10
        )

        # Проверяем, существует ли коллекция
        collections = self.client.get_collections()
        collection_names = [c.name for c in collections.collections]

        if self.collection_name not in collection_names:
            # Определяем размерность вектора в зависимости от модели
            if settings.openai_api_key:
                self.vector_size = 1536  # OpenAI embedding dimension
            else:
                self.vector_size = 384  # all-MiniLM-L6-v2 dimension

            # Создаем коллекцию
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=self.vector_size,
                    distance=Distance.COSINE  # Используем косинусное расстояние
                )
            )
            logger.info(f"Created collection '{self.collection_name}' with size {self.vector_size}")
        else:
            logger.info(f"Collection '{self.collection_name}' already exists")

    async def add_points(
            self,
            user_id: UUID,
            document_id: UUID,
            chunks: List[Dict[str, Any]],
            embeddings: List[List[float]]
    ) -> int:
        """
        Добавление точек (векторов) в коллекцию

        Args:
            user_id: ID пользователя (для изоляции)
            document_id: ID документа
            chunks: Список чанков с текстом и метаданными
            embeddings: Список эмбеддингов для каждого чанка

        Returns:
            int: Количество добавленных точек
        """
        points = []

        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            point_id = str(uuid4())

            # Создаем точку
            point = PointStruct(
                id=point_id,
                vector=embedding,
                payload={
                    "user_id": str(user_id),
                    "document_id": str(document_id),
                    "chunk_index": i,
                    "text": chunk["text"],
                    "metadata": chunk["metadata"]
                }
            )
            points.append(point)

        # Добавляем точки в Qdrant
        if points:
            self.client.upsert(
                collection_name=self.collection_name,
                points=points
            )
            logger.info(f"Added {len(points)} points for document {document_id}")

        return len(points)

    async def search(
            self,
            user_id: UUID,
            query_embedding: List[float],
            top_k: int = 10,
            score_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """
        Поиск похожих документов по вектору

        Args:
            user_id: ID пользователя (фильтрация)
            query_embedding: Вектор запроса
            top_k: Количество результатов
            score_threshold: Порог релевантности

        Returns:
            List[Dict]: Список найденных результатов
        """
        # Создаем фильтр по user_id
        filter_condition = models.Filter(
            must=[
                models.FieldCondition(
                    key="user_id",
                    match=models.MatchValue(value=str(user_id))
                )
            ]
        )

        # Выполняем поиск
        search_result = self.client.search(
            collection_name=self.collection_name,
            query_vector=query_embedding,
            query_filter=filter_condition,
            limit=top_k,
            score_threshold=score_threshold
        )

        # Форматируем результаты
        results = []
        for point in search_result:
            results.append({
                "score": point.score,
                "text": point.payload.get("text", ""),
                "document_id": point.payload.get("document_id"),
                "metadata": point.payload.get("metadata", {}),
                "chunk_index": point.payload.get("chunk_index")
            })

        return results

    async def delete_document_points(self, user_id: UUID, document_id: UUID) -> int:
        """
        Удаление всех точек, связанных с документом

        Args:
            user_id: ID пользователя
            document_id: ID документа

        Returns:
            int: Количество удаленных точек
        """
        filter_condition = models.Filter(
            must=[
                models.FieldCondition(
                    key="user_id",
                    match=models.MatchValue(value=str(user_id))
                ),
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(value=str(document_id))
                )
            ]
        )

        # Получаем количество точек перед удалением
        points = self.client.scroll(
            collection_name=self.collection_name,
            scroll_filter=filter_condition,
            limit=10000
        )

        # Удаляем точки
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(filter=filter_condition)
        )

        deleted_count = len(points[0])
        logger.info(f"Deleted {deleted_count} points for document {document_id}")

        return deleted_count

    async def get_document_points_count(self, user_id: UUID, document_id: UUID) -> int:
        """Получение количества точек для документа"""
        filter_condition = models.Filter(
            must=[
                models.FieldCondition(
                    key="user_id",
                    match=models.MatchValue(value=str(user_id))
                ),
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(value=str(document_id))
                )
            ]
        )

        points = self.client.scroll(
            collection_name=self.collection_name,
            scroll_filter=filter_condition,
            limit=10000
        )

        return len(points[0])


# Создаем глобальный экземпляр
qdrant_service = QdrantService()