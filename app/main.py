"""FastAPI application entry point."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import engine
from app.core.redis_client import redis_client
from app.api.v1 import api_router
from app.services.rag_service import rag_service
from app.services.telegram_bot import start_telegram_bot, telegram_bot

# Configure logging - ИСПРАВЛЕННЫЙ ФОРМАТ
logging.basicConfig(
    level=logging.INFO if not settings.debug else logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan manager for application startup and shutdown.

    Executes on startup and shutdown.
    """
    # Startup
    logger.info("Starting up...")

    # Connect to Redis
    await redis_client.connect()
    logger.info("Connected to Redis")

    # Initialize RAG service
    await rag_service.initialize()
    logger.info("RAG service initialized")

    # Start Telegram bot
    if settings.telegram_bot_token:
        await start_telegram_bot()
        logger.info("Telegram bot started")

    yield

    # Shutdown
    logger.info("Shutting down...")

    # Stop Telegram bot
    await telegram_bot.stop()

    # Disconnect from Redis
    await redis_client.disconnect()
    logger.info("Disconnected from Redis")

    # Close database connection
    await engine.dispose()
    logger.info("Database connection closed")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Корпоративный HR-Ассистент с RAG системой",
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # TODO: Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root() -> dict:
    """Root endpoint."""
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "status": "running",
        "debug": settings.debug,
    }


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy"}