# 🤖 Корпоративный HR-Ассистент

HR Assistant с RAG системой для ответов на вопросы сотрудников на основе документов компании.

## 📋 Функциональность

- 🔐 **Аутентификация** - JWT токены, регистрация по email, вход через Telegram
- 📄 **Загрузка документов** - поддержка PDF, DOCX, TXT, MD
- 🧠 **RAG система** - поиск и генерация ответов на основе документов
- 🤖 **Telegram бот** - доступ к ассистенту через мессенджер
- ⚡ **Асинхронная обработка** - фоновые задачи через ARQ очередь
- 🗄️ **Векторная БД** - Qdrant для хранения эмбеддингов
- 🎯 **LLM поддержка** - Ollama (локально) или OpenAI API

## 🛠 Технологии

- **Backend**: FastAPI, SQLAlchemy 2.0 (async), Alembic
- **База данных**: PostgreSQL + asyncpg
- **Кэш и очереди**: Redis + ARQ
- **Векторная БД**: Qdrant
- **LLM**: Ollama / OpenAI
- **Embeddings**: sentence-transformers
- **Telegram**: python-telegram-bot v20+
- **Контейнеризация**: Docker + Docker Compose

## 🚀 Быстрый старт

### Предварительные требования

- Docker и Docker Compose
- Python 3.11+ (для локальной разработки)
- Poetry (опционально)
- Telegram Bot Token (от @BotFather)

### Установка и запуск

1. **Клонируй репозиторий**
```bash
git clone https://github.com/yourusername/hr-assistant.git
cd hr-assistant