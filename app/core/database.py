from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from app.core.config import settings

# Создаем асинхронный движок SQLAlchemy
# asyncpg - это асинхронный драйвер для PostgreSQL
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,  # Включаем логирование SQL запросов в debug режиме
    future=True  # Используем новые возможности SQLAlchemy 2.0
)

# Создаем фабрику сессий
# expire_on_commit=False - данные не будут устаревать после коммита
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# Базовый класс для всех моделей
Base = declarative_base()

# Dependency для получения сессии базы данных
async def get_db():
    """
    Функция-генератор для получения сессии БД.
    Используется как dependency в FastAPI.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()