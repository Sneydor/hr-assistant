import asyncio
import logging
import os
import random
from typing import Optional

import redis.asyncio as redis
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.request import HTTPXRequest

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TelegramBotService:
    """Telegram bot service for HR Assistant."""

    def __init__(self):
        self.application: Optional[Application] = None
        self.redis_client: Optional[redis.Redis] = None

    async def initialize(self) -> bool:
        """Initialize bot application and Redis connection."""
        token = os.getenv('TELEGRAM_BOT_TOKEN')
        if not token or token == "ТВОЙ_ТОКЕН_ОТ_BOTFATHER":
            logger.error("TELEGRAM_BOT_TOKEN not set or still has placeholder value")
            return False

        try:
            # Connect to Redis
            self.redis_client = await redis.from_url(
                "redis://redis:6379",
                decode_responses=True,
                socket_timeout=5,
                socket_connect_timeout=5
            )

            # Create request with timeout
            request = HTTPXRequest(
                connect_timeout=10.0,
                read_timeout=10.0,
                write_timeout=10.0,
                pool_timeout=5.0
            )

            # Build application with custom request
            self.application = (
                Application.builder()
                .token(token)
                .request(request)
                .build()
            )

            # Add handlers
            self.application.add_handler(CommandHandler('start', self.start_command))
            self.application.add_handler(CommandHandler('login', self.login_command))
            self.application.add_handler(CommandHandler('help', self.help_command))
            self.application.add_handler(
                MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message)
            )

            logger.info(f"Telegram bot initialized with token: {token[:15]}...")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize bot: {e}")
            return False

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        await update.message.reply_text(
            "👋 Привет! Я HR-ассистент.\n\n"
            "📝 Для начала работы используй /login для привязки аккаунта\n"
            "❓ После привязки задавай вопросы о политиках компании\n\n"
            "Доступные команды:\n"
            "/start - Начать работу\n"
            "/login - Получить код для привязки\n"
            "/help - Помощь"
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        await update.message.reply_text(
            "🤖 **HR Ассистент**\n\n"
            "Я помогаю отвечать на вопросы о:\n"
            "• Политиках компании\n"
            "• Кадровых вопросах\n"
            "• Льготах и компенсациях\n"
            "• Обучении\n\n"
            "**Как начать:**\n"
            "1. Используй /login для получения кода\n"
            "2. Введи код на сайте для привязки\n"
            "3. Задавай вопросы!\n\n"
            "Вопросы можно задавать на русском языке.",
            parse_mode='Markdown'
        )

    async def login_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /login command - generate authentication code."""
        telegram_id = update.effective_user.id
        code = str(random.randint(100000, 999999))

        try:
            # Save code in Redis with 5 minutes TTL
            key = f"telegram_code:{code}"
            await self.redis_client.setex(key, 300, telegram_id)

            await update.message.reply_text(
                f"🔐 **Код авторизации**\n\n"
                f"Ваш код: `{code}`\n\n"
                f"Введите этот код на сайте для привязки аккаунта.\n"
                f"Код действителен 5 минут.",
                parse_mode='Markdown'
            )
            logger.info(f"Generated code {code} for telegram_id {telegram_id}")
        except Exception as e:
            logger.error(f"Failed to save code: {e}")
            await update.message.reply_text(
                "❌ Ошибка при генерации кода. Попробуйте позже."
            )

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle regular text messages."""
        telegram_id = update.effective_user.id

        try:
            # Check if user is linked
            user_key = f"telegram_user:{telegram_id}"
            user_id = await self.redis_client.get(user_key)

            if not user_id:
                await update.message.reply_text(
                    "⚠️ Ваш Telegram аккаунт не привязан.\n\n"
                    "Используйте команду /login для получения кода и привязки на сайте."
                )
                return

            # Here you can call your RAG system
            await update.message.reply_text(
                "🔄 Обрабатываю ваш запрос...\n\n"
                "Задайте вопрос о политиках компании, и я постараюсь помочь!"
            )

        except Exception as e:
            logger.error(f"Error in handle_message: {e}")
            await update.message.reply_text(
                "❌ Произошла ошибка. Попробуйте позже."
            )

    async def start_polling(self):
        """Start bot in polling mode."""
        if self.application:
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling(
                drop_pending_updates=True,
                allowed_updates=["message", "callback_query"]
            )
            logger.info("✅ Telegram bot started in polling mode")

    async def stop(self):
        """Stop bot."""
        if self.application:
            await self.application.stop()
        if self.redis_client:
            await self.redis_client.close()
        logger.info("Telegram bot stopped")


# Global instance
telegram_bot = TelegramBotService()


async def start_telegram_bot():
    """Start Telegram bot (called from main)."""
    if await telegram_bot.initialize():
        await telegram_bot.start_polling()
    else:
        logger.error("Failed to initialize Telegram bot")


if __name__ == "__main__":
    asyncio.run(start_telegram_bot())