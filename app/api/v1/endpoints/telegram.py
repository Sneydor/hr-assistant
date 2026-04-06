"""Telegram webhook endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from redis.asyncio import Redis

from app.core.config import settings
from app.core.redis_client import get_redis
from app.services.telegram_bot import TelegramBotService

logger = logging.getLogger(__name__)
router = APIRouter()

# Global bot instance
telegram_bot: Optional[TelegramBotService] = None


def get_telegram_bot() -> TelegramBotService:
    """Get or create Telegram bot instance."""
    global telegram_bot
    if telegram_bot is None and settings.telegram_bot_token:
        telegram_bot = TelegramBotService()
    return telegram_bot


@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    bot: TelegramBotService = Depends(get_telegram_bot),
) -> dict:
    """
    Webhook endpoint for Telegram updates.

    Args:
        request: FastAPI request
        background_tasks: Background tasks
        bot: Telegram bot service

    Returns:
        dict: Status message
    """
    if not bot or not settings.telegram_bot_token:
        raise HTTPException(
            status_code=503,
            detail="Telegram bot not configured",
        )

    try:
        update_data = await request.json()
        background_tasks.add_task(bot.process_update, update_data)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error processing Telegram webhook: {e}")
        return {"status": "error", "message": str(e)}


@router.post("/send-code")
async def send_telegram_code(
    telegram_id: int,
    code: str,
    bot: TelegramBotService = Depends(get_telegram_bot),
) -> dict:
    """
    Send authentication code via Telegram.

    Args:
        telegram_id: Telegram user ID
        code: 6-digit authentication code
        bot: Telegram bot service

    Returns:
        dict: Status message
    """
    if not bot:
        raise HTTPException(
            status_code=503,
            detail="Telegram bot not configured",
        )

    success = await bot.send_auth_code(telegram_id, code)
    return {"success": success}