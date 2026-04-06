from typing import List
import logging
import asyncio
from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Сервис для генерации эмбеддингов (векторных представлений текста)
    Поддерживает sentence-transformers (локально) и OpenAI embeddings
    """

    def __init__(self):
        self.model = None
        self.use_openai = False
        self.initialized = False

    async def initialize(self):
        """Инициализация модели эмбеддингов"""
        if self.initialized:
            return

        # Проверяем, используем ли OpenAI
        if settings.openai_api_key:
            self.use_openai = True
            from openai import AsyncOpenAI
            self.openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
            logger.info("Using OpenAI embeddings")
        else:
            # Используем локальную модель sentence-transformers
            self.use_openai = False
            # Загружаем модель асинхронно
            await asyncio.to_thread(self._load_local_model)
            logger.info(f"Using local embedding model: {settings.embedding_model}")

        self.initialized = True

    def _load_local_model(self):
        """Загрузка локальной модели (синхронная операция)"""
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(settings.embedding_model)

    async def get_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Получение эмбеддингов для списка текстов

        Args:
            texts: Список текстов

        Returns:
            List[List[float]]: Список векторов
        """
        if not self.initialized:
            await self.initialize()

        if not texts:
            return []

        if self.use_openai:
            return await self._get_openai_embeddings(texts)
        else:
            return await self._get_local_embeddings(texts)

    async def _get_local_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Получение эмбеддингов через локальную модель"""
        # Запускаем в отдельном потоке, так как это CPU-интенсивная операция
        embeddings = await asyncio.to_thread(self.model.encode, texts)
        return embeddings.tolist()

    async def _get_openai_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Получение эмбеддингов через OpenAI API"""
        embeddings = []

        # OpenAI API может иметь лимиты, поэтому обрабатываем пакетами
        batch_size = 20
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            response = await self.openai_client.embeddings.create(
                model="text-embedding-ada-002",
                input=batch
            )
            batch_embeddings = [item.embedding for item in response.data]
            embeddings.extend(batch_embeddings)

        return embeddings

    async def get_embedding(self, text: str) -> List[float]:
        """Получение эмбеддинга для одного текста"""
        embeddings = await self.get_embeddings([text])
        return embeddings[0] if embeddings else []


# Создаем глобальный экземпляр
embedding_service = EmbeddingService()