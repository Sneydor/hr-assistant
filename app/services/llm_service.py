from typing import List, Dict, Any, Optional
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMService:
    """
    Сервис для работы с LLM (Ollama или OpenAI)
    """

    def __init__(self):
        self.use_openai = False
        self.initialized = False

    async def initialize(self):
        """Инициализация LLM клиента"""
        if self.initialized:
            return

        if settings.openai_api_key:
            self.use_openai = True
            from openai import AsyncOpenAI
            self.client = AsyncOpenAI(api_key=settings.openai_api_key)
            self.model = "gpt-3.5-turbo"  # или gpt-4
            logger.info("Using OpenAI LLM")
        elif settings.ollama_base_url:
            self.use_openai = False
            import httpx
            self.client = httpx.AsyncClient(base_url=settings.ollama_base_url)
            self.model = "llama2"  # или другая модель
            logger.info(f"Using Ollama LLM at {settings.ollama_base_url}")
        else:
            raise ValueError("Neither OpenAI API key nor Ollama URL is configured")

        self.initialized = True

    async def generate_response(
            self,
            query: str,
            context: str,
            history: Optional[List[Dict[str, str]]] = None,
            system_prompt: Optional[str] = None
    ) -> str:
        """
        Генерация ответа на основе контекста и истории

        Args:
            query: Запрос пользователя
            context: Контекст из документов
            history: История диалога
            system_prompt: Системный промпт

        Returns:
            str: Сгенерированный ответ
        """
        if not self.initialized:
            await self.initialize()

        # Формируем системный промпт
        if system_prompt is None:
            system_prompt = """Ты - корпоративный HR-ассистент. Твоя задача помогать сотрудникам с вопросами о:
- Политиках и процедурах компании
- Кадровых вопросах
- Обучении и развитии
- Льготах и компенсациях

Отвечай профессионально, вежливо и по делу. Если не знаешь ответа, скажи об этом честно.
Используй предоставленный контекст из документов компании для ответа."""

        # Формируем сообщения
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"""Контекст из документов компании:
{context}

Вопрос пользователя: {query}

Пожалуйста, ответь на вопрос, используя предоставленный контекст. Если контекст не содержит достаточно информации, скажи об этом."""}
        ]

        # Добавляем историю, если она есть
        if history:
            # Вставляем историю перед последним сообщением пользователя
            history_messages = []
            for msg in history[-5:]:  # Берем последние 5 сообщений
                history_messages.append({"role": msg["role"], "content": msg["content"]})
            messages = [messages[0]] + history_messages + [messages[1]]

        if self.use_openai:
            return await self._generate_openai(messages)
        else:
            return await self._generate_ollama(messages)

    async def _generate_openai(self, messages: List[Dict[str, str]]) -> str:
        """Генерация через OpenAI API"""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7,
                max_tokens=1000
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"OpenAI generation error: {e}")
            return "Извините, произошла ошибка при генерации ответа."

    async def _generate_ollama(self, messages: List[Dict[str, str]]) -> str:
        """Генерация через Ollama"""
        try:
            # Ollama API ожидает другой формат
            prompt = "\n".join([f"{m['role']}: {m['content']}" for m in messages])

            response = await self.client.post(
                "/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False
                }
            )
            result = response.json()
            return result.get("response", "Извините, не удалось сгенерировать ответ.")
        except Exception as e:
            logger.error(f"Ollama generation error: {e}")
            return "Извините, произошла ошибка при генерации ответа."


# Создаем глобальный экземпляр
llm_service = LLMService()