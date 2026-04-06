import redis.asyncio as redis
from app.core.config import settings


class RedisClient:
    """Клиент для работы с Redis"""

    def __init__(self):
        self.redis = None

    async def connect(self):
        """Устанавливаем соединение с Redis"""
        self.redis = await redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True
        )
        return self.redis

    async def disconnect(self):
        """Закрываем соединение с Redis"""
        if self.redis:
            await self.redis.close()

    async def get_redis(self):
        """Возвращаем клиент Redis"""
        return self.redis


# Создаем глобальный экземпляр
redis_client = RedisClient()


# Dependency для получения Redis клиента
async def get_redis():
    """Dependency для FastAPI"""
    return await redis_client.get_redis()